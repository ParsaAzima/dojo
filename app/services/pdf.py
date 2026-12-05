"""A tiny, dependency-free one-page PDF writer for receipts.

The output is a valid PDF 1.4 document using the built-in Helvetica font. Text
that cannot be encoded as Latin-1 is replaced instead of corrupting the file;
richer typesetting (or non-Latin scripts) needs a real PDF library later.
"""

from app.models.member import Member
from app.models.payment import Payment

PAGE_WIDTH = 595
PAGE_HEIGHT = 842


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_pdf(lines: list[str]) -> bytes:
    content = ["BT", "/F1 11 Tf", "16 TL", "72 770 Td"]
    for line in lines:
        content.append(f"({_escape(line)}) Tj")
        content.append("T*")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1", "replace")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            b"<< /Length "
            + str(len(stream)).encode()
            + b" >>\nstream\n"
            + stream
            + b"\nendstream"
        ),
    ]

    output = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"

    xref_offset = len(output)
    output += f"xref\n0 {len(objects) + 1}\n".encode()
    output += b"0000000000 65535 f \n"
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode()
    output += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode()
    return bytes(output)


def payment_receipt_pdf(*, club_name: str, payment: Payment, member: Member | None) -> bytes:
    name = f"{member.first_name} {member.last_name}".strip() if member else "Member"
    lines = [
        f"{club_name} - Payment receipt",
        "",
        f"Receipt:   #{payment.id}",
        f"Member:    {name}",
        f"Amount:    {payment.amount}",
        f"Method:    {payment.method.value}",
        f"Status:    {payment.status.value}",
        f"Created:   {payment.created_at.isoformat(timespec='minutes')}",
        f"Paid at:   {payment.paid_at.isoformat(timespec='minutes') if payment.paid_at else '-'}",
        "",
        "Thank you for training with us!",
    ]
    return build_pdf(lines)
