
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query, Request
from database.connection import get_connection
from backend.routes.experiences import list_experiences  # Person 2's public list: approved only, text from MongoDB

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
                MAX(pd.package_lpa) AS highest_package,
                -- Not AVG(pd.package_lpa) here: the joins below repeat each drive once per assessment x experience,
                -- so a drive with more rounds would count more. Average over the company's drives themselves.
                (SELECT ROUND(AVG(d2.package_lpa), 2)
                 FROM placement_drives d2
                 WHERE d2.company_id = c.company_id) AS avg_package,
                COUNT(DISTINCT a.assessment_id) AS total_assessments,
                COUNT(DISTINCT CASE
                    WHEN se.moderation_status = 'approved'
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
                pd.drive_id,
                pd.company_id,
                pd.year,
                pd.role,
                pd.drive_date,
                pd.recruitment_month,
                pd.package_lpa AS package,
                pd.eligibility_criteria,
                pd.campus,
                UPPER(pd.drive_status) AS drive_status,
                COUNT(DISTINCT ap.application_id) AS application_count,
                SUM(
                    CASE WHEN ap.final_status = 'selected'
                    THEN 1 ELSE 0 END
                ) AS selected_count
            FROM placement_drives pd
            LEFT JOIN applications ap
                ON pd.drive_id = ap.drive_id
            WHERE pd.company_id = %s
            GROUP BY pd.drive_id
            ORDER BY pd.year DESC, pd.package_lpa DESC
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
                        WHEN ap.final_status = 'selected'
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

        # 4. Assessments, from the view v_assessment_details (sql/person2_programs.sql),
        # renamed to the names her page reads. Rounds in order.
        cur.execute(
            """
            SELECT
                assessment_id,
                drive_id,
                round_no,
                type AS assessment_type,
                duration AS duration_minutes,
                question_count,
                UPPER(difficulty_level) AS difficulty_level,
                platform,
                year,
                role,
                REPLACE(topics, ',', ' • ') AS topics
            FROM v_assessment_details
            WHERE company_id = %s
            ORDER BY year DESC, drive_id DESC, round_no ASC
            """,
            (company_id,)
        )
        assessments = [
            serialize_row(r) for r in cur.fetchall()
        ]

        # 5. Experiences: Person 2's public list (INTEGRATION_PLAN.md D.2). Only APPROVED ones, the text from MongoDB
        # (stored only after redaction), and never a name or student_id: "student_name" carries the same anonymous
        # label as the Student Experiences page ("ISE student, 2026 batch", "External source", ...).
        # Newest 100, like that page.
        experiences = [
            {
                "experience_id": item["experience_id"],
                "round_name": item["round_name"],
                "experience_text": item["text"],
                "experience_date": item["experience_date"].isoformat(),
                "submission_status": "APPROVED",
                "year": item["year"],
                "role": item["role"],
                "student_name": item["contributor"],
                "verification_status": item["source_verification"].upper(),
                "topics": item["topics"],
            }
            for item in list_experiences(company_id=company_id, drive_id=None, topic=None, limit=100)["items"]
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

