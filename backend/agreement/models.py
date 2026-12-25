import hashlib
import json
import mimetypes
import re
import uuid

from django.db import models
from django.core.validators import RegexValidator, FileExtensionValidator, MinLengthValidator
from accounts.models import UserAccounts


# Models class for agreemnt form
class Pdf_agreement(models.Model):
    type_of_agreement = models.CharField(
        max_length=300,
        # Corrected help_text
        help_text="The type or title of the agreement (e.g., 'Rental Agreement')."
    )
    
    pdf_file = models.FileField(
        upload_to='media/PDF_file',
        blank=False,
        default='unknown',
        null=False,
        validators=[
            FileExtensionValidator(['pdf', 'PDF']),
        ]
    )

    pdf_data = models.BinaryField(
        null=True,
        blank=True,
        editable=False,
        help_text='Raw PDF bytes stored in the database so templates survive ephemeral restarts.',
    )

    def get_pdf_bytes(self):
        if self.pdf_file and self.pdf_file.name not in ('', 'unknown'):
            try:
                if self.pdf_file.storage.exists(self.pdf_file.name):
                    with self.pdf_file.open('rb') as f:
                        return f.read()
            except Exception:
                pass
        if self.pdf_data:
            return bytes(self.pdf_data)
        return None

    def save(self, *args, **kwargs):
        if self.pdf_file and self.pdf_file.name not in ('', 'unknown'):
            try:
                if not getattr(self.pdf_file, '_committed', True):
                    self.pdf_file.open('rb')
                    self.pdf_data = self.pdf_file.read()
                    self.pdf_file.seek(0)
                elif not self.pdf_data and self.pdf_file.storage.exists(self.pdf_file.name):
                    with self.pdf_file.open('rb') as f:
                        self.pdf_data = f.read()
            except Exception:
                pass
        super().save(*args, **kwargs)

    def __str__(self):
        return self.type_of_agreement

class Agreement(models.Model):
    
    GENDER_CHOICES=[
        ('M',"Male"),
        ('F',"Female"),
    ]

    STATUS_CHOICES=[
        ('approved',"Approved"),
        ('rejected',"Rejected"),
        ('pending',"Pending"),
    ]

# Owner of the agreement
    user = models.ForeignKey(
        UserAccounts, 
        on_delete=models.CASCADE, 
        null=True, 
        related_name='agreement',
    )
    
# ForeignKey to the Pdf_agreement model
    pdf_agreement = models.ForeignKey(
        Pdf_agreement,
        on_delete=models.SET_NULL,  # Good practice to prevent data loss
        null=True,  # Allows the field to be null if the referenced object is deleted
        blank=False, # We'll make this required in the form
        related_name='agreements_submitted',
        help_text='The specific agreement template this form is for.'
    )
    
    pdf_agreement_name = models.CharField(
        max_length=300,
        blank=True,
        null=True,
        help_text="The name of the agreement template at the time of submission."
    )
# Profile photo of the user 
    profile_photo = models.ImageField(
        upload_to='images/Profile_photo',
        blank=False,
        null=False,
        default='unknown',
        db_column='profile_photo'
    )
    
# Your_name of the user
    your_name = models.CharField(
        blank=False,
        null=False,
        max_length=200,
        default="Unknown", 
        help_text='Enter your Your_name',
        validators=[
            RegexValidator(
                regex=r'^[a-zA-Z\s]+$',
                message='Name can only contain letters and spaces'
            )
        ])  

# Father_name of the user
    father_name = models.CharField(
        blank=False,
        null=False,
        default='unknown',
        max_length=200, 
        help_text='Enter your Father_name',
        validators=[
            RegexValidator(
                regex=r'^[a-zA-Z\s]+$',
                message='Name can only contain letters and spaces'
            )
        ])

