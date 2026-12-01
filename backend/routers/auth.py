
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from auth import (
    create_auth_token,
    decode_auth_token,
    fetch_user_by_id,
    format_user_payload,
    hash_password,
    verify_password,
)
from database.connection import get_connection

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


# Request models
class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    branch: str = "Computer Science and Engineering"
    graduation_year: Optional[int] = None
    student_type: str = "ALUMNI"
    public_profile_url: Optional[str] = None


# LOGIN
@router.post("/login")
def login(data: LoginRequest):
    email = data.email.strip().lower()
    password = data.password

    if not email or not password:
        raise HTTPException(
            status_code=400,
            detail="Email and password are required."
        )

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            SELECT
                u.*,
                s.name,
                s.branch,
                s.graduation_year,
                s.public_profile_url
            FROM app_users u
            LEFT JOIN students s
                ON u.student_id = s.student_id
            WHERE LOWER(u.email) = %s
            LIMIT 1
        """, (email,))

        user = cur.fetchone()

        if not user or not verify_password(
            user["password_hash"], password
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password."
            )

        if user["account_status"] != "ACTIVE" and not (
            user["role"] == "STUDENT"
            and user["student_type"] == "ALUMNI"
        ):
            raise HTTPException(
                status_code=403,
                detail="This account is currently inactive."
            )

        token = create_auth_token(user["user_id"])

        return {
            "token": token,
            "user": format_user_payload(user)
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Login failed")
        raise HTTPException(
            status_code=500,
            detail="Login failed due to a server error."
        )
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


# REGISTER
@router.post("/register", status_code=201)
def register(data: RegisterRequest):
    name = data.name.strip()
    email = data.email.strip().lower()
    password = data.password
    branch = data.branch.strip()
    student_type = data.student_type.strip().upper()
    profile_url = (
        data.public_profile_url.strip()
        if data.public_profile_url else None
    )

    if not name or not email or len(password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Name, valid email, and password (min 6 chars) are required."
        )

    if student_type not in ("CURRENT", "ALUMNI"):
        raise HTTPException(
            status_code=400,
            detail="student_type must be CURRENT or ALUMNI."
        )

    grad_year = (
        data.graduation_year
        if data.graduation_year is not None
        else (2025 if student_type == "ALUMNI" else 2026)
    )

    account_status = (
        "INACTIVE" if student_type == "ALUMNI"
        else "ACTIVE"
    )

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            "SELECT user_id FROM app_users WHERE LOWER(email) = %s",
            (email,)
        )

        if cur.fetchone():
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists."
            )

        cur.execute("""
            INSERT INTO students
                (name, branch, graduation_year, public_profile_url)
            VALUES (%s, %s, %s, %s)
        """, (
            name[:150],
            branch[:100],
            grad_year,
            profile_url[:255] if profile_url else None
        ))

        student_id = cur.lastrowid

        cur.execute("""
            INSERT INTO app_users
                (student_id, email, password_hash,
                 role, student_type, account_status)
            VALUES (%s, %s, %s, 'STUDENT', %s, %s)
        """, (
            student_id,
            email[:255],
            hash_password(password),
            student_type,
            account_status
        ))

        user_id = cur.lastrowid
        conn.commit()

        user = fetch_user_by_id(user_id)
        token = create_auth_token(user_id)

        message = (
            "Alumni account registered! Testimony submission will unlock once an administrator approves your account."
            if student_type == "ALUMNI"
            else "Student account created successfully."
        )

        return {
            "message": message,
            "token": token,
            "user": format_user_payload(user)
        }

    except HTTPException:
        if conn is not None:
            conn.rollback()
        raise
    except Exception:
        if conn is not None:
            conn.rollback()
        logger.exception("Registration failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to register account."
        )
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


# CURRENT LOGGED-IN USER
@router.get("/me")
def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    )
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please log in."
        )

    user_id = decode_auth_token(credentials.credentials)

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Session expired or invalid token. Please log in again."
        )

    user = fetch_user_by_id(user_id)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User account no longer exists."
        )

    if user["account_status"] != "ACTIVE" and not (
        user["role"] == "STUDENT"
        and user["student_type"] == "ALUMNI"
    ):
        raise HTTPException(
            status_code=403,
            detail="Your account is currently inactive."
        )

    return {
        "user": format_user_payload(user)
    }
