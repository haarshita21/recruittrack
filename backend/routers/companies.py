
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query, Request
from database.connection import get_connection

router = APIRouter(prefix="/api/companies", tags=["Companies"])


def serialize_row(row):
    result = {}
    for key, value in row.items():
        if isinstance(value, Decimal):
            result[key] = float(value)
        elif isinstance(value, (date, datetime)):
            result[key] = value.isoformat()
        else:
            result[key] = value
    return result


@router.get("")
def get_companies(
    search: str = Query(default=""),
    industry: str = Query(default="")
):
    clauses = []
    params = []

    if search.strip():
        clauses.append(
            "(c.name LIKE %s OR "
            "COALESCE(c.industry, '') LIKE %s OR "
            "COALESCE(c.description, '') LIKE %s)"
        )
        term = f"%{search.strip()}%"
        params.extend([term, term, term])

    if industry.strip() and industry != "ALL":
        clauses.append("c.industry = %s")
        params.append(industry.strip())

    where_sql = (
        "WHERE " + " AND ".join(clauses)
        if clauses else ""
    )

    conn = None
    cursor = None

    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            f"""
            SELECT
                c.company_id,
                c.name,
                c.industry,
                c.company_website,
                c.description,
                COUNT(DISTINCT pd.drive_id) AS total_drives,
                MAX(pd.package) AS highest_package,
                ROUND(AVG(pd.package), 2) AS avg_package,
                COUNT(DISTINCT a.assessment_id) AS total_assessments,
                COUNT(DISTINCT CASE
                    WHEN se.submission_status = 'APPROVED'
                    THEN se.experience_id
                END) AS total_experiences
            FROM companies c
            LEFT JOIN placement_drives pd
                ON c.company_id = pd.company_id
            LEFT JOIN assessments a
                ON pd.drive_id = a.drive_id
            LEFT JOIN student_experiences se
                ON pd.drive_id = se.drive_id
            {where_sql}
            GROUP BY c.company_id
            ORDER BY c.name ASC
            """,
            params
        )

        return [serialize_row(row) for row in cursor.fetchall()]

    except Exception as exc:
        print("Company query failed:", exc)
        raise HTTPException(
            status_code=500,
            detail="Unable to fetch companies"
        )

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@router.get("/{company_id}")
def get_company_detail(company_id: int, request: Request):
    """
    Company details, placement statistics and chart data.
    Keeps the existing React response format.
    """

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        # 1. Basic company details
        cur.execute(
            "SELECT * FROM companies WHERE company_id = %s",
            (company_id,)
        )
        company_row = cur.fetchone()

        if not company_row:
            raise HTTPException(
                status_code=404,
                detail="Company not found"
            )

        company = serialize_row(company_row)

        # 2. Placement drives and applications
        cur.execute(
            """
            SELECT
                pd.*,
                COUNT(DISTINCT ap.application_id) AS application_count,
                SUM(
                    CASE WHEN ap.outcome = 'SELECTED'
                    THEN 1 ELSE 0 END
                ) AS selected_count
            FROM placement_drives pd
            LEFT JOIN applications ap
                ON pd.drive_id = ap.drive_id
            WHERE pd.company_id = %s
            GROUP BY pd.drive_id
            ORDER BY pd.year DESC, pd.package DESC
            """,
            (company_id,)
        )
        drives = [serialize_row(r) for r in cur.fetchall()]

        # 3. Year-wise applicants and selected students
        cur.execute(
            """
            SELECT
                pd.year,
                COUNT(DISTINCT pd.drive_id) AS drive_count,
                COUNT(DISTINCT ap.student_id) AS applicants,
                COUNT(
                    DISTINCT CASE
                        WHEN ap.outcome = 'SELECTED'
                        THEN ap.student_id
                    END
                ) AS selected
            FROM placement_drives pd
            LEFT JOIN applications ap
                ON ap.drive_id = pd.drive_id
            WHERE pd.company_id = %s
            GROUP BY pd.year
            ORDER BY pd.year ASC
            """,
            (company_id,)
        )
        selection_by_year = [
            serialize_row(r) for r in cur.fetchall()
        ]

        # 4. Existing assessment data (read-only)
        cur.execute(
            """
            SELECT
                a.*,
                pd.year,
                pd.role,
                GROUP_CONCAT(
                    at.topic_name
                    ORDER BY at.topic_name
                    SEPARATOR ' • '
                ) AS topics
            FROM assessments a
            JOIN placement_drives pd
                ON a.drive_id = pd.drive_id
            LEFT JOIN assessment_topics at
                ON a.assessment_id = at.assessment_id
            WHERE pd.company_id = %s
            GROUP BY a.assessment_id
            ORDER BY pd.year DESC
            """,
            (company_id,)
        )
        assessments = [
            serialize_row(r) for r in cur.fetchall()
        ]

        # 5. Only approved experiences are public.
        # Admin/alumni access needs shared authentication
        # to be migrated before enabling extra visibility.
        cur.execute(
            """
            SELECT
                se.experience_id,
                se.round_name,
                se.experience_text,
                se.experience_date,
                se.submission_status,
                pd.year,
                pd.role,
                s.name AS student_name,
                s.branch AS student_branch,
                s.graduation_year,
                COALESCE(
                    src.verification_status,
                    'VERIFIED'
                ) AS verification_status
            FROM student_experiences se
            JOIN placement_drives pd
                ON se.drive_id = pd.drive_id
            LEFT JOIN students s
                ON se.student_id = s.student_id
            LEFT JOIN sources src
                ON se.source_id = src.source_id
            WHERE pd.company_id = %s
              AND se.submission_status = 'APPROVED'
            ORDER BY se.experience_id DESC
            """,
            (company_id,)
        )
        experiences = [
            serialize_row(r) for r in cur.fetchall()
        ]

        return {
            "company": company,
            "selection_by_year": selection_by_year,
            "drives": drives,
            "assessments": assessments,
            "experiences": experiences,
        }

    except HTTPException:
        raise

    except Exception as exc:
        print("Company detail query failed:", exc)
        raise HTTPException(
            status_code=500,
            detail="Unable to fetch company records"
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()