# Grand_Father_name of the user 
    grand_father_name = models.CharField(
        blank=False,
        null=False,
        max_length=200,
        default="Unknown", 
        help_text='Enter your Grand_Father_name',
        validators=[
            RegexValidator(
                regex=r'^[a-zA-Z\s]+$',
                message='Name can only contain letters and spaces'
            )
        ]) 
# Gender of the user 
    gender = models.CharField(
        max_length=1,
        choices=GENDER_CHOICES,
        default='M', # Corrected default to be a valid choice
    )

# Address of user
    address = models.CharField(
        max_length=200,
        default='unknown',
        validators=[
            RegexValidator(
                regex=r'^[a-zA-Z0-9\s\-\.,#]+$',
                message="Address can only contain letters, numbers, spaces, and -.,#"
            )
        ],
        help_text="Street address, building, apartment, etc."
    )

# City/town of user    
    city = models.CharField(
        max_length=100,
        default='unknown',
        validators=[
            MinLengthValidator(2),
            RegexValidator(
                regex=r'^[a-zA-Z\s\-]+$',
                message="City name can only contain letters, spaces, and hyphens."
            )
        ],
        help_text="City or town name"
    )

# Nationality of user    
    nationality = models.CharField(
        max_length=100,
        default='unknown',
        validators=[
            MinLengthValidator(2),
            RegexValidator(
                regex=r'^[a-zA-Z\s\-]+$',
                message="Nationality can only contain letters, spaces, and hyphens."
            )
        ],
        help_text="Person's nationality (e.g., American, British)"
    )

# Phone_number of user 
    phone_regex = RegexValidator(
        regex=r'^\+?1?\d{9,15}$', 
        message="Phone number must be entered in the format: '+999999999'. Up to 15 digits allowed."  
    )
    phone_number = models.CharField(
        blank=False,
        default='unknown',
        null=False,
        max_length=17, 
        help_text='Enter you Phone_number',
        validators=[phone_regex]
    )

# Email_account of user 
    email_account = models.EmailField(
        blank=True,
        null=True,
        max_length=200, 
        help_text='Enter you Email_account',
        validators=[
            RegexValidator(
                regex=r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$',
                message='Enter a valid email address.' # Corrected error message
            )
        ])
        
# Submited_date of the Agreement
    submited_date = models.DateTimeField(auto_now_add=True)

# Photo_of_userID (deprecated — kept optional so legacy agreements remain intact)
    photo_of_userID = models.ImageField(
        upload_to='images/userID_photo',
        blank=True,
        null=True,
        default='',
    )

# Ethiopian National ID (Fayda FAN/FCN — 16 digits, verified via OTP or VeriFayda OIDC)
    national_id = models.CharField(
        max_length=16,
        blank=True,
        default='',
        db_index=True,
        validators=[
            RegexValidator(
                regex=r'^\d{16}$',
                message='National ID (Fayda FAN/FCN) must be exactly 16 digits.',
            )
        ],
        help_text='16-digit Ethiopian National ID (Fayda FAN/FCN).',
    )
    national_id_verified = models.BooleanField(
        default=False,
        help_text='True once the National ID has been verified via OTP.',
    )
    national_id_verified_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='Timestamp when the National ID OTP verification succeeded.',
    )
    national_id_method = models.CharField(
        max_length=20,
        blank=True,
        default='',
        help_text='How the National ID was verified: otp or fayda_oidc.',
    )
    fayda_sub = models.CharField(
        max_length=255,
        blank=True,
        default='',
        db_index=True,
        help_text='Pairwise subject identifier returned by VeriFayda 2.0 OIDC.',
    )
    fayda_claims_hash = models.CharField(
        max_length=64,
        blank=True,
        default='',
        help_text='SHA-256 hash of verified identity claims returned by VeriFayda.',
    )
        
# Signature of the user 
    signature = models.ImageField(
        upload_to='images/signatures', 
        blank=False, 
        default='unknown',
        null=False,
    )

# Status of the agreement
    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default='pending',
    )

