"""
PDF generation for agreements.

Builds a complete signed agreement PDF bundle:
1. Pages 1..N: The original agreement template PDF that the signer read.
2. Agreement Summary page: Signer details, captured signature, and attached
   identity documents (profile photo + ID photo).
3. Certificate of Completion page: Verification code, SHA-256 hash, IP,
   User-Agent, embedded QR code, and audit trail.

Uses ReportLab + pypdf (pure Python, no system dependencies).
"""
import io
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .models import AuditLog

BRAND_DARK = HexColor('#1a237e')
BRAND_ACCENT = HexColor('#3949ab')
LIGHT_ROW = HexColor('#f4f6fb')
SAMPLE_AGREEMENT_PDF = Path(__file__).resolve().parent / 'files' / 'sample_rental_agreement.pdf'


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


def _load_image_flowable(agreement, field_name, width, height):
    """Build a ReportLab Image flowable from persistent DB/storage bytes."""
    raw, _ = agreement.get_file_bytes(field_name)
    if not raw:
        return None
    try:
        return RLImage(
            io.BytesIO(raw),
            width=width,
            height=height,
            kind='proportional',
        )
    except Exception:
        return None


def _get_original_template_pdf_bytes(agreement):
    """Return bytes of the original agreement template PDF the signer read."""
    if agreement.pdf_agreement_id and agreement.pdf_agreement:
        raw = agreement.pdf_agreement.get_pdf_bytes()
        if raw:
            return raw
    if SAMPLE_AGREEMENT_PDF.exists():
        try:
            return SAMPLE_AGREEMENT_PDF.read_bytes()
        except Exception:
            return None
    return None


def _merge_with_template(template_bytes, summary_bytes) -> bytes:
    """Prepend original template PDF pages before the generated summary bundle."""
    if not template_bytes:
        return summary_bytes
    try:
        writer = PdfWriter()
        template_reader = PdfReader(io.BytesIO(template_bytes))
        summary_reader = PdfReader(io.BytesIO(summary_bytes))
        for page in template_reader.pages:
            writer.add_page(page)
        for page in summary_reader.pages:
            writer.add_page(page)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()
    except Exception:
        # Never fail the download if a template PDF happens to be unreadable.
        return summary_bytes


