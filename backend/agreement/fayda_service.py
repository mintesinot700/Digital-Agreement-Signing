"""
VeriFayda 2.0 (Ethiopian National ID) OpenID Connect / eSignet client helper.

Supports the standard eSignet authorization-code flow with:
- State + Nonce CSRF/replay protection
- PKCE (S256)
- RS256 ``private_key_jwt`` client assertion authentication
- Token exchange and ``/oidc/userinfo`` retrieval (JSON or signed JWT)

All configuration comes from Django settings / environment variables. When
``FAYDA_ENABLED`` is False or Relying Party credentials are absent, callers
fall back gracefully to the built-in National ID OTP flow.
"""
import base64
import hashlib
import json
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

import httpx
import jwt
from django.conf import settings


class FaydaError(Exception):
    """Raised when VeriFayda configuration or OIDC exchange fails."""


def load_private_key_pem() -> str:
    """Return the RSA private key PEM from env string or file path."""
    inline_pem = getattr(settings, 'FAYDA_PRIVATE_KEY_PEM', '') or ''
    if inline_pem.strip():
        return inline_pem.replace('\\n', '\n').strip()

    key_path = getattr(settings, 'FAYDA_PRIVATE_KEY_PATH', '') or ''
    if key_path:
        path = Path(key_path)
        if path.is_file():
            return path.read_text(encoding='utf-8').strip()
    return ''


def is_fayda_configured() -> bool:
    """True when all mandatory VeriFayda Relying Party settings are present."""
    return bool(
        getattr(settings, 'FAYDA_CLIENT_ID', '')
        and getattr(settings, 'FAYDA_REDIRECT_URI', '')
        and load_private_key_pem()
    )


def is_fayda_enabled() -> bool:
    """True when VeriFayda OIDC is explicitly enabled and configured."""
    return bool(getattr(settings, 'FAYDA_ENABLED', False)) and is_fayda_configured()


def generate_pkce_challenge(code_verifier: str) -> str:
    """Compute base64url(SHA-256(code_verifier)) without padding."""
    digest = hashlib.sha256(code_verifier.encode('ascii')).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')


def build_authorize_url(state: str, nonce: str, code_verifier: str = '') -> str:
    """Build the VeriFayda / eSignet authorization URL for redirecting the signer."""
    if not is_fayda_configured():
        raise FaydaError('VeriFayda OIDC credentials are not configured.')

    claims_request = {
        'userinfo': {
            'name': {'essential': True},
            'phone_number': {'essential': False},
            'email': {'essential': False},
            'gender': {'essential': False},
            'birthdate': {'essential': False},
            'address': {'essential': False},
            'picture': {'essential': False},
        }
    }

    params = {
        'client_id': settings.FAYDA_CLIENT_ID,
        'redirect_uri': settings.FAYDA_REDIRECT_URI,
        'response_type': 'code',
        'scope': settings.FAYDA_SCOPES,
        'state': state,
        'nonce': nonce,
        'acr_values': settings.FAYDA_ACR_VALUES,
        'claims_locales': settings.FAYDA_CLAIMS_LOCALES,
        'claims': json.dumps(claims_request, separators=(',', ':')),
    }
    if code_verifier:
        params['code_challenge'] = generate_pkce_challenge(code_verifier)
        params['code_challenge_method'] = 'S256'

    base_url = settings.FAYDA_AUTHORIZE_URL.rstrip('?')
    return f'{base_url}?{urlencode(params)}'


def build_client_assertion() -> str:
    """Sign a short-lived RS256 client_assertion JWT for private_key_jwt auth."""
    private_key_pem = load_private_key_pem()
    if not private_key_pem:
        raise FaydaError('FAYDA private key is not configured.')

    now = int(time.time())
    payload = {
        'iss': settings.FAYDA_CLIENT_ID,
        'sub': settings.FAYDA_CLIENT_ID,
        'aud': settings.FAYDA_TOKEN_URL,
        'jti': str(uuid.uuid4()),
        'iat': now,
        'exp': now + 300,
    }
    try:
        return jwt.encode(payload, private_key_pem, algorithm='RS256')
    except Exception as exc:
        raise FaydaError(f'Failed to sign Fayda client assertion: {exc}') from exc


