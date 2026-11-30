import io
import os
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from admin.utils.quotes import compute_totals, milestone_amount, payment_base

BRAND = colors.HexColor("#3a6b87")
BRAND_LIGHT = colors.HexColor("#e5f2f0")
GREY = colors.HexColor("#5b6270")
RULE = colors.HexColor("#d4d8de")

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
    meta = [f"<b>Fecha:</b> {fdate(quote.issue_date)}"]
    if quote.valid_until:  # la validez es opcional: sin fecha no se muestra
        meta.append(f"<b>Válido hasta:</b> {fdate(quote.valid_until)}")
    meta.append(f"<b>Moneda:</b> {cur}")
    if quote.project:
        meta.append(f"<b>Proyecto:</b> {escape(quote.project.title)}")
    info = Table(
        [[Paragraph("PARA", section), Paragraph("DETALLES", section)],
         [Paragraph("<br/>".join(client_lines), body), Paragraph("<br/>".join(meta), body)]],
        colWidths=[87 * mm, 87 * mm],
    )
    info.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [info, Spacer(1, 4), Paragraph(escape(quote.title), quote_title)]

    # Secciones de texto libre (solo se numeran las que tienen contenido)
    n = 0
    for label, value in (
        ("RESUMEN EJECUTIVO", quote.summary),
        ("ALCANCE Y SOLUCIONES CLAVE", quote.scope),
        ("EXPERIENCIA POR ROLES", quote.roles),
        ("PLAN DE TRABAJO Y CRONOGRAMA", quote.schedule),
    ):
        if value and value.strip():
            n += 1
            story += [Paragraph(f"{n}. {label}", section), Paragraph(_multiline(value), body)]

    main_items = [it for it in quote.items if not it.is_optional]
    optional_items = [it for it in quote.items if it.is_optional]

    def items_table(items, optional=False):
        rows = [[Paragraph("<b>Descripción</b>", body), Paragraph("<b>Cant.</b>", right),
                 Paragraph("<b>Precio unit.</b>", right), Paragraph("<b>Importe</b>", right)]]
        for it in items:
            desc = f"<b>{escape(it.description)}</b>"
            if it.detail:
                desc += f"<br/><font size=8.5 color='#5b6270'>{_multiline(it.detail)}</font>"
            qty = Decimal(it.quantity or 0)
            amount = money(qty * Decimal(it.unit_price or 0), cur)
            rows.append([
                Paragraph(desc, body),
                Paragraph(f"{qty.normalize():f}", right),
                Paragraph(money(it.unit_price, cur), right),
                Paragraph(("+ " if optional else "") + amount, right),
            ])
        tbl = Table(rows, colWidths=[84 * mm, 18 * mm, 36 * mm, 36 * mm], repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BRAND_LIGHT),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        return tbl

    if n:
        story.append(Paragraph(f"{n + 1}. PROPUESTA ECONÓMICA", section))
    story += [items_table(main_items), Spacer(1, 8)]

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

    # Ítems opcionales: se muestran aparte y NO suman al total
    if optional_items:
        story.append(KeepTogether([
            Paragraph("MÓDULOS OPCIONALES (no incluidos en el total)", section),
            items_table(optional_items, optional=True),
        ]))

    # Paquetes alternativos
    if quote.packages:
        rows = [[Paragraph("<b>Modelo</b>", body), Paragraph("<b>Descripción</b>", body),
                 Paragraph("<b>Inversión total</b>", right)]]
        for pkg in quote.packages:
            rows.append([
                Paragraph(f"<b>{escape(pkg.name)}</b>", body),
                Paragraph(_multiline(pkg.description) if pkg.description else "", body),
                Paragraph(f"<b>{money(pkg.price, cur)}</b>", right),
            ])
        pk = Table(rows, colWidths=[44 * mm, 88 * mm, 42 * mm], repeatRows=1)
        pk.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BRAND_LIGHT),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(KeepTogether([Paragraph("MODELOS DE CONTRATACIÓN", section), pk]))

    # Esquema de pagos por hitos
    if quote.milestones:
        rows = [[Paragraph("<b>Hito</b>", body), Paragraph("<b>%</b>", right),
                 Paragraph("<b>Fecha estimada</b>", right), Paragraph("<b>Importe</b>", right)]]
        for m in quote.milestones:
            rows.append([
                Paragraph(escape(m.name), body),
                Paragraph(f"{Decimal(m.percent).normalize():f}%", right),
                Paragraph(fdate(m.due_date) if m.due_date else "A convenir", right),
                Paragraph(money(milestone_amount(quote, m), cur), right),
            ])
        ms = Table(rows, colWidths=[86 * mm, 18 * mm, 34 * mm, 36 * mm], repeatRows=1)
        ms.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BRAND_LIGHT),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        pieces = [Paragraph("ESQUEMA DE PAGOS", section), ms]
        if quote.selected_package_id and any(p.id == quote.selected_package_id for p in quote.packages):
            pkg = next(p for p in quote.packages if p.id == quote.selected_package_id)
            pieces.append(Paragraph(f"Calculado sobre el modelo «{escape(pkg.name)}» ({money(payment_base(quote), cur)}).", small))
        story.append(KeepTogether(pieces))

    if quote.payment_terms:
        story += [Paragraph("FORMA DE PAGO", section), Paragraph(_multiline(quote.payment_terms), body)]
    if quote.delivery_time:
        story += [Paragraph("PLAZO DE ENTREGA", section), Paragraph(_multiline(quote.delivery_time), body)]

    # Servicio: soporte y consideraciones
    included = []
    if quote.support_months:
        meses = "mes" if quote.support_months == 1 else "meses"
        included.append(f"{quote.support_months} {meses} de soporte técnico post-lanzamiento incluidos, sin costo extra.")
    considerations = []
    if quote.client_pays_hosting:
        considerations.append("No se incluyen costos de hosting de terceros ni la compra del dominio web, que corren por cuenta del cliente.")
    for label, lines in (("INCLUIDO EN EL SERVICIO", included), ("CONSIDERACIONES DEL SERVICIO", considerations)):
        if lines:
            story.append(Paragraph(label, section))
            for line in lines:
                story.append(Paragraph("•&nbsp;&nbsp;" + escape(line), body))

    if quote.notes:
        story += [Paragraph("OBSERVACIONES", section), Paragraph(_multiline(quote.notes), body)]

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(GREY)
        canvas.drawString(18 * mm, 10 * mm, f"{COMPANY['name']} · {quote.number}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Página {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
