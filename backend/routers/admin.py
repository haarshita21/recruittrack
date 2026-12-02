
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from database.connection import get_connection
from fastapi_auth import require_admin

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin Management"]
)

logger = logging.getLogger(__name__)


# Request models
class CompanyCreate(BaseModel):
    name: str
    industry: str | None = None
    company_website: str | None = None
    description: str | None = None


class DriveCreate(BaseModel):
    company_id: int
    role: str
    year: int
    package: float | None = None
    campus: str = "RVCE"
    eligibility_criteria: str | None = None
    drive_status: str = "UPCOMING"


# 1. CREATE COMPANY
@router.post("/companies", status_code=201)
def admin_create_company(
    data: CompanyCreate,
    admin: dict = Depends(require_admin)
):
    name = data.name.strip()
    industry = (data.industry or "").strip() or None
    website = (data.company_website or "").strip() or None
    description = (data.description or "").strip() or None

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Company name is required."
        )

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            "SELECT company_id FROM companies WHERE LOWER(name) = LOWER(%s)",
            (name,)
        )

        if cur.fetchone():
            raise HTTPException(
                status_code=409,
                detail="Company already exists."
            )

        cur.execute("""
            INSERT INTO companies
                (name, industry, company_website, description)
            VALUES (%s, %s, %s, %s)
        """, (
            name[:150],
            industry[:100] if industry else None,
            website[:255] if website else None,
            description
        ))

        company_id = cur.lastrowid
        conn.commit()

        return {
            "company_id": company_id,
            "name": name
        }

    except HTTPException:
        raise

    except Exception:
        if conn is not None:
            conn.rollback()

        logger.exception("Failed to create company")

        raise HTTPException(
            status_code=500,
            detail="Unable to create company."
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()


# 2. CREATE PLACEMENT DRIVE
@router.post("/drives", status_code=201)
def admin_create_drive(
    data: DriveCreate,
    admin: dict = Depends(require_admin)
):
    role = data.role.strip()
    campus = (data.campus or "RVCE").strip()
    eligibility = (
        (data.eligibility_criteria or "").strip() or None
    )
    status = (data.drive_status or "UPCOMING").strip().upper()

    if data.company_id <= 0 or not role or data.year <= 0:
        raise HTTPException(
            status_code=400,
            detail="Valid company_id, role, and year are required."
        )

    if status not in (
        "UPCOMING",
        "ONGOING",
        "COMPLETED",
        "CANCELLED"
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid drive_status."
        )

    package_value = None

    if data.package is not None:
        package_value = round(data.package, 2)

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            INSERT INTO placement_drives
                (
                    company_id,
                    year,
                    role,
                    eligibility_criteria,
                    campus,
                    package,
                    drive_status
                )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            data.company_id,
            data.year,
            role[:150],
            eligibility,
            campus[:150],
            package_value,
            status
        ))

        drive_id = cur.lastrowid
        conn.commit()

        return {
            "drive_id": drive_id
        }

    except HTTPException:
        raise

    except Exception:
        if conn is not None:
            conn.rollback()

        logger.exception("Failed to create placement drive")

        raise HTTPException(
            status_code=500,
            detail="Unable to create placement drive."
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()


# 3. ALUMNI APPROVAL (ported from the Flask app.py: GET /api/admin/alumni, PATCH /api/admin/alumni/<user_id>)
# Same response shape as before, so the Admin Panel works unchanged: account_status ACTIVE | INACTIVE (uppercase),
# student_type "ALUMNI", one "name". In the database they are lowercase (sql/schema.sql) and the name is split.
class AlumniStatusUpdate(BaseModel):
    account_status: str


@router.get("/alumni")
def admin_list_alumni(admin: dict = Depends(require_admin)):
    """Alumni accounts, the ones waiting for approval first. Admin only: shows names and emails."""
    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute("""
            SELECT
                u.user_id,
                u.email,
                UPPER(u.account_status) AS account_status,
                'ALUMNI' AS student_type,
                u.student_id,
                NULLIF(CONCAT_WS(' ', s.first_name, s.middle_name, s.last_name), '') AS name,
                s.branch,
                s.graduation_year,
                s.public_profile_url,
                COUNT(se.experience_id) AS testimony_count
            FROM app_users u
            LEFT JOIN students s ON u.student_id = s.student_id
            LEFT JOIN student_experiences se ON u.student_id = se.student_id
            WHERE u.role = 'alumni'
            GROUP BY u.user_id, u.email, u.account_status, u.student_id,
                     s.first_name, s.middle_name, s.last_name, s.branch, s.graduation_year, s.public_profile_url
            ORDER BY (u.account_status = 'inactive') DESC, u.user_id DESC
        """)

        return cur.fetchall()

    except Exception:
        logger.exception("Failed to list alumni accounts")

        raise HTTPException(
            status_code=500,
            detail="Unable to load alumni accounts."
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()


@router.patch("/alumni/{user_id}")
def admin_update_alumni_status(
    user_id: int,
    data: AlumniStatusUpdate,
    admin: dict = Depends(require_admin)
):
    """Approve (ACTIVE) or block (INACTIVE) an alumni account. Only alumni: an admin or student can't be changed here."""
    new_status = data.account_status.strip().upper()

    if new_status not in ("ACTIVE", "INACTIVE"):
        raise HTTPException(
            status_code=400,
            detail="account_status must be ACTIVE or INACTIVE."
        )

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            "SELECT user_id, role FROM app_users WHERE user_id = %s",
            (user_id,)
        )
        row = cur.fetchone()

        if not row:
            raise HTTPException(
                status_code=404,
                detail="Alumni account not found."
            )

        if row["role"] != "alumni":
            raise HTTPException(
                status_code=400,
                detail="Target account is not an alumni user."
            )

        cur.execute(
            "UPDATE app_users SET account_status = %s WHERE user_id = %s",
            (new_status.lower(), user_id)
        )
        conn.commit()

        return {
            "user_id": user_id,
            "account_status": new_status
        }

    except HTTPException:
        raise

    except Exception:
        if conn is not None:
            conn.rollback()

        logger.exception("Failed to update alumni status")

        raise HTTPException(
            status_code=500,
            detail="Unable to update alumni status."
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()
