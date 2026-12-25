import hashlib
import hmac
from io import BytesIO
import mimetypes
from pathlib import Path
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAdminUser, IsAuthenticated, AllowAny
from rest_framework.generics import ListAPIView, CreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework import status
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser

from config.pagination import StandardResultsSetPagination
from .models import Agreement, Pdf_agreement, AuditLog, NationalIDOTP
from .pdf_service import generate_agreement_pdf
from .signals import audit_actor, log_action
from .serializers import AgreementSerializer, Pdf_agreementSerializer, AuditLogSerializer

FAYDA_FIN_RE = re.compile(r'^\d{12}$')
OTP_RE = re.compile(r'^\d{6}$')
OTP_TTL_SECONDS = 600  # 10 minutes
OTP_MAX_ATTEMPTS = 5


def _hash_otp(code: str) -> str:
    return hashlib.sha256(f'{settings.SECRET_KEY}:{code}'.encode('utf-8')).hexdigest()


def _is_otp_demo_mode() -> bool:
    import os
    flag = os.environ.get('OTP_DEMO_MODE', '').strip().lower()
    if flag in ('1', 'true', 'yes', 'on'):
        return True
    if flag in ('0', 'false', 'no', 'off'):
        return False
    return 'console.EmailBackend' in getattr(settings, 'EMAIL_BACKEND', '')


def _get_client_ip(request):
    forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded_for:
        return forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR') or None


# Create an Agreement by the Authenticated user
class AgreementCreateView(CreateAPIView):
    parser_classes = (JSONParser, MultiPartParser, FormParser)
    permission_classes = [IsAuthenticated]
    serializer_class = AgreementSerializer

    def perform_create(self, serializer):
        national_id = serializer.validated_data.get('national_id', '')
        otp_record = (
            NationalIDOTP.objects.filter(
                user=self.request.user,
                national_id=national_id,
                verified_at__isnull=False,
                consumed=False,
                verified_at__gte=timezone.now() - timedelta(hours=1),
            )
            .order_by('-verified_at')
            .first()
        )
        if not otp_record:
            raise ValidationError({
                'national_id': 'Please verify your 12-digit National ID (Fayda FIN) via OTP before submitting.'
            })

        user_agent = (self.request.META.get('HTTP_USER_AGENT') or '')[:500]
        with audit_actor(self.request.user):
            serializer.save(
                user=self.request.user,
                submitted_ip=_get_client_ip(self.request),
                submitted_user_agent=user_agent,
                national_id_verified=True,
                national_id_verified_at=otp_record.verified_at,
            )
        otp_record.consumed = True
        otp_record.save(update_fields=['consumed'])


# List of the logged-in user's own agreements
class MyAgreementsListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AgreementSerializer

    def get_queryset(self):
        return (Agreement.objects
                .filter(user=self.request.user)
                .select_related('user')
                .order_by('-submited_date'))


# View List of Agreements by the Admin
class AgreementListView(ListAPIView):
    permission_classes = [IsAdminUser]
    serializer_class = AgreementSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        queryset = (Agreement.objects
                    .select_related('user')
                    .all()
                    .order_by('-submited_date'))
        # Optional filtering: /api/agreement_list/?status=pending
        status_filter = self.request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(your_name__icontains=search)
        return queryset


