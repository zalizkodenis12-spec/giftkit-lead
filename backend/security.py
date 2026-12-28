import hashlib
import hmac
import time
from collections import defaultdict
from fastapi import HTTPException, Request
from config import ADMIN_PASSWORD, SESSION_SECRET, LLM_API_KEY, TG_API_HASH, TG_STRING_SESSION, CONTROL_BOT_TOKEN

SESSION_TTL_SEC = 12 * 3600
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SEC = 15 * 60

_SECRET_BYTES = SESSION_SECRET.encode("utf-8")
_FAILED_ATTEMPTS: dict[str, list[float]] = defaultdict(list)


def _hash_pw(pw: str) -> bytes:
    return hashlib.sha256(pw.encode("utf-8")).digest()


def verify_password(candidate: str) -> bool:
    if not candidate or not ADMIN_PASSWORD or ADMIN_PASSWORD == "ChangeMe_StrongPass_2026!":
        return False
    return hmac.compare_digest(_hash_pw(candidate), _hash_pw(ADMIN_PASSWORD))


def check_login_rate_limit(client_ip: str):
    now = time.time()
    recent = [ts for ts in _FAILED_ATTEMPTS[client_ip] if now - ts < LOCKOUT_SEC]
    _FAILED_ATTEMPTS[client_ip] = recent
    if len(recent) >= MAX_LOGIN_ATTEMPTS:
        wait_min = max(1, int((LOCKOUT_SEC - (now - recent[0])) // 60) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"Забагато невдалих спроб. Спробуйте через {wait_min} хв.",
        )


def record_failed_login(client_ip: str):
    _FAILED_ATTEMPTS[client_ip].append(time.time())


def clear_failed_logins(client_ip: str):
    _FAILED_ATTEMPTS.pop(client_ip, None)


def create_token() -> str:
    exp = str(int(time.time()) + SESSION_TTL_SEC)
    sig = hmac.new(_SECRET_BYTES, exp.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def verify_token(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    exp_str, sig = token.split(".", 1)
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    if time.time() > exp:
        return False
    expected = hmac.new(_SECRET_BYTES, exp_str.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def require_auth(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = auth[7:].strip()
    if not verify_token(token):
        raise HTTPException(status_code=401, detail="Unauthorized")


def sanitize_error(err: Exception) -> str:
    msg = str(err)
    for marker in ("sk-", "AQ.", "AIza", "Bearer ", "api_key", "key="):
        if marker in msg:
            return "API error (details masked)"
    for secret in (LLM_API_KEY, TG_API_HASH, TG_STRING_SESSION, SESSION_SECRET, ADMIN_PASSWORD, CONTROL_BOT_TOKEN):
        if secret and len(secret) >= 6 and secret in msg:
            return "API error (details masked)"
    return msg[:220]