# Tamper-evident verification record
    verification_code = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        db_index=True,
        help_text='Public code used to verify agreement authenticity.',
    )
    document_hash = models.CharField(
        max_length=64,
        blank=True,
        default='',
        help_text='SHA-256 integrity hash computed from agreement details, template PDF, and signature.',
    )
    submitted_ip = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text='Client IP address captured at submission time.',
    )
    submitted_user_agent = models.CharField(
        max_length=500,
        blank=True,
        default='',
        help_text='Client User-Agent captured at submission time.',
    )

# Persistent DB copies so uploads survive ephemeral container restarts
    profile_photo_data = models.BinaryField(null=True, blank=True, editable=False)
    profile_photo_mime = models.CharField(max_length=100, blank=True, default='')
    photo_of_userID_data = models.BinaryField(null=True, blank=True, editable=False)
    photo_of_userID_mime = models.CharField(max_length=100, blank=True, default='')
    signature_data = models.BinaryField(null=True, blank=True, editable=False)
    signature_mime = models.CharField(max_length=100, blank=True, default='')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Snapshot the loaded status so signals can detect status changes.
        self._original_status = self.status

    def get_file_bytes(self, field_name):
        """Return (bytes, mime_type) for profile_photo, photo_of_userID, or signature.
        Checks file storage first, then falls back to the PostgreSQL copy."""
        if field_name not in ('profile_photo', 'photo_of_userID', 'signature'):
            return None, None
        stored = getattr(self, field_name, None)
        if stored and getattr(stored, 'name', '') not in ('', 'unknown'):
            try:
                if stored.storage.exists(stored.name):
                    with stored.open('rb') as f:
                        content = f.read()
                    mime = getattr(self, f'{field_name}_mime', '') or mimetypes.guess_type(stored.name)[0] or 'image/png'
                    return content, mime
            except Exception:
                pass
        raw = getattr(self, f'{field_name}_data', None)
        if raw:
            mime = getattr(self, f'{field_name}_mime', '') or 'image/png'
            return bytes(raw), mime
        return None, None

    def _capture_media_bytes(self):
        for field_name in ('profile_photo', 'photo_of_userID', 'signature'):
            stored = getattr(self, field_name, None)
            if not stored or getattr(stored, 'name', '') in ('', 'unknown'):
                continue
            data_attr = f'{field_name}_data'
            mime_attr = f'{field_name}_mime'
            try:
                if not getattr(stored, '_committed', True):
                    stored.open('rb')
                    setattr(self, data_attr, stored.read())
                    stored.seek(0)
                    mime = getattr(stored, 'content_type', None) or mimetypes.guess_type(stored.name)[0] or 'image/png'
                    setattr(self, mime_attr, mime)
                elif not getattr(self, data_attr, None) and stored.storage.exists(stored.name):
                    with stored.open('rb') as f:
                        setattr(self, data_attr, f.read())
                    mime = mimetypes.guess_type(stored.name)[0] or 'image/png'
                    setattr(self, mime_attr, mime)
            except Exception:
                pass

    def compute_document_hash(self) -> str:
        """Compute a SHA-256 hex digest over the canonical agreement payload,
        template PDF bytes (when available), and signature image bytes."""
        digest = hashlib.sha256()
        payload = {
            'verification_code': str(self.verification_code),
            'pdf_agreement_id': self.pdf_agreement_id,
            'pdf_agreement_name': self.pdf_agreement_name or '',
            'your_name': self.your_name or '',
            'father_name': self.father_name or '',
            'grand_father_name': self.grand_father_name or '',
            'gender': self.gender or '',
            'address': self.address or '',
            'city': self.city or '',
            'nationality': self.nationality or '',
            'phone_number': self.phone_number or '',
            'email_account': self.email_account or '',
            'national_id': self.national_id or '',
            'national_id_verified': bool(self.national_id_verified),
            'national_id_method': self.national_id_method or '',
            'fayda_sub': self.fayda_sub or '',
            'fayda_claims_hash': self.fayda_claims_hash or '',
        }
        digest.update(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode('utf-8'))

        # Include template PDF bytes if attached and accessible
        if self.pdf_agreement_id and self.pdf_agreement:
            pdf_bytes = self.pdf_agreement.get_pdf_bytes()
            if pdf_bytes:
                digest.update(b'|PDF|')
                digest.update(pdf_bytes)

        # Include signature image bytes if attached and accessible
        sig_bytes, _ = self.get_file_bytes('signature')
        if sig_bytes:
            digest.update(b'|SIG|')
            digest.update(sig_bytes)

        return digest.hexdigest()

    def save(self, *args, **kwargs):
        is_new = self._state.adding
        self._capture_media_bytes()
        super().save(*args, **kwargs)
        if is_new and not self.document_hash:
            self.document_hash = self.compute_document_hash()
            Agreement.objects.filter(pk=self.pk).update(document_hash=self.document_hash)
        self._original_status = self.status

    def __str__(self):
        return f"{self.your_name}'s Agreement"


