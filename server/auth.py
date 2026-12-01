import hashlib
import hmac
import re
import secrets
import time
from typing import Optional

from .config import APP_SECRET, SESSION_TTL

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
EDU_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@njust\.edu\.cn$")

CODE_COOLDOWN_SEC = 60
CODE_TTL_SEC = 300
CODE_MAX_ATTEMPTS = 5


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(normalize_email(email)))


def is_njust_edu_email(email: str) -> bool:
    return bool(EDU_EMAIL_RE.match(normalize_email(email)))


def mask_email(email: Optional[str]) -> Optional[str]:
    if not email or "@" not in email:
        return email
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "***"
    elif len(local) <= 5:
        masked_local = local[:2] + "***"
    else:
        masked_local = local[:3] + "***"
    return f"{masked_local}@{domain}"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if not stored or ":" not in stored:
        return False
    try:
        salt_hex, hash_hex = stored.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False


def sign_session(user_id: str, token_version: int = 1) -> str:
    exp = int(time.time()) + SESSION_TTL
    payload = f"{user_id}.{int(token_version)}.{exp}"
    sig = hmac.new(APP_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_session(token: Optional[str]) -> Optional[tuple[str, int]]:
    if not token:
        return None
    parts = token.split(".")
    try:
        if len(parts) == 4:
            user_id, ver_str, exp_str, sig = parts
            token_version = int(ver_str)
            payload = f"{user_id}.{ver_str}.{exp_str}"
        elif len(parts) == 3:
            user_id, exp_str, sig = parts
            token_version = 1
            payload = f"{user_id}.{exp_str}"
        else:
            return None

        if int(exp_str) < int(time.time()):
            return None
        expected = hmac.new(APP_SECRET.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        return user_id, token_version
    except Exception:
        return None


def _hash_code(email: str, purpose: str, code: str) -> str:
    raw = f"{APP_SECRET}:{purpose}:{email}:{code}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def create_code(conn, email: str, purpose: str, user_id: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
    email = normalize_email(email)
    now = int(time.time())
    recent = conn.execute(
        "SELECT created_at FROM email_codes WHERE email = ? AND purpose = ? ORDER BY id DESC LIMIT 1",
        (email, purpose),
    ).fetchone()
    if recent and (now - int(recent["created_at"])) < CODE_COOLDOWN_SEC:
        wait = CODE_COOLDOWN_SEC - (now - int(recent["created_at"]))
        return None, f"发送过于频繁，请 {wait} 秒后再试"

    code = f"{secrets.randbelow(1000000):06d}"
    code_hash = _hash_code(email, purpose, code)
    conn.execute(
        """
        INSERT INTO email_codes (purpose, email, user_id, code_hash, expires_at, attempts, used, created_at)
        VALUES (?, ?, ?, ?, ?, 0, 0, ?)
        """,
        (purpose, email, user_id, code_hash, now + CODE_TTL_SEC, now),
    )
    conn.commit()
    return code, None


def verify_code(conn, email: str, purpose: str, code: str, user_id: Optional[str] = None) -> tuple[bool, Optional[str]]:
    email = normalize_email(email)
    code = (code or "").strip()
    if not re.match(r"^\d{6}$", code):
        return False, "请输入 6 位数字验证码"

    row = conn.execute(
        """
        SELECT * FROM email_codes
        WHERE email = ? AND purpose = ? AND used = 0
        ORDER BY id DESC LIMIT 1
        """,
        (email, purpose),
    ).fetchone()
    if not row:
        return False, "请先获取邮箱验证码"
    if user_id and row["user_id"] and row["user_id"] != user_id:
        return False, "验证码与当前账号不匹配"

    now = int(time.time())
    if now > int(row["expires_at"]):
        return False, "验证码已过期，请重新获取"
    if int(row["attempts"]) >= CODE_MAX_ATTEMPTS:
        return False, "输错次数过多，请重新获取验证码"

    expected_hash = _hash_code(email, purpose, code)
    if not hmac.compare_digest(expected_hash, row["code_hash"]):
        conn.execute("UPDATE email_codes SET attempts = attempts + 1 WHERE id = ?", (row["id"],))
        conn.commit()
        left = CODE_MAX_ATTEMPTS - int(row["attempts"]) - 1
        return False, f"验证码不正确（剩余 {max(left, 0)} 次机会）"

    conn.execute("UPDATE email_codes SET used = 1 WHERE id = ?", (row["id"],))
    conn.commit()
    return True, None
