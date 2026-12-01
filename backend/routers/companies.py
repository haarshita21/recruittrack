
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query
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
