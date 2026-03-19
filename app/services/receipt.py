from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import mm
from io import BytesIO
from app.models import Order, Settings


def generate_receipt_pdf(order_id: int) -> BytesIO:
    order = Order.query.get(order_id)
    settings = Settings.get_settings()
    currency = settings.currency_symbol or '$'  # FIX: dynamic currency

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        rightMargin=20 * mm, leftMargin=20 * mm,
        topMargin=20 * mm, bottomMargin=20 * mm
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('Title', parent=styles['Heading1'], alignment=1, spaceAfter=8)
    sub_style = ParagraphStyle('Sub', parent=styles['Normal'], alignment=1, textColor=colors.grey)
    normal_style = styles['Normal']
    bold_style = ParagraphStyle('Bold', parent=styles['Normal'], fontName='Helvetica-Bold')

    elements = []

    # Header
    elements.append(Paragraph(settings.business_name, title_style))
    if settings.tagline:
        elements.append(Paragraph(settings.tagline, sub_style))
    if settings.address:
        elements.append(Paragraph(settings.address, sub_style))
    if settings.phone:
        elements.append(Paragraph(f"Tel: {settings.phone}", sub_style))
    elements.append(Spacer(1, 4 * mm))

    elements.append(Paragraph(f"Order: <b>{order.order_number}</b>", normal_style))
    elements.append(Paragraph(f"Date: {order.created_at.strftime('%Y-%m-%d %H:%M')}", normal_style))
    elements.append(Paragraph(f"Cashier: {order.cashier.username if order.cashier else 'N/A'}", normal_style))
    if order.customer:
        elements.append(Paragraph(f"Customer: {order.customer.name}", normal_style))
    elements.append(Spacer(1, 5 * mm))

    # Items table
    data = [['Item', 'Qty', 'Unit Price', 'Total']]
    for item in order.items:
        data.append([
            item.product_name,
            str(item.quantity),
            f"{currency}{item.unit_price:.2f}",
            f"{currency}{item.subtotal:.2f}"
        ])

    table = Table(data, colWidths=[85 * mm, 20 * mm, 30 * mm, 30 * mm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a1a2e')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
        ('TOPPADDING', (0, 0), (-1, 0), 10),
        ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
        ('ALIGN', (-1, 0), (-1, -1), 'RIGHT'),
        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8f9fa')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dee2e6')),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('TOPPADDING', (0, 1), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
    ]))
    elements.append(table)
    elements.append(Spacer(1, 5 * mm))

    # Totals
    elements.append(Paragraph(f"Subtotal: {currency}{order.subtotal:.2f}", normal_style))
    elements.append(Paragraph(f"Tax ({settings.tax_rate * 100:.1f}%): {currency}{order.tax_amount:.2f}", normal_style))
    if order.discount_amount > 0:
        disc_text = f"Discount"
        if order.discount_code:
            disc_text += f" ({order.discount_code})"
        elements.append(Paragraph(f"{disc_text}: -{currency}{order.discount_amount:.2f}", normal_style))
    elements.append(Paragraph(f"<b>TOTAL: {currency}{order.total:.2f}</b>", bold_style))
    elements.append(Spacer(1, 3 * mm))
    elements.append(Paragraph(f"Payment: {order.payment_method} | Paid: {currency}{order.amount_paid:.2f} | Change: {currency}{order.change_given:.2f}", normal_style))

    if settings.receipt_footer:
        elements.append(Spacer(1, 5 * mm))
        elements.append(Paragraph(settings.receipt_footer, sub_style))

    doc.build(elements)
    buffer.seek(0)
    return buffer
