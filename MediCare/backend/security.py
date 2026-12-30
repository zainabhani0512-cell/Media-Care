import hashlib
import secrets
from datetime import datetime

from Project_database import get_connection
from errors import ApiError

# الجلسات محفوظة في جدول sessions (مش في الذاكرة بس)، فلو السيرفر اتقفل واشتغل تاني
# التطبيقات بتفضل داخلة وبتكمّل تستقبل التذكيرات. القاموس ده cache بس.
active_tokens: dict[str, int] = {}


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return hash_password(plain_password) == hashed_password


def create_token(user_id: int) -> str:
    token = secrets.token_hex(16)
    with get_connection() as con:
        con.execute("INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                    (token, user_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    active_tokens[token] = user_id
    return token


def revoke_token(token: str) -> None:
    active_tokens.pop(token, None)
    with get_connection() as con:
        con.execute("DELETE FROM sessions WHERE token = ?", (token,))


def _lookup_token(token: str):
    if token in active_tokens:
        return active_tokens[token]
    with get_connection() as con:
        row = con.execute(
            "SELECT s.user_id FROM sessions s JOIN users u ON u.user_id = s.user_id WHERE s.token = ?",
            (token,),
        ).fetchone()
    if row:
        active_tokens[token] = row["user_id"]
        return row["user_id"]
    return None


def get_current_user_id(authorization: str | None) -> int:
    """بياخد قيمة الـ header «Authorization: Bearer <token>» ويرجّع رقم المستخدم، أو 401."""
    if not authorization:
        raise ApiError(401, "Missing Authorization header")
    token = authorization.replace("Bearer ", "").strip()
    user_id = _lookup_token(token)
    if not user_id:
        raise ApiError(401, "Invalid or expired token")
    return user_id
