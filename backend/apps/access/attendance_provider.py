"""Read records from an explicitly approved attendance JSON endpoint."""

import base64
import http.client
import json
from contextlib import closing
from time import monotonic
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.utils.crypto import salted_hmac
from rest_framework.exceptions import APIException, ValidationError

MAX_RESPONSE_BYTES = 512 * 1024
SOCKET_TIMEOUT_SECONDS = 5
RESPONSE_TIMEOUT_SECONDS = 10


class AttendanceProviderError(APIException):
    status_code = 502
    default_detail = "وب‌سرویس حضور و غیاب پاسخ معتبر نداد. آدرس و دسترسی سرویس را بررسی کنید."
    default_code = "attendance_provider_error"


def approved_endpoint(value, organization_slug):
    try:
        endpoint = urlsplit(value)
        valid = (
            value.isascii()
            and not any(character.isspace() or ord(character) < 32 for character in value)
            and not any(character in value for character in "\\?#")
            and endpoint.scheme in {"http", "https"}
            and endpoint.hostname
            and endpoint.username is None
            and endpoint.port != 0
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValidationError({"api_endpoint": "آدرس کامل HTTP یا HTTPS را بدون اطلاعات ورود، پارامتر یا قطعهٔ URL وارد کنید."})
    if f"{organization_slug}={value}" not in settings.ATTENDANCE_API_ALLOWED_ENDPOINTS:
        raise ValidationError({"api_endpoint": "مدیر سرور باید این آدرس را برای سازمان در ATTENDANCE_API_ALLOWED_ENDPOINTS مجاز کند."})
    return endpoint


def _cipher():
    return MultiFernet([
        Fernet(base64.urlsafe_b64encode(salted_hmac(
            "access.attendance-provider-token", "", secret=secret, algorithm="sha256",
        ).digest()))
        for secret in (settings.SECRET_KEY, *settings.SECRET_KEY_FALLBACKS)
    ])


def encrypt_token(token):
    return _cipher().encrypt(token.encode("ascii")).decode("ascii") if token else ""


def fetch_provider_records(device):
    if not device.api_endpoint:
        raise ValidationError("ابتدا آدرس وب‌سرویس را ذخیره کنید.")
    endpoint = approved_endpoint(device.api_endpoint, device.organization.slug)
    headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
    if device.api_token_encrypted:
        if endpoint.scheme != "https":
            raise ValidationError("برای استفاده از توکن، آدرس HTTPS لازم است.")
        try:
            token = _cipher().decrypt(device.api_token_encrypted.encode("ascii")).decode("ascii")
        except (InvalidToken, UnicodeError) as exc:
            raise ValidationError("توکن وب‌سرویس قابل خواندن نیست. آن را دوباره وارد کنید.") from exc
        headers["Authorization"] = f"Bearer {token}"

    # Use a single direct connection so redirects and ambient proxies never forward the token.
    connection_class = http.client.HTTPSConnection if endpoint.scheme == "https" else http.client.HTTPConnection
    deadline = monotonic() + RESPONSE_TIMEOUT_SECONDS
    try:
        with closing(connection_class(endpoint.hostname, endpoint.port, timeout=SOCKET_TIMEOUT_SECONDS)) as connection:
            connection.request("GET", endpoint.path or "/", headers=headers)
            with closing(connection.getresponse()) as response:
                content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
                encoding = response.getheader("Content-Encoding", "identity").strip().lower()
                if response.status != 200 or content_type != "application/json" or encoding != "identity":
                    raise AttendanceProviderError()
                body = bytearray()
                while chunk := response.read1(min(16 * 1024, MAX_RESPONSE_BYTES + 1 - len(body))):
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE_BYTES or monotonic() >= deadline:
                        raise AttendanceProviderError("پاسخ وب‌سرویس از محدودیت حجم یا زمان عبور کرد.")
                if monotonic() >= deadline:
                    raise AttendanceProviderError("مهلت دریافت پاسخ وب‌سرویس گذشت.")
        payload = json.loads(body)
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
        raise AttendanceProviderError() from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
        raise AttendanceProviderError("پاسخ JSON باید آرایهٔ records داشته باشد.")
    return payload["records"]