class AuditLog(models.Model):
    """Immutable audit trail for agreement lifecycle events."""

    ACTION_CHOICES = [
        ('created', 'Created'),
        ('updated', 'Updated'),
        ('status_changed', 'Status Changed'),
        ('deleted', 'Deleted'),
        ('pdf_generated', 'PDF Generated'),
    ]

    agreement_name = models.CharField(
        max_length=250,
        blank=True,
        help_text="Name of the agreement owner at the time of the event."
    )
    agreement_id = models.PositiveIntegerField(
        null=True,
        blank=True,
        db_index=True,
        help_text="ID of the related agreement (kept even after the agreement is deleted)."
    )
    agreement_type = models.CharField(max_length=300, blank=True)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    actor = models.ForeignKey(
        UserAccounts,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
        help_text="User who performed the action (null for system events)."
    )
    actor_name = models.CharField(max_length=150, blank=True)
    details = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name = 'Audit log entry'
        verbose_name_plural = 'Audit logs'

    def __str__(self):
        return f"[{self.timestamp:%Y-%m-%d %H:%M}] {self.action} by {self.actor_name or 'system'}"


class NationalIDOTP(models.Model):
    """Stores hashed 6-digit OTP challenges for verifying a 16-digit Fayda FAN/FCN."""

    user = models.ForeignKey(
        UserAccounts,
        on_delete=models.CASCADE,
        related_name='national_id_otps',
    )
    national_id = models.CharField(max_length=16, db_index=True)
    email = models.EmailField(max_length=200, blank=True, default='')
    otp_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'National ID OTP'
        verbose_name_plural = 'National ID OTPs'

    def __str__(self):
        status_label = 'consumed' if self.consumed else ('verified' if self.verified_at else 'pending')
        return f"{self.user.username} · {self.national_id[-4:]} ({status_label})"


class FaydaVerificationSession(models.Model):
    """Tracks a single VeriFayda 2.0 OIDC / eSignet authorization flow."""

    user = models.ForeignKey(
        UserAccounts,
        on_delete=models.CASCADE,
        related_name='fayda_sessions',
    )
    state = models.CharField(max_length=128, unique=True, db_index=True)
    nonce = models.CharField(max_length=128)
    code_verifier = models.CharField(max_length=128, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    sub = models.CharField(max_length=255, blank=True, default='')
    verified_claims = models.JSONField(default=dict, blank=True)
    claims_hash = models.CharField(max_length=64, blank=True, default='')
    error = models.CharField(max_length=255, blank=True, default='')
    consumed = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Fayda OIDC session'
        verbose_name_plural = 'Fayda OIDC sessions'

    def __str__(self):
        status_label = 'consumed' if self.consumed else ('verified' if self.verified_at else 'pending')
        return f"{self.user.username} · {self.state[:8]} ({status_label})"