def generate_agreement_pdf(agreement, verification_url=None) -> bytes:
    """Return the complete signed agreement PDF (original agreement document +
    summary/signature/attachments + Certificate of Completion) as bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        topMargin=1.4 * cm,
        bottomMargin=1.4 * cm,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        title=f'Agreement Summary — {agreement.your_name}',
        author='Digital Agreement Signing Platform',
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'BrandTitle', parent=styles['Title'], textColor=BRAND_DARK, fontSize=19, spaceAfter=4
    )
    subtitle_style = ParagraphStyle(
        'BrandSubtitle', parent=styles['Normal'], textColor=BRAND_ACCENT,
        alignment=TA_CENTER, fontSize=10.5
    )
    section_style = ParagraphStyle(
        'SectionTitle', parent=styles['Heading2'], textColor=BRAND_DARK,
        fontSize=11.5, spaceBefore=8, spaceAfter=5
    )
    label_style = ParagraphStyle(
        'FieldLabel', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=9,
        textColor=HexColor('#444444')
    )
    value_style = ParagraphStyle('FieldValue', parent=styles['Normal'], fontSize=9.5)
    mono_style = ParagraphStyle('MonoValue', parent=styles['Normal'], fontName='Courier', fontSize=8.5)
    small_style = ParagraphStyle('SmallText', parent=styles['Normal'], fontSize=8.5, textColor=HexColor('#555555'))
    footer = ParagraphStyle(
        'Footer', parent=styles['Normal'], fontSize=8, textColor=HexColor('#888888'),
        alignment=TA_CENTER
    )

    story = [
        Paragraph('Digital Agreement Signing', title_style),
        Paragraph('Official Agreement Summary &amp; Attachments', subtitle_style),
        Spacer(1, 0.4 * cm),
    ]

    gender_display = agreement.get_gender_display()
    status_display = agreement.get_status_display()
    template_name = agreement.pdf_agreement_name or (
        agreement.pdf_agreement.type_of_agreement if agreement.pdf_agreement else '—'
    )

    national_id_display = '—'
    if agreement.national_id_method == 'fayda_oidc' and agreement.national_id_verified:
        national_id_display = 'Verified via VeriFayda 2.0 (OIDC / eSignet)'
    elif agreement.national_id:
        suffix = ' (Verified via OTP)' if agreement.national_id_verified else ''
        national_id_display = f'{agreement.national_id}{suffix}'

    rows = [
        ('Agreement type', template_name),
        ('Full name', agreement.your_name),
        ("Father's name", agreement.father_name),
        ("Grand father's name", agreement.grand_father_name),
        ('National ID (FAN/FCN)', national_id_display),
        ('Gender', gender_display),
        ('Address', agreement.address),
        ('City', agreement.city),
        ('Nationality', agreement.nationality),
        ('Phone number', agreement.phone_number),
        ('Email', agreement.email_account or '—'),
        ('Submitted on', agreement.submited_date.strftime('%Y-%m-%d %H:%M UTC') if agreement.submited_date else '—'),
        ('Status', status_display.upper()),
    ]

    table_data = [
        [Paragraph(label, label_style), Paragraph(str(value or '—'), value_style)]
        for label, value in rows
    ]
    detail_table = Table(table_data, colWidths=[5.2 * cm, 11.3 * cm])
    detail_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), LIGHT_ROW),
        ('GRID', (0, 0), (-1, -1), 0.4, HexColor('#c5cae9')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(detail_table)
    story.append(Spacer(1, 0.5 * cm))

    # --- Signature, Profile Photo & ID Photo side by side ---
    sig_img = _load_image_flowable(agreement, 'signature', width=4.8 * cm, height=2.6 * cm)
    profile_img = _load_image_flowable(agreement, 'profile_photo', width=4.8 * cm, height=2.6 * cm)
    id_img = _load_image_flowable(agreement, 'photo_of_userID', width=4.8 * cm, height=2.6 * cm)
    media_table = Table(
        [
            [
                Paragraph('Signature', label_style),
                Paragraph('Profile Photo', label_style),
                Paragraph('ID Card Photo', label_style),
            ],
            [
                sig_img if sig_img else Paragraph('(signature not available)', styles['Italic']),
                profile_img if profile_img else Paragraph('(not available)', styles['Italic']),
                id_img if id_img else Paragraph('(not uploaded)', styles['Italic']),
            ],
        ],
        colWidths=[5.5 * cm, 5.5 * cm, 5.5 * cm],
        rowHeights=[0.7 * cm, 3.4 * cm],
    )
    media_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), LIGHT_ROW),
        ('GRID', (0, 0), (-1, -1), 0.4, HexColor('#c5cae9')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    story.append(media_table)

    generated_at = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(
        f'Generated automatically on {generated_at} · '
        f'Digital Agreement Signing Platform', footer
    ))

    # --- Final Page: Certificate of Completion ---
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
    if agreement.national_id_verified:
        method_label = (
            'VeriFayda 2.0 (OIDC / eSignet)'
            if agreement.national_id_method == 'fayda_oidc'
            else 'National ID (Fayda FAN/FCN) OTP'
        )
        cert_rows.append(('Identity Check', Paragraph(method_label, value_style)))
    if agreement.fayda_claims_hash:
        cert_rows.append(('Fayda Claims Hash', Paragraph(agreement.fayda_claims_hash, mono_style)))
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
    summary_bytes = buffer.getvalue()
    buffer.close()

    template_bytes = _get_original_template_pdf_bytes(agreement)
    return _merge_with_template(template_bytes, summary_bytes)
