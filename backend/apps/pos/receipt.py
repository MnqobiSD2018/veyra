"""Receipts as plain text lines and as a small PDF, written without any PDF library.

The PDF uses the standard Helvetica font every PDF reader has, at till-roll width (80 mm), so it prints well on
receipt printers and ordinary paper alike.
"""

from decimal import Decimal

from django.utils import timezone

from apps.stores.services import store_name

WIDTH = 226  # points: 80 mm
MARGIN = 14
LINE = 12


def _money(v: Decimal) -> str:
    return f"${v:,.2f}"


def rows(sale) -> list[tuple[str, str, str]]:
    """(style, left, right) rows. Styles: title, small, text, bold, rule, gap."""
    when = timezone.localtime(sale.created_at)
    out = [("title", "VEYRA", ""), ("text", store_name(sale.store), ""), ("small", sale.location.name, ""), ("gap", "", ""),
           ("text", f"Receipt {sale.number}", ""), ("small", f"{when:%d %b %Y, %H:%M}", ""),
           ("small", f"Served by {sale.cashier.first_name or sale.cashier.email}", "")]
    if sale.customer_name:
        out.append(("small", f"Customer: {sale.customer_name}", ""))
    out.append(("rule", "", ""))
    for line in sale.lines.all():
        detail = line.colour + ("" if line.size == "One size" else f", size {line.size}")
        out += [("text", line.product_name, _money(line.line_total)),
                ("small", f"{detail}  ·  {line.quantity} × {_money(line.unit_price)}", "")]
    out += [("rule", "", ""), ("bold", "Total", _money(sale.total)), ("text", f"Paid by {sale.payment_method_name}", "")]
    if sale.payment_reference:
        out.append(("small", f"Reference {sale.payment_reference}", ""))
    if sale.amount_tendered is not None:
        out += [("small", "Cash received", _money(sale.amount_tendered)), ("small", "Change", _money(sale.change_given))]
    if sale.status == sale.Status.REVERSED:
        out += [("gap", "", ""), ("bold", "REVERSED", ""), ("small", f"{timezone.localtime(sale.reversed_at):%d %b %Y, %H:%M}", ""),
                ("small", sale.reversal_reason, "")]
    out += [("gap", "", ""), ("small", "Thank you for shopping with us.", ""), ("small", "Prices include all charges, in US dollars.", "")]
    return out


def _esc(text: str) -> bytes:
    raw = text.encode("cp1252", "replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _width(text: str, size: float) -> float:
    return len(text) * size * 0.5  # Helvetica averages about half the font size per character


def _wrap(text: str, size: float, room: float) -> list[str]:
    words, lines, current = text.split(), [], ""
    for w in words:
        trial = f"{current} {w}".strip()
        if _width(trial, size) <= room or not current:
            current = trial
        else:
            lines.append(current)
            current = w
    return lines + ([current] if current else []) or [""]


SIZES = {"title": 16, "bold": 10, "text": 9, "small": 7.5}


def pdf(sale) -> bytes:
    ops, y = [], 0.0
    layout = []
    for style, left, right in rows(sale):
        if style == "gap":
            y += LINE * 0.6
            continue
        if style == "rule":
            y += LINE * 0.5
            layout.append(("rule", y, "", "", 0))
            y += LINE * 0.6
            continue
        size = SIZES[style]
        room = WIDTH - 2 * MARGIN - (_width(right, size) + 8 if right else 0)
        for i, part in enumerate(_wrap(left, size, room)):
            y += size + 3.5
            layout.append((style, y, part, right if i == 0 else "", size))
    height = y + 2 * MARGIN
    for style, top, left, right, size in layout:
        baseline = height - MARGIN - top
        if style == "rule":
            ops.append(f"0.5 w {MARGIN} {baseline:.1f} m {WIDTH - MARGIN} {baseline:.1f} l S".encode())
            continue
        font = "/F2" if style in {"title", "bold"} else "/F1"
        x = (WIDTH - _width(left, size)) / 2 if style == "title" else MARGIN
        ops.append(b"BT " + f"{font} {size} Tf {x:.1f} {baseline:.1f} Td (".encode() + _esc(left) + b") Tj ET")
        if right:
            rx = WIDTH - MARGIN - _width(right, size)
            ops.append(b"BT " + f"{font} {size} Tf {rx:.1f} {baseline:.1f} Td (".encode() + _esc(right) + b") Tj ET")
    stream = b"\n".join(ops)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {WIDTH} {height:.0f}] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> "
        f"/Contents 6 0 R >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
        f"<< /Title ({sale.number}) /Producer (VEYRA) >>".encode(),
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 7 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
