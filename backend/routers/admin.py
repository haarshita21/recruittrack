
import logging
from datetime import date

import mysql.connector
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator

from database.connection import get_connection
from fastapi_auth import require_admin  # = require_role("admin") of backend/services/auth.py (step C)

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin Management"]
)

logger = logging.getLogger(__name__)


# Request models

def _blank_to_none(value):
    """Her forms send "" for an empty optional box (an empty number input too). "" is not a number, so Pydantic
    answered 422; an empty optional field means "not given", i.e. NULL."""
    if isinstance(value, str) and not value.strip():
        return None
    return value

class CompanyCreate(BaseModel):
    name: str
    industry: str | None = None
    company_website: str | None = None
    description: str | None = None

    _blank = field_validator("industry", "company_website", "description", mode="before")(_blank_to_none)


class DriveCreate(BaseModel):
    company_id: int
    role: str
    year: int
    package: float | None = None      # stored in placement_drives.package_lpa (lakh per annum)
    campus: str = "RVCE"              # her form sends RVCE; stored as one of CAMPUS_VALUES
    eligibility_criteria: str | None = None
    drive_status: str = "UPCOMING"
    drive_date: date | None = None    # merged schema (recruitment_month is computed from it); her form doesn't send it yet

    _blank = field_validator("package", "eligibility_criteria", "drive_date", mode="before")(_blank_to_none)


# Merged schema: campus is ENUM('on-campus','off-campus','virtual'). Her form's free text "RVCE" meant a drive held at
# RVCE, so it becomes on-campus; anything else must already be one of the three.
CAMPUS_VALUES = ("on-campus", "off-campus", "virtual")
CAMPUS_ALIASES = {"": "on-campus", "rvce": "on-campus", "on campus": "on-campus", "off campus": "off-campus"}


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

    # companies.name is VARCHAR(100), industry VARCHAR(100), company_website VARCHAR(255): refuse, don't cut off
    if len(name) > 100 or (industry and len(industry) > 100) or (website and len(website) > 255):
        raise HTTPException(
            status_code=400,
            detail="Name and industry can have at most 100 characters, the website 255."
        )

    if website and not website.lower().startswith(("http://", "https://")):
        raise HTTPException(
            status_code=400,
            detail="The website must start with http:// or https://."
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
            name,
            industry,
            website,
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
    campus_text = " ".join((data.campus or "").split()).lower()
    campus = CAMPUS_ALIASES.get(campus_text, campus_text)
    eligibility = (
        (data.eligibility_criteria or "").strip() or None
    )
    status = (data.drive_status or "UPCOMING").strip().upper()

    if data.company_id <= 0 or not role:
        raise HTTPException(
            status_code=400,
            detail="Valid company_id, role, and year are required."
        )

    # The table's CHECK (year BETWEEN 2000 AND 2100) would refuse it too, but as a server error; say it clearly
    if not 2000 <= data.year <= 2100:
        raise HTTPException(
            status_code=400,
            detail="Year must be between 2000 and 2100."
        )

    if len(role) > 100 or (eligibility and len(eligibility) > 255):
        raise HTTPException(
            status_code=400,
            detail="Role can have at most 100 characters, eligibility 255."
        )

    # CANCELLED existed in her old schema only; the merged schema has these three
    if status not in ("UPCOMING", "ONGOING", "COMPLETED"):
        raise HTTPException(
            status_code=400,
            detail="drive_status must be UPCOMING, ONGOING or COMPLETED."
        )

    if campus not in CAMPUS_VALUES:
        raise HTTPException(
            status_code=400,
            detail="campus must be on-campus, off-campus or virtual."
        )

    package_value = None

    if data.package is not None:
        # package_lpa is DECIMAL(5,2) with CHECK (package_lpa >= 0): 0 to 999.99 LPA
        if not 0 <= data.package < 1000:
            raise HTTPException(
                status_code=400,
                detail="Package must be between 0 and 999.99 LPA."
            )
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
                    drive_date,
                    role,
                    eligibility_criteria,
                    campus,
                    package_lpa,
                    drive_status
                )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            data.company_id,
            data.year,
            data.drive_date,
            role,
            eligibility,
            campus,
            package_value,
            status.lower()
        ))

        drive_id = cur.lastrowid
        conn.commit()

        return {
            "drive_id": drive_id
        }

    except HTTPException:
        raise

    except mysql.connector.IntegrityError as exc:
        if conn is not None:
            conn.rollback()
        # 1062: UNIQUE (company_id, year, role), the duplicate-drive rule of the schema; 1452: no such company
        if exc.errno == 1062:
            raise HTTPException(
                status_code=409,
                detail="This company already has a drive for this role in this year."
            )
        if exc.errno == 1452:
            raise HTTPException(
                status_code=404,
                detail="Company not found."
            )
        logger.exception("Failed to create placement drive")
        raise HTTPException(
            status_code=500,
            detail="Unable to create placement drive."
        )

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
