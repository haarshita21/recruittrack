
import logging
from typing import Optional

import mysql.connector

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from auth import (
    create_auth_token,
    decode_auth_token,
    fetch_user_by_email,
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

    try:
        user = fetch_user_by_email(email)

        # Same message AND about the same time for "no such email" and "wrong password": the password is always
        # checked, against the dummy hash when there is no such user (auth.DUMMY_PASSWORD_HASH).
        password_ok = verify_password(user["password_hash"] if user else None, password)
        if not user or not password_ok:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password."
            )

        # Person 1's rule, unchanged: an alumnus waiting for approval may log in (and sees "awaiting approval");
        # any other inactive account may not. user is in her shape (auth.LEGACY_ROLE).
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


# REGISTER
# Long branch names her form may send -> the short codes of the report schema (students.branch is VARCHAR(10)).
BRANCH_CODES = {
    "computer science and engineering": "CSE",
    "information science and engineering": "ISE",
    "electronics and communication engineering": "ECE",
    "electrical and electronics engineering": "EEE",
}

# What a registration may become. There is deliberately no way to ask for "admin": the role comes only from
# student_type, and an unknown student_type is refused (extra fields such as "role" are ignored by Pydantic).
# An alumnus starts inactive until an admin approves (PATCH /api/admin/alumni/{user_id}).
REGISTER_AS = {
    "CURRENT": ("student", "active"),
    "ALUMNI": ("alumni", "inactive"),
}


def split_name(name: str):
    """First word = first name, last word = last name, the rest = middle name (merged schema)."""
    parts = name.split()
    first = parts[0]
    last = parts[-1] if len(parts) > 1 else None
    middle = " ".join(parts[1:-1]) or None
    if any(p is not None and len(p) > 50 for p in (first, middle, last)):
        raise HTTPException(status_code=400, detail="Each part of the name can have at most 50 characters.")
    return first, middle, last


def branch_code(branch: str) -> str:
    text = " ".join(branch.split())
    code = BRANCH_CODES.get(text.lower(), text.upper())
    if not code or len(code) > 10:
        raise HTTPException(status_code=400, detail="Branch: use the short code, for example ISE or CSE.")
    return code


@router.post("/register", status_code=201)
def register(data: RegisterRequest):
    name = data.name.strip()
    email = data.email.strip().lower()
    password = data.password
    student_type = data.student_type.strip().upper()
    profile_url = (
        data.public_profile_url.strip()
        if data.public_profile_url else None
    ) or None

    if not name or "@" not in email or len(password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Name, valid email, and password (min 6 chars) are required."
        )
    if len(email) > 120:  # app_users.email is VARCHAR(120): refuse instead of cutting it off
        raise HTTPException(status_code=400, detail="The email address is too long.")

    if student_type not in REGISTER_AS:
        raise HTTPException(
            status_code=400,
            detail="student_type must be CURRENT or ALUMNI."
        )
    role, account_status = REGISTER_AS[student_type]

    grad_year = (
        data.graduation_year
        if data.graduation_year is not None
        else (2025 if student_type == "ALUMNI" else 2026)
    )
    if not 2000 <= grad_year <= 2100:
        raise HTTPException(status_code=400, detail="Graduation year must be between 2000 and 2100.")

    # Admins see this link: only web addresses, never javascript: or similar
    if profile_url and (not profile_url.lower().startswith(("http://", "https://")) or len(profile_url) > 255):
        raise HTTPException(status_code=400, detail="Profile link must be a web address (http:// or https://).")

    first_name, middle_name, last_name = split_name(name)
    branch = branch_code(data.branch)

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            "SELECT user_id FROM app_users WHERE email = %s",
            (email,)
        )

        if cur.fetchone():
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists."
            )

        # One transaction: the student row and the login row are stored together or not at all
        cur.execute("""
            INSERT INTO students
                (first_name, middle_name, last_name, branch, graduation_year, public_profile_url)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            first_name,
            middle_name,
            last_name,
            branch,
            grad_year,
            profile_url
        ))

        student_id = cur.lastrowid

        cur.execute("""
            INSERT INTO app_users
                (student_id, email, password_hash, role, account_status)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            student_id,
            email,
            hash_password(password),
            role,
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
    except mysql.connector.IntegrityError as exc:
        # Two registrations with the same email at the same moment: the UNIQUE index catches the second one
        if conn is not None:
            conn.rollback()
        if exc.errno == 1062:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        logger.exception("Registration failed")
        raise HTTPException(status_code=500, detail="Unable to register account.")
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
