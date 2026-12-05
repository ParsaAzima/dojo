from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import DbSession, require_roles
from app.models.enums import MemberStatus, Role, TokenPurpose
from app.models.member import Member
from app.models.user import User
from app.schemas.account import InviteRead
from app.schemas.checkin import CheckInTokenRead
from app.schemas.common import Page
from app.schemas.member import MemberCreate, MemberRead, MemberUpdate
from app.services.accounts import AccountError, issue_token, prepare_member_account
from app.services.audit import record as audit_record
from app.services.branches import (
    BranchError,
    can_access_branch,
    resolve_branch_id,
    scoped_branch_id,
)
from app.services.checkin_tokens import create_checkin_token
from app.services.members import create_member, update_member
from app.services.pagination import paginate
from app.services.storage import StorageError, store_image

router = APIRouter(prefix="/members", tags=["members"])

FrontDesk = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST))]
Staff = Annotated[User, Depends(require_roles(Role.ADMIN, Role.RECEPTIONIST, Role.TRAINER))]


async def _get_member_or_404(
    db: AsyncSession, member_id: int, user: User | None = None
) -> Member:
    member = await db.get(Member, member_id)
    # Branch-scoped staff cannot read members from another location.
    if member is None or (user is not None and not can_access_branch(user, member.branch_id)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    return member


async def _ensure_phone_available(
    db: AsyncSession, phone: str, *, exclude_id: int | None = None
) -> None:
    query = select(Member.id).where(Member.phone == phone)
    if exclude_id is not None:
        query = query.where(Member.id != exclude_id)
    if (await db.execute(query)).first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A member with this phone number already exists",
        )


@router.post("", response_model=MemberRead, status_code=status.HTTP_201_CREATED)
async def register_member(
    payload: MemberCreate, db: DbSession, current: FrontDesk
) -> Member:
    await _ensure_phone_available(db, payload.phone.strip())
    try:
        branch_id = await resolve_branch_id(db, current, payload.branch_id)
    except BranchError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    payload = payload.model_copy(update={"branch_id": branch_id})
    return await create_member(db, payload)


@router.get("", response_model=Page[MemberRead])
async def list_members(
    db: DbSession,
    current: Staff,
    search: str | None = Query(default=None, description="Name, phone or email"),
    member_status: Annotated[MemberStatus | None, Query(alias="status")] = None,
    branch_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[MemberRead]:
    query = select(Member)
    count_query = select(func.count()).select_from(Member)

    filters = []
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Member.first_name.ilike(pattern),
                Member.last_name.ilike(pattern),
                Member.phone.ilike(pattern),
                Member.email.ilike(pattern),
            )
        )
    if member_status is not None:
        filters.append(Member.status == member_status)
    scoped = scoped_branch_id(current)
    if scoped is not None:
        filters.append(Member.branch_id == scoped)
    elif branch_id is not None:
        filters.append(Member.branch_id == branch_id)

    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total, items = await paginate(
        db, query.order_by(Member.id.desc()), count_query, skip=skip, limit=limit
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.post(
    "/{member_id}/invite",
    response_model=InviteRead,
    status_code=status.HTTP_201_CREATED,
)
async def invite_member(
    member_id: int, request: Request, db: DbSession, current: FrontDesk
) -> InviteRead:
    """Create (or re-invite) the member's self-service account.

    Until the email worker exists, the token is returned directly to the front
    desk so it can be handed to the member.
    """
    member = await _get_member_or_404(db, member_id, current)
    if member.status is not MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive members cannot be invited",
        )
    if not member.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The member needs an email address before inviting",
        )

    try:
        user = await prepare_member_account(db, member)
    except AccountError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    token, expires_at = await issue_token(
        db, user, TokenPurpose.INVITE, settings.invite_expire_hours
    )
    await audit_record(
        db,
        actor_id=current.id,
        action="member.invited",
        entity_type="member",
        entity_id=member.id,
        request=request,
    )
    return InviteRead(token=token, expires_at=expires_at)


@router.post(
    "/{member_id}/checkin-token",
    response_model=CheckInTokenRead,
    summary="Issue a short-lived QR check-in token",
)
async def issue_checkin_token(
    member_id: int, db: DbSession, current: FrontDesk
) -> CheckInTokenRead:
    """Hand the member a token their QR code can present at the front desk."""
    member = await _get_member_or_404(db, member_id, current)
    if member.status is not MemberStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive members cannot check in",
        )
    token, expires_at = create_checkin_token(member.id)
    return CheckInTokenRead(token=token, expires_at=expires_at)


@router.post(
    "/{member_id}/photo",
    response_model=MemberRead,
    summary="Upload a member photo or avatar",
)
async def upload_member_photo(
    member_id: int,
    request: Request,
    db: DbSession,
    current: FrontDesk,
    file: Annotated[UploadFile, File(description="JPEG, PNG or WebP image")],
) -> Member:
    member = await _get_member_or_404(db, member_id, current)
    try:
        photo_url = await store_image(
            f"members/{member.id}", await file.read(), file.content_type
        )
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    member.photo_url = photo_url
    await db.commit()
    await db.refresh(member)
    await audit_record(
        db,
        actor_id=current.id,
        action="member.photo_updated",
        entity_type="member",
        entity_id=member.id,
        request=request,
    )
    return member


@router.delete(
    "/{member_id}/photo",
    response_model=MemberRead,
    summary="Remove the member photo",
)
async def delete_member_photo(
    member_id: int, db: DbSession, current: FrontDesk
) -> Member:
    member = await _get_member_or_404(db, member_id, current)
    member.photo_url = None
    await db.commit()
    await db.refresh(member)
    return member


@router.get("/{member_id}", response_model=MemberRead)
async def get_member(member_id: int, db: DbSession, current: Staff) -> Member:
    return await _get_member_or_404(db, member_id, current)


@router.patch("/{member_id}", response_model=MemberRead)
async def patch_member(
    member_id: int,
    payload: MemberUpdate,
    request: Request,
    db: DbSession,
    current: FrontDesk,
) -> Member:
    member = await _get_member_or_404(db, member_id, current)
    if payload.phone is not None:
        await _ensure_phone_available(db, payload.phone.strip(), exclude_id=member.id)
    if payload.branch_id is not None:
        try:
            branch_id = await resolve_branch_id(db, current, payload.branch_id)
        except BranchError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc
        payload = payload.model_copy(update={"branch_id": branch_id})

    before_status = member.status
    updated = await update_member(db, member, payload)
    if updated.status is not before_status:
        await audit_record(
            db,
            actor_id=current.id,
            action="member.status_changed",
            entity_type="member",
            entity_id=updated.id,
            detail=f"{before_status.value} -> {updated.status.value}",
            request=request,
        )
    return updated


@router.delete("/{member_id}", response_model=MemberRead)
async def deactivate_member(
    member_id: int, request: Request, db: DbSession, current: FrontDesk
) -> Member:
    """Soft-delete: members keep their history, they are only marked inactive."""
    member = await _get_member_or_404(db, member_id, current)
    if member.status is not MemberStatus.INACTIVE:
        member.status = MemberStatus.INACTIVE
        await db.commit()
        await db.refresh(member)
        await audit_record(
            db,
            actor_id=current.id,
            action="member.deactivated",
            entity_type="member",
            entity_id=member.id,
            request=request,
        )
    return member
