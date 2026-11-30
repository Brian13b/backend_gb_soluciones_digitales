import io
import os
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from admin.utils.quotes import compute_totals

BRAND = colors.HexColor("#3a6b87")
BRAND_LIGHT = colors.HexColor("#e5f2f0")
GREY = colors.HexColor("#5b6270")

COMPANY = {
    "name": os.getenv("COMPANY_NAME", "GB Soluciones Digitales"),
    "email": os.getenv("COMPANY_EMAIL", ""),
    "phone": os.getenv("COMPANY_PHONE", ""),
    "web": os.getenv("COMPANY_WEB", "gbsolucionesdigitales.com.ar"),
}

SYMBOL = {"ARS": "$", "USD": "US$"}


def money(value, currency: str) -> str:
    n = f"{Decimal(value or 0):,.2f}"  # 1,234.56 -> formato es-AR 1.234,56
    n = n.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{SYMBOL.get(currency, currency)} {n}"


def fdate(d) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def _multiline(text: str) -> str:
    return escape(text or "").replace("\n", "<br/>")


def build_quote_pdf(quote) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
        title=f"Presupuesto {quote.number}", author=COMPANY["name"],
    )
    base = getSampleStyleSheet()["Normal"]
    body = ParagraphStyle("body", parent=base, fontName="Helvetica", fontSize=9.5, leading=13)
    small = ParagraphStyle("small", parent=body, fontSize=8.5, textColor=GREY, leading=11)
    bold = ParagraphStyle("bold", parent=body, fontName="Helvetica-Bold")
    h_title = ParagraphStyle("h", parent=body, fontName="Helvetica-Bold", fontSize=20, textColor=colors.white, leading=24)
    h_right = ParagraphStyle("hr", parent=body, fontSize=10, textColor=colors.white, alignment=TA_RIGHT, leading=14)
    section = ParagraphStyle("sec", parent=body, fontName="Helvetica-Bold", fontSize=9, textColor=BRAND, spaceBefore=10, spaceAfter=3)
    right = ParagraphStyle("right", parent=body, alignment=TA_RIGHT)
    right_bold = ParagraphStyle("rb", parent=bold, alignment=TA_RIGHT)
    quote_title = ParagraphStyle("qt", parent=bold, fontSize=13, spaceBefore=6, spaceAfter=6)

    cur = quote.currency or "ARS"
    t = compute_totals(quote)
    story = []

    header = Table(
        [[Paragraph(escape(COMPANY["name"]), h_title),
          Paragraph(f"<b>PRESUPUESTO</b><br/>{escape(quote.number)}", h_right)]],
        colWidths=[110 * mm, 64 * mm],
    )
    header.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BRAND),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 12), ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
    ]))
    story += [header, Spacer(1, 8)]

    contact_bits = [b for b in (COMPANY["email"], COMPANY["phone"], COMPANY["web"]) if b]
    if contact_bits:
        story.append(Paragraph(escape("  ·  ".join(contact_bits)), small))
    story.append(Spacer(1, 6))

    client = quote.client
    client_lines = [f"<b>{escape(client.name)}</b>" if client else "<b>—</b>"]
    if client:
        if client.company_name:
            client_lines.append(escape(client.company_name))
        if client.email:
            client_lines.append(escape(client.email))
        if client.phone:
            client_lines.append(escape(client.phone))
    meta = [
        f"<b>Fecha:</b> {fdate(quote.issue_date)}",
        f"<b>Válido hasta:</b> {fdate(quote.valid_until)}",
        f"<b>Moneda:</b> {cur}",
    ]
    if quote.project:
        meta.append(f"<b>Proyecto:</b> {escape(quote.project.title)}")
    info = Table(
        [[Paragraph("PARA", section), Paragraph("DETALLES", section)],
         [Paragraph("<br/>".join(client_lines), body), Paragraph("<br/>".join(meta), body)]],
        colWidths=[87 * mm, 87 * mm],
    )
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [info, Spacer(1, 4), Paragraph(escape(quote.title), quote_title)]

    rows = [[Paragraph("<b>Descripción</b>", body), Paragraph("<b>Cant.</b>", right),
             Paragraph("<b>Precio unit.</b>", right), Paragraph("<b>Importe</b>", right)]]
    for it in quote.items:
        desc = f"<b>{escape(it.description)}</b>"
        if it.detail:
            desc += f"<br/><font size=8.5 color='#5b6270'>{_multiline(it.detail)}</font>"
        qty = Decimal(it.quantity or 0)
        rows.append([
            Paragraph(desc, body),
            Paragraph(f"{qty.normalize():f}", right),
            Paragraph(money(it.unit_price, cur), right),
            Paragraph(money(qty * Decimal(it.unit_price or 0), cur), right),
        ])
    items_tbl = Table(rows, colWidths=[84 * mm, 18 * mm, 36 * mm, 36 * mm], repeatRows=1)
    items_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_LIGHT),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#d4d8de")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [items_tbl, Spacer(1, 8)]

    tot = [[Paragraph("Subtotal", right), Paragraph(money(t["subtotal"], cur), right)]]
    if t["discount"]:
        tot.append([Paragraph(f"Descuento ({Decimal(quote.discount_percent):f}%)", right),
                    Paragraph("- " + money(t["discount"], cur), right)])
    if t["tax"]:
        tot.append([Paragraph(f"IVA ({Decimal(quote.tax_percent):f}%)", right), Paragraph(money(t["tax"], cur), right)])
    tot.append([Paragraph("TOTAL", right_bold), Paragraph(money(t["total"], cur), right_bold)])
    tot_tbl = Table(tot, colWidths=[40 * mm, 36 * mm], hAlign="RIGHT")
    tot_tbl.setStyle(TableStyle([
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, BRAND),
        ("BACKGROUND", (0, -1), (-1, -1), BRAND_LIGHT),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(tot_tbl)

    for label, value in (
        ("FORMA DE PAGO", quote.payment_terms),
        ("PLAZO DE ENTREGA", quote.delivery_time),
        ("OBSERVACIONES", quote.notes),
    ):
        if value:
            story += [Paragraph(label, section), Paragraph(_multiline(value), body)]

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(GREY)
        canvas.drawString(18 * mm, 10 * mm, f"{COMPANY['name']} · {quote.number}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Página {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
