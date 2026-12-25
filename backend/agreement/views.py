from io import BytesIO
import mimetypes
from pathlib import Path

from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAdminUser, IsAuthenticated, AllowAny
from rest_framework.generics import ListAPIView, CreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework import status
from rest_framework.parsers import JSONParser, MultiPartParser, FormParser

from config.pagination import StandardResultsSetPagination
from .models import Agreement, Pdf_agreement, AuditLog
from .pdf_service import generate_agreement_pdf
from .signals import audit_actor, log_action
from .serializers import AgreementSerializer, Pdf_agreementSerializer, AuditLogSerializer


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
        user_agent = (self.request.META.get('HTTP_USER_AGENT') or '')[:500]
        with audit_actor(self.request.user):
            serializer.save(
                user=self.request.user,
                submitted_ip=_get_client_ip(self.request),
                submitted_user_agent=user_agent,
            )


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

        return Response({
            'valid': True,
            'verification_code': str(agreement.verification_code),
            'document_hash': agreement.document_hash,
            'agreement_type': agreement.pdf_agreement_name or '—',
            'signer_name': agreement.your_name,
            'status': agreement.status,
            'status_display': agreement.get_status_display(),
            'submitted_at': agreement.submited_date,
            'events': events,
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