# Get detail of Agreement, update and Delete by the Admin
class AgreementDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get_object(self, pk):
        try:
            return Agreement.objects.select_related('user').get(pk=pk)
        except Agreement.DoesNotExist:
            return None

    def get(self, request, pk):
        agreement = self.get_object(pk)
        if not agreement:
            return Response(
                {'detail': 'Agreement not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        serializer = AgreementSerializer(agreement, context={'request': request})
        return Response(serializer.data)

    def patch(self, request, pk):
        agreement = self.get_object(pk)
        if not agreement:
            return Response(
                {'detail': 'Agreement not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        serializer = AgreementSerializer(
            agreement, data=request.data, partial=True, context={'request': request}
        )
        if serializer.is_valid():
            with audit_actor(request.user):
                serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        agreement = self.get_object(pk)
        if agreement is None:
            return Response({'detail': 'agreement not found'}, status=status.HTTP_404_NOT_FOUND)
        with audit_actor(request.user):
            agreement.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# Serve sensitive uploaded agreement files (profile photo, ID photo, signature)
# strictly to the agreement owner or an admin.
class AgreementFileView(APIView):
    permission_classes = [IsAuthenticated]
    ALLOWED_FIELDS = {'profile_photo', 'photo_of_userID', 'signature'}

    def get(self, request, pk, field_name):
        if field_name not in self.ALLOWED_FIELDS:
            return Response({'detail': 'File not found.'}, status=status.HTTP_404_NOT_FOUND)

        agreement = Agreement.objects.filter(pk=pk).first()
        if not agreement:
            return Response({'detail': 'Agreement not found.'}, status=status.HTTP_404_NOT_FOUND)

        if not (request.user.is_staff or request.user.is_superuser
                or agreement.user_id == request.user.id):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        content, content_type = agreement.get_file_bytes(field_name)
        if not content:
            return Response({'detail': 'File not found.'}, status=status.HTTP_404_NOT_FOUND)

        stored = getattr(agreement, field_name, None)
        filename = Path(stored.name).name if stored and stored.name else f'{field_name}.png'
        response = FileResponse(
            BytesIO(content),
            content_type=content_type or 'application/octet-stream',
        )
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, max-age=300'
        return response


# Download a generated summary PDF of an agreement (admin, or the owner)
class AgreementPDFDownloadView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        agreement = Agreement.objects.filter(pk=pk).first()
        if not agreement:
            return Response({'detail': 'Agreement not found'}, status=status.HTTP_404_NOT_FOUND)

        if not (request.user.is_staff or request.user.is_superuser
                or agreement.user_id == request.user.id):
            return Response({'detail': 'Permission denied.'}, status=status.HTTP_403_FORBIDDEN)

        verification_url = request.build_absolute_uri(f'/verify/{agreement.verification_code}')
        pdf_bytes = generate_agreement_pdf(agreement, verification_url=verification_url)
        log_action(
            agreement,
            'pdf_generated',
            details=f'Summary PDF generated by {request.user.username}.',
            actor=request.user,
        )
        filename = f"agreement_{agreement.pk}_{agreement.your_name.replace(' ', '_')}.pdf"
        response = FileResponse(BytesIO(pdf_bytes), content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


# Public read-only verification endpoint — confirms agreement authenticity without
# exposing sensitive PII (email, phone, address, ID photo, profile photo, signature).
class AgreementVerifyView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, verification_code):
        agreement = Agreement.objects.filter(verification_code=verification_code).first()
        if not agreement:
            return Response(
                {'valid': False, 'detail': 'No agreement found for this verification code.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        events = [
            {
                'action': entry.action,
                'action_display': entry.get_action_display(),
                'timestamp': entry.timestamp,
            }
            for entry in AuditLog.objects.filter(agreement_id=agreement.pk).order_by('timestamp')
        ]

        masked_nid = ''
        if agreement.national_id and len(agreement.national_id) == 12:
            masked_nid = f'••••••••{agreement.national_id[-4:]}'

        return Response({
            'valid': True,
            'verification_code': str(agreement.verification_code),
            'document_hash': agreement.document_hash,
            'agreement_type': agreement.pdf_agreement_name or '—',
            'signer_name': agreement.your_name,
            'national_id_masked': masked_nid,
            'national_id_verified': bool(agreement.national_id_verified),
            'status': agreement.status,
            'status_display': agreement.get_status_display(),
            'submitted_at': agreement.submited_date,
            'events': events,
        }, status=status.HTTP_200_OK)


class NationalIDSendOTPView(APIView):
    """POST /api/national-id/send-otp/ — generate and send a 6-digit OTP for a
    12-digit Ethiopian National ID (Fayda FIN).

    Currently delivers via the configured Django email backend (pluggable for
    SMS or live Fayda eKYC later). Returns `demo_otp` only when running in demo
    mode (console email backend or OTP_DEMO_MODE=1)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        national_id = str(request.data.get('national_id') or '').strip()
        if not FAYDA_FIN_RE.match(national_id):
            return Response(
                {'national_id': 'National ID (Fayda FIN) must be exactly 12 digits.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = str(request.data.get('email') or request.user.email or '').strip().lower()
        code = f'{secrets.randbelow(1_000_000):06d}'
        expires_at = timezone.now() + timedelta(seconds=OTP_TTL_SECONDS)

        NationalIDOTP.objects.create(
            user=request.user,
            national_id=national_id,
            email=email,
            otp_hash=_hash_otp(code),
            expires_at=expires_at,
        )

        if email and '@' in email:
            try:
                send_mail(
                    subject='Your National ID verification code — SignFlow',
                    message=(
                        f'Your 6-digit verification code for National ID '
                        f'••••••••{national_id[-4:]} is:\n\n'
                        f'    {code}\n\n'
                        f'This code expires in 10 minutes. Do not share it with anyone.'
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[email],
                    fail_silently=True,
                )
            except Exception:
                pass

        payload = {
            'message': f'A 6-digit OTP has been sent to {email or "your registered contact"}.',
            'national_id': national_id,
            'expires_in_seconds': OTP_TTL_SECONDS,
            'delivery': 'email',
        }
        if _is_otp_demo_mode():
            payload['demo_otp'] = code
        return Response(payload, status=status.HTTP_200_OK)


class NationalIDVerifyOTPView(APIView):
    """POST /api/national-id/verify-otp/ — verify a 6-digit OTP for a 12-digit
    Ethiopian National ID (Fayda FIN)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        national_id = str(request.data.get('national_id') or '').strip()
        otp_code = str(request.data.get('otp') or '').strip()

        if not FAYDA_FIN_RE.match(national_id):
            return Response(
                {'national_id': 'National ID (Fayda FIN) must be exactly 12 digits.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not OTP_RE.match(otp_code):
            return Response(
                {'otp': 'OTP code must be exactly 6 digits.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        record = (
            NationalIDOTP.objects.filter(
                user=request.user,
                national_id=national_id,
                consumed=False,
            )
            .order_by('-created_at')
            .first()
        )
        if not record:
            return Response(
                {'detail': 'No pending OTP found for this National ID. Please request a new code.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if record.expires_at < timezone.now():
            return Response(
                {'detail': 'OTP has expired. Please request a new code.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if record.attempts >= OTP_MAX_ATTEMPTS:
            return Response(
                {'detail': 'Too many incorrect attempts. Please request a new OTP.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        if not hmac.compare_digest(record.otp_hash, _hash_otp(otp_code)):
            record.attempts += 1
            record.save(update_fields=['attempts'])
            return Response(
                {'detail': 'Invalid OTP code. Please try again.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not record.verified_at:
            record.verified_at = timezone.now()
            record.save(update_fields=['verified_at'])

        return Response({
            'verified': True,
            'national_id': national_id,
            'verified_at': record.verified_at,
        }, status=status.HTTP_200_OK)


class Pdf_agreementCreateView(CreateAPIView):
    serializer_class = Pdf_agreementSerializer
    permission_classes = [IsAdminUser]


class Pdf_agreementUpdateDestroyView(RetrieveUpdateDestroyAPIView):
    serializer_class = Pdf_agreementSerializer
    permission_classes = [IsAdminUser]

    def get_object(self):
        pk = self.kwargs.get('pk')
        return get_object_or_404(Pdf_agreement, pk=pk)


class Pdf_agreementListView(ListAPIView):
    queryset = Pdf_agreement.objects.all().order_by('id')
    serializer_class = Pdf_agreementSerializer
    permission_classes = [AllowAny]

    def get_serializer_context(self):
        return {'request': self.request}


# Sample agreement bundled with the app. Served whenever a Pdf_agreement row
# has no usable file behind it (demo rows, or uploads lost on the ephemeral
# free-tier disk after a deploy/restart).
SAMPLE_AGREEMENT_PDF = Path(__file__).resolve().parent / 'files' / 'sample_rental_agreement.pdf'


def pdf_sample_view(request):
    """Serve the bundled sample agreement directly — no DB row required."""
    response = FileResponse(SAMPLE_AGREEMENT_PDF.open('rb'), content_type='application/pdf')
    response['Content-Disposition'] = 'inline; filename="sample_rental_agreement.pdf"'
    response['X-Frame-Options'] = 'ALLOWALL'  # allows iframe embedding for this response only
    return response


def pdf_file_view(request, pk):
    pdf = get_object_or_404(Pdf_agreement, pk=pk)
    pdf_bytes = pdf.get_pdf_bytes()
    if pdf_bytes:
        filename = Path(pdf.pdf_file.name).name if pdf.pdf_file and pdf.pdf_file.name not in ('', 'unknown') else 'agreement.pdf'
        response = FileResponse(BytesIO(pdf_bytes), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        response['X-Frame-Options'] = 'ALLOWALL'  # allows iframe embedding for this response only
        return response
    response = FileResponse(SAMPLE_AGREEMENT_PDF.open('rb'), content_type='application/pdf')
    response['Content-Disposition'] = 'inline; filename="sample_rental_agreement.pdf"'
    response['X-Frame-Options'] = 'ALLOWALL'  # allows iframe embedding for this response only
    return response


# Audit trail — admin only
class AuditLogListView(ListAPIView):
    permission_classes = [IsAdminUser]
    serializer_class = AuditLogSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return AuditLog.objects.select_related('actor').all()
