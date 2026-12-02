import os
import secrets
from functools import wraps
from flask import g, jsonify, request
from itsdangerous import BadData, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from database.connection import get_connection

# Signs the login tokens. Must come from the root .env (loaded by database.connection above); no default, because a
# key written in the code is public and would let anyone make an admin token. Tests set their own key (conftest.py).
SECRET_KEY = os.getenv("SECRET_KEY", "")
if len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY is missing or too short (root .env). Make one with: "
                       "python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
TOKEN_SALT = "recruittrack-auth-token"
TOKEN_MAX_AGE = 60 * 60 * 24  # 24 hours

_serializer = URLSafeTimedSerializer(SECRET_KEY)


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="pbkdf2:sha256")


# Login timing: checking a real hash takes a noticeable time (pbkdf2, many rounds). If a login for an unknown email
# answered at once, the time alone would tell an attacker which emails have accounts. So an unknown email (or a seed
# placeholder) is checked against this hash instead: same work, same time, and it can never match, because it is
# made from a random value nobody knows. Made once when the app starts.
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def verify_password(password_hash: str | None, password: str) -> bool:
    if not password_hash or "placeholder" in password_hash:
        check_password_hash(DUMMY_PASSWORD_HASH, password)  # same time as a real check; result ignored
        return False
    return check_password_hash(password_hash, password)


def create_auth_token(user_id: int) -> str:
    return _serializer.dumps({"user_id": user_id}, salt=TOKEN_SALT)


def decode_auth_token(token: str):
    try:
        data = _serializer.loads(token, salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)
        return data.get("user_id")
    except BadData:  # wrong signature, expired, or not a token at all (BadSignature / SignatureExpired / BadPayload)
        return None


# Merged schema (sql/schema.sql): app_users.role is admin | student | alumni and account_status active | inactive
# (lowercase); students has first/middle/last name. Person 1's code and frontend expect the old shape
# (role ADMIN | STUDENT, student_type CURRENT | ALUMNI, account_status ACTIVE | INACTIVE, one "name"),
# so the rows are translated here, in one place, instead of changing every check that uses them.
LEGACY_ROLE = {
    "admin": ("ADMIN", "CURRENT"),
    "student": ("STUDENT", "CURRENT"),
    "alumni": ("STUDENT", "ALUMNI"),
}

_USER_SELECT = """
    SELECT
        u.user_id,
        u.student_id,
        u.email,
        u.role,
        u.account_status,
        NULLIF(CONCAT_WS(' ', s.first_name, s.middle_name, s.last_name), '') AS name,
        s.branch,
        s.graduation_year,
        s.public_profile_url{extra}
    FROM app_users u
    LEFT JOIN students s ON u.student_id = s.student_id
    WHERE {where}
"""


def _legacy_shape(row):
    if not row:
        return row
    role, student_type = LEGACY_ROLE[row["role"]]
    return {
        **row,
        "app_role": row["role"],  # the merged role, for Person 2's pages (login = { role, userId })
        "role": role,
        "student_type": student_type,
        "account_status": row["account_status"].upper(),
    }


def _fetch_user(where: str, value, with_hash: bool = False):
    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        # where / extra are fixed strings from this file, never user input; the value is a parameter
        cur.execute(
            _USER_SELECT.format(extra=", u.password_hash" if with_hash else "", where=where),
            (value,),
        )
        return _legacy_shape(cur.fetchone())
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


def fetch_user_by_id(user_id: int):
    return _fetch_user("u.user_id = %s", user_id)


def fetch_user_by_email(email: str):
    """For the login only: includes password_hash. The column's collation ignores case, so no LOWER() needed."""
    return _fetch_user("u.email = %s", email, with_hash=True)


def format_user_payload(user: dict) -> dict:
    if not user:
        return {}
    role = user.get("role")
    student_type = user.get("student_type")
    account_status = user.get("account_status")
    is_admin = role == "ADMIN" and account_status == "ACTIVE"
    is_alumni = role == "STUDENT" and student_type == "ALUMNI"
    is_approved_alumni = is_alumni and account_status == "ACTIVE"
    display_name = user.get("name") or (
        "Placement Administrator" if role == "ADMIN" else user.get("email", "").split("@")[0]
    )
    return {
        "user_id": user["user_id"],
        "student_id": user.get("student_id"),
        "email": user["email"],
        "role": role,
        "student_type": student_type,
        "account_status": account_status,
        "name": display_name,
        "branch": user.get("branch"),
        "graduation_year": user.get("graduation_year"),
        "public_profile_url": user.get("public_profile_url"),
        "is_admin": is_admin,
        "is_alumni": is_alumni,
        "is_approved_alumni": is_approved_alumni,
        "app_role": user.get("app_role"),  # merged: admin | student | alumni
    }


def _extract_bearer_token():
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return None


def load_optional_user():
    token = _extract_bearer_token()
    if not token:
        g.current_user = None
        return None
    user_id = decode_auth_token(token)
    if not user_id:
        g.current_user = None
        return None
    user = fetch_user_by_id(user_id)
    g.current_user = user
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        token = _extract_bearer_token()
        if not token:
            return jsonify({"error": "Authentication required. Please log in."}), 401
        user_id = decode_auth_token(token)
        if not user_id:
            return jsonify({"error": "Session expired or invalid token. Please log in again."}), 401
        user = fetch_user_by_id(user_id)
        if not user:
            return jsonify({"error": "User account no longer exists."}), 401
        if user["account_status"] != "ACTIVE" and not (
            user["role"] == "STUDENT" and user["student_type"] == "ALUMNI"
        ):
            return jsonify({"error": "Your account is currently inactive."}), 403
        g.current_user = user
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        user = g.current_user
        if user["role"] != "ADMIN" or user["account_status"] != "ACTIVE":
            return jsonify({"error": "Administrator privileges required for this action."}), 403
        return fn(*args, **kwargs)

    return wrapper


def approved_alumni_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        user = g.current_user
        is_approved_alumni = (
            user["role"] == "STUDENT"
            and user["student_type"] == "ALUMNI"
            and user["account_status"] == "ACTIVE"
        )
        if not is_approved_alumni:
            if user["role"] == "STUDENT" and user["student_type"] == "ALUMNI":
                return (
                    jsonify(
                        {
                            "error": "Your alumni account is awaiting administrator approval before you can submit testimonies."
                        }
                    ),
                    403,
                )
            return jsonify({"error": "Only administrator-approved alumni can submit testimonies."}), 403
        return fn(*args, **kwargs)

    return wrapper
