"""
PDF generation for agreements.

Generates a printable "Agreement Summary" document containing the signer's
details, the agreement template info, the current status and the captured
signature image. Uses ReportLab (pure Python, no system dependencies).
"""
import io
from datetime import datetime, timezone

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, PageBreak
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.utils import ImageReader

from .models import AuditLog

BRAND_DARK = HexColor('#1a237e')
BRAND_ACCENT = HexColor('#3949ab')
LIGHT_ROW = HexColor('#f4f6fb')


def _qr_drawing(value: str, size: float = 3.2 * cm) -> Drawing:
    widget = QrCodeWidget(value)
    bounds = widget.getBounds()
    width = bounds[2] - bounds[0]
    height = bounds[3] - bounds[1]
    drawing = Drawing(
        size, size, transform=[size / width, 0, 0, size / height, 0, 0]
    )
    drawing.add(widget)
    return drawing


def generate_agreement_pdf(agreement, verification_url=None) -> bytes:
    """Return the generated agreement summary PDF (with Certificate of
    Completion page and embedded QR code) as bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        title=f'Agreement Summary — {agreement.your_name}',
        author='Digital Agreement Signing Platform',
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'BrandTitle', parent=styles['Title'], textColor=BRAND_DARK, fontSize=20, spaceAfter=4
    )
    subtitle_style = ParagraphStyle(
        'BrandSubtitle', parent=styles['Normal'], textColor=BRAND_ACCENT,
        alignment=TA_CENTER, fontSize=11
    )
    section_style = ParagraphStyle(
        'SectionTitle', parent=styles['Heading2'], textColor=BRAND_DARK, fontSize=12, spaceBefore=8, spaceAfter=6
    )
    label_style = ParagraphStyle(
        'FieldLabel', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=9.5,
        textColor=HexColor('#444444')
    )
    value_style = ParagraphStyle('FieldValue', parent=styles['Normal'], fontSize=10)
    mono_style = ParagraphStyle('MonoValue', parent=styles['Normal'], fontName='Courier', fontSize=8.5)
    small_style = ParagraphStyle('SmallText', parent=styles['Normal'], fontSize=8.5, textColor=HexColor('#555555'))
    footer = ParagraphStyle(
        'Footer', parent=styles['Normal'], fontSize=8, textColor=HexColor('#888888'),
        alignment=TA_CENTER
    )

    story = [
        Paragraph('Digital Agreement Signing', title_style),
        Paragraph('Official Agreement Summary Document', subtitle_style),
        Spacer(1, 0.5 * cm),
    ]

    gender_display = agreement.get_gender_display()
    status_display = agreement.get_status_display()
    template_name = agreement.pdf_agreement_name or (
        agreement.pdf_agreement.type_of_agreement if agreement.pdf_agreement else '—'
    )

    rows = [
        ('Agreement type', template_name),
        ('Full name', agreement.your_name),
        ("Father's name", agreement.father_name),
        ("Grand father's name", agreement.grand_father_name),
        ('Gender', gender_display),
        ('Address', agreement.address),
        ('City', agreement.city),
        ('Nationality', agreement.nationality),
        ('Phone number', agreement.phone_number),
        ('Email', agreement.email_account or '—'),
        ('Submitted on', agreement.submited_date.strftime('%Y-%m-%d %H:%M UTC') if agreement.submited_date else '—'),
        ('Status', status_display.upper()),
    ]

    table_data = [[Paragraph(label, label_style), Paragraph(str(value or '—'), value_style)]
                  for label, value in rows]
    detail_table = Table(table_data, colWidths=[5.5 * cm, 11 * cm])
    detail_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), LIGHT_ROW),
        ('GRID', (0, 0), (-1, -1), 0.4, HexColor('#c5cae9')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(detail_table)
    story.append(Spacer(1, 1 * cm))

    # --- Signature block ---
    story.append(Paragraph('Signature', label_style))
    story.append(Spacer(1, 0.2 * cm))
    signature_added = False
    try:
        if agreement.signature and agreement.signature.storage.exists(agreement.signature.name):
            with agreement.signature.open('rb') as sig_file:
                sig_img = RLImage(ImageReader(sig_file), width=6 * cm, height=2.6 * cm,
                                  preserveAspectRatio=True, anchor='w')
            signature_block = Table([[sig_img]], colWidths=[7 * cm], rowHeights=[3 * cm])
            signature_block.setStyle(TableStyle([
                ('BOX', (0, 0), (-1, -1), 0.6, HexColor('#9fa8da')),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ]))
            story.append(signature_block)
            signature_added = True
    except Exception:
        signature_added = False

    if not signature_added:
        story.append(Paragraph('(signature not available)', styles['Italic']))
        story.append(Spacer(1, 1 * cm))

    generated_at = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    story.append(Spacer(1, 0.8 * cm))
    story.append(Paragraph(
        f'Generated automatically on {generated_at} · '
        f'Digital Agreement Signing Platform', footer
    ))

    # --- Page 2: Certificate of Completion ---
    story.append(PageBreak())
    story.append(Paragraph('Certificate of Completion', title_style))
    story.append(Paragraph('Cryptographic Verification &amp; Audit Record', subtitle_style))
    story.append(Spacer(1, 0.5 * cm))

    verify_code = str(agreement.verification_code)
    doc_hash = agreement.document_hash or '—'
    qr_target = verification_url or verify_code
    ua_display = (agreement.submitted_user_agent or '—')
    if len(ua_display) > 90:
        ua_display = ua_display[:87] + '...'

    cert_rows = [
        ('Verification code', Paragraph(verify_code, mono_style)),
        ('Document SHA-256', Paragraph(doc_hash, mono_style)),
        ('Agreement type', Paragraph(str(template_name), value_style)),
        ('Signer', Paragraph(str(agreement.your_name or '—'), value_style)),
        ('Status', Paragraph(status_display.upper(), value_style)),
        ('Submitted on', Paragraph(
            agreement.submited_date.strftime('%Y-%m-%d %H:%M UTC') if agreement.submited_date else '—',
            value_style,
        )),
        ('Submitted IP', Paragraph(str(agreement.submitted_ip or '—'), value_style)),
        ('User-Agent', Paragraph(ua_display, small_style)),
    ]
    cert_table = Table(
        [[Paragraph(label, label_style), val] for label, val in cert_rows],
        colWidths=[4.5 * cm, 12 * cm],
    )
    cert_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), LIGHT_ROW),
        ('GRID', (0, 0), (-1, -1), 0.4, HexColor('#c5cae9')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(cert_table)
    story.append(Spacer(1, 0.5 * cm))

    # QR code verification block
    qr_box = Table(
        [[
            _qr_drawing(qr_target, size=3.2 * cm),
            Paragraph(
                '<b>Verify Document Authenticity</b><br/>'
                'Scan this QR code or visit the verification link to confirm '
                'this agreement\'s status and SHA-256 hash without exposing private '
                'identity documents.<br/>'
                f'<font name="Courier" size="7.5">{qr_target}</font>',
                small_style,
            ),
        ]],
        colWidths=[3.8 * cm, 12.7 * cm],
    )
    qr_box.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.6, HexColor('#9fa8da')),
        ('BACKGROUND', (0, 0), (-1, -1), HexColor('#fafbff')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(qr_box)
    story.append(Spacer(1, 0.6 * cm))

    # Audit trail table
    story.append(Paragraph('Audit Trail', section_style))
    audit_entries = list(
        AuditLog.objects.filter(agreement_id=agreement.pk).order_by('timestamp')
    )
    if audit_entries:
        audit_data = [[
            Paragraph('Timestamp (UTC)', label_style),
            Paragraph('Action', label_style),
            Paragraph('Actor', label_style),
            Paragraph('Details', label_style),
        ]]
        for entry in audit_entries:
            audit_data.append([
                Paragraph(entry.timestamp.strftime('%Y-%m-%d %H:%M'), small_style),
                Paragraph(entry.get_action_display(), small_style),
                Paragraph(entry.actor_name or 'system', small_style),
                Paragraph(entry.details or '—', small_style),
            ])
        audit_table = Table(
            audit_data, colWidths=[3.2 * cm, 3.0 * cm, 2.8 * cm, 7.5 * cm]
        )
        audit_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), LIGHT_ROW),
            ('GRID', (0, 0), (-1, -1), 0.4, HexColor('#c5cae9')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(audit_table)
    else:
        story.append(Paragraph('No audit events recorded yet.', styles['Italic']))

    story.append(Spacer(1, 0.8 * cm))
    story.append(Paragraph(
        f'Certificate generated on {generated_at} · '
        f'Verification Code: {verify_code}', footer
    ))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
