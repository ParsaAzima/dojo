from fastapi import APIRouter

from app.api.v1 import (
    audit,
    auth,
    bookings,
    branches,
    checkins,
    class_templates,
    classes,
    club,
    dashboard,
    discounts,
    families,
    me,
    members,
    memberships,
    notifications,
    payments,
    plans,
    private_sessions,
    reports,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(club.router)
api_router.include_router(users.router)
api_router.include_router(branches.router)
api_router.include_router(members.router)
api_router.include_router(plans.router)
api_router.include_router(memberships.router)
api_router.include_router(discounts.router)
api_router.include_router(families.router)
api_router.include_router(classes.router)
api_router.include_router(class_templates.router)
api_router.include_router(private_sessions.router)
api_router.include_router(private_sessions.trainer_router)
api_router.include_router(bookings.router)
api_router.include_router(checkins.router)
api_router.include_router(payments.router)
api_router.include_router(dashboard.router)
api_router.include_router(me.router)
api_router.include_router(notifications.router)
api_router.include_router(reports.router)
api_router.include_router(audit.router)