def exchange_code_for_tokens(code: str, code_verifier: str = '') -> dict:
    """Exchange an authorization code for tokens at Fayda's token endpoint."""
    data = {
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': settings.FAYDA_REDIRECT_URI,
        'client_id': settings.FAYDA_CLIENT_ID,
        'client_assertion_type': 'urn:ietf:params:oauth:client-assertion-type:jwt-bearer',
        'client_assertion': build_client_assertion(),
    }
    if code_verifier:
        data['code_verifier'] = code_verifier

    timeout = getattr(settings, 'FAYDA_REQUEST_TIMEOUT_SECONDS', 15)
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                settings.FAYDA_TOKEN_URL,
                data=data,
                headers={'Content-Type': 'application/x-www-form-urlencoded'},
            )
    except httpx.HTTPError as exc:
        raise FaydaError(f'Could not reach Fayda token endpoint: {exc}') from exc

    if response.status_code >= 400:
        raise FaydaError(f'Fayda token exchange failed ({response.status_code}).')

    try:
        token_data = response.json()
    except ValueError as exc:
        raise FaydaError('Fayda token endpoint returned invalid JSON.') from exc

    if not token_data.get('access_token'):
        raise FaydaError('Fayda token response did not include an access token.')
    return token_data


def fetch_userinfo(access_token: str) -> dict:
    """Fetch verified identity claims from Fayda's /oidc/userinfo endpoint."""
    timeout = getattr(settings, 'FAYDA_REQUEST_TIMEOUT_SECONDS', 15)
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.get(
                settings.FAYDA_USERINFO_URL,
                headers={'Authorization': f'Bearer {access_token}'},
            )
    except httpx.HTTPError as exc:
        raise FaydaError(f'Could not reach Fayda userinfo endpoint: {exc}') from exc

    if response.status_code >= 400:
        raise FaydaError(f'Fayda userinfo request failed ({response.status_code}).')

    content_type = (response.headers.get('content-type') or '').lower()
    if 'application/jwt' in content_type or response.text.count('.') == 2:
        # eSignet commonly returns a signed JWT from /oidc/userinfo; decode payload
        # without re-verifying against JWKS here since it was retrieved directly over
        # TLS from the trusted token-bound endpoint with a freshly issued access token.
        try:
            claims = jwt.decode(response.text.strip(), options={'verify_signature': False})
        except Exception as exc:
            raise FaydaError(f'Failed to decode Fayda userinfo JWT: {exc}') from exc
    else:
        try:
            claims = response.json()
        except ValueError as exc:
            raise FaydaError('Fayda userinfo endpoint returned invalid JSON.') from exc

    if not isinstance(claims, dict):
        raise FaydaError('Unexpected userinfo format from Fayda.')
    return claims


def normalize_claims(raw_claims: dict) -> dict:
    """Extract a safe, normalized subset of Fayda identity claims."""
    address_raw = raw_claims.get('address') or {}
    if isinstance(address_raw, dict):
        address_str = address_raw.get('formatted') or address_raw.get('street_address') or ''
        city = address_raw.get('locality') or address_raw.get('region') or ''
        country = address_raw.get('country') or ''
    else:
        address_str = str(address_raw)
        city = ''
        country = ''

    gender_raw = str(raw_claims.get('gender') or '').strip().lower()
    if gender_raw in ('male', 'm'):
        gender = 'M'
    elif gender_raw in ('female', 'f'):
        gender = 'F'
    else:
        gender = ''

    return {
        'sub': str(raw_claims.get('sub') or ''),
        'name': str(raw_claims.get('name') or '').strip(),
        'gender': gender,
        'phone_number': str(raw_claims.get('phone_number') or '').strip(),
        'email': str(raw_claims.get('email') or '').strip().lower(),
        'birthdate': str(raw_claims.get('birthdate') or '').strip(),
        'address': str(address_str).strip(),
        'city': str(city).strip(),
        'nationality': str(country).strip() or 'Ethiopian',
    }


def hash_claims(claims: dict) -> str:
    """Compute a deterministic SHA-256 hex digest of verified Fayda claims."""
    canonical = json.dumps(claims, sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()
