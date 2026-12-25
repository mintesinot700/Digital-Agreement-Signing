from django.urls import path
from .views import (
    AgreementCreateView,
    AgreementDetailView,
    AgreementFileView,
    AgreementListView,
    AgreementPDFDownloadView,
    AgreementVerifyView,
    MyAgreementsListView,
    NationalIDSendOTPView,
    NationalIDVerifyOTPView,
    pdf_file_view,
    pdf_sample_view,
    Pdf_agreementCreateView,
    Pdf_agreementUpdateDestroyView,
    Pdf_agreementListView,
    AuditLogListView,
    FaydaAuthorizeView,
    FaydaCallbackView,
    FaydaSessionView,
    FaydaStatusView,
)

urlpatterns = [
    # agreement
    path('agreement/', AgreementCreateView.as_view(), name="agreement-create"),
    path('agreement_list/', AgreementListView.as_view(), name="agreement-list"),
    path('agreement/<int:pk>/', AgreementDetailView.as_view(), name="agreement-datail"),
    path('agreement/<int:pk>/file/<str:field_name>/', AgreementFileView.as_view(), name="agreement-file"),
    path('agreement/<int:pk>/pdf/', AgreementPDFDownloadView.as_view(), name="agreement-pdf"),
    path('my-agreements/', MyAgreementsListView.as_view(), name="my-agreements"),

    # National ID (Fayda FAN/FCN) OTP verification
    path('national-id/send-otp/', NationalIDSendOTPView.as_view(), name="national-id-send-otp"),
    path('national-id/verify-otp/', NationalIDVerifyOTPView.as_view(), name="national-id-verify-otp"),

    # VeriFayda 2.0 (OIDC / eSignet)
    path('fayda/status/', FaydaStatusView.as_view(), name="fayda-status"),
    path('fayda/authorize/', FaydaAuthorizeView.as_view(), name="fayda-authorize"),
    path('fayda/callback/', FaydaCallbackView.as_view(), name="fayda-callback"),
    path('fayda/session/<str:state>/', FaydaSessionView.as_view(), name="fayda-session"),

    # public verification
    path('verify/<uuid:verification_code>/', AgreementVerifyView.as_view(), name="agreement-verify"),

    # pdf_agreements (templates)
    path('pdf/sample/', pdf_sample_view, name='pdf-sample'),
    path('pdf/<int:pk>/', pdf_file_view, name='pdf_file_view'),
    path('pdf_agreement/', Pdf_agreementListView.as_view(), name="pdf-agreement-list"),
    path('pdf_agreement/create/', Pdf_agreementCreateView.as_view(), name="pdf-agreement-create"),
    path('pdf_agreement/<int:pk>/', Pdf_agreementUpdateDestroyView.as_view(), name="pdf-agreement-detail"),

    # audit trail
    path('audit-log/', AuditLogListView.as_view(), name="audit-log"),
]
