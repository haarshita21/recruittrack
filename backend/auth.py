import os
from functools import wraps
from flask import g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

from database.connection import get_connection

SECRET_KEY = os.getenv("SECRET_KEY", "recruittrack-rvce-dev-secret-2026")
TOKEN_SALT = "recruittrack-auth-token"
TOKEN_MAX_AGE = 60 * 60 * 24  # 24 hours

_serializer = URLSafeTimedSerializer(SECRET_KEY)


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="pbkdf2:sha256")


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash or "placeholder" in password_hash:
        return False
    return check_password_hash(password_hash, password)


def create_auth_token(user_id: int) -> str:
    return _serializer.dumps({"user_id": user_id}, salt=TOKEN_SALT)


def decode_auth_token(token: str):
    try:
        data = _serializer.loads(token, salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)
        return data.get("user_id")
    except (BadSignature, SignatureExpired):
        return None


def fetch_user_by_id(user_id: int):
    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT
                u.user_id,
                u.student_id,
                u.email,
                u.role,
                u.student_type,
                u.account_status,
                s.name,
                s.branch,
                s.graduation_year,
                s.public_profile_url
            FROM app_users u
            LEFT JOIN students s ON u.student_id = s.student_id
            WHERE u.user_id = %s
            """,
            (user_id,),
        )
        return cur.fetchone()
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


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
