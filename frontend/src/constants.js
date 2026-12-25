// Authentication Tokens (keeping your original structure)
export const TOKENS = {
  ACCESS: "access",
  REFRESH: "refresh"
};

// Admin Constants (new additions)
export const ADMIN = {
  ROLE: "is_admin",
  DASHBOARD_PATH: "/admin/dashboard"
};

// Maintain your original exports
export const ACCESS_TOKEN = TOKENS.ACCESS;
export const REFRESH_TOKEN = TOKENS.REFRESH;
export const IS_ADMIN = ADMIN.ROLE;

// API Endpoints (optional but recommended)
export const API_ENDPOINTS = {
  LOGIN: "api/token/",
  REFRESH: "api/token/refresh/",
  LOGOUT: "api/user/logout/",
  REGISTER: "api/user/register/",
  VERIFY_ADMIN: "api/verify-admin/",
  AGREEMENT_LIST: "api/agreement_list/",
  MY_AGREEMENTS: "api/my-agreements/",
  USER_LIST: "api/UserListView/",
  PDF_AGREEMENTS: "api/pdf_agreement/",
  AUDIT_LOG: "api/audit-log/",
  VERIFY: "api/verify/",
  SEND_NATIONAL_ID_OTP: "api/national-id/send-otp/",
  VERIFY_NATIONAL_ID_OTP: "api/national-id/verify-otp/",
  FAYDA_STATUS: "api/fayda/status/",
  FAYDA_AUTHORIZE: "api/fayda/authorize/",
  FAYDA_SESSION: "api/fayda/session/"
};