"""Runtime policy. Public traffic must pass through the loopback HTTPS proxy."""
import ipaddress
import os
import re


def production_host(env):
    if env.get("APP_ENV") == "development":
        return None
    if env.get("APP_ENV") != "production":
        raise RuntimeError("Set APP_ENV to development or production")
    for flag in ("DEV_MAILBOX", "ALLOW_LEGACY_LOGIN", "LOCAL_POSTGRES", "PG_TEST"):
        if env.get(flag, "0") != "0":
            raise RuntimeError(f"Forbidden in production: {flag}")
    if env.get("CODESPACE_NAME") or env.get("PGSSLMODE", "verify-full") != "verify-full":
        raise RuntimeError("Invalid production transport settings")
    host = env.get("PUBLIC_HOST", "")
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}",host):
        raise RuntimeError("PUBLIC_HOST must be a DNS name without scheme or port")
    for key in ("KAVENEGAR_KEY","KAVENEGAR_TEMPLATE","SMTP_HOST","SMTP_FROM"):
        if not env.get(key,"").strip():
            raise RuntimeError(f"Missing production setting: {key}")
    for key in ("GOOGLE_CLIENT","SMTP"):
        pair = ("GOOGLE_CLIENT_ID","GOOGLE_CLIENT_SECRET") if key=="GOOGLE_CLIENT" else ("SMTP_USER","SMTP_PASSWORD")
        if bool(env.get(pair[0])) != bool(env.get(pair[1])):
            raise RuntimeError(f"Incomplete settings: {key}")
    return host


def proxy_client(headers, expected):
    if headers.get("host") != expected or headers.get("x-forwarded-proto") != "https":
        return None
    try:
        return str(ipaddress.ip_address(headers.get("x-real-ip", "")))
    except ValueError:
        return None


def demo_allowed():
    return os.getenv("APP_ENV") == "development"
