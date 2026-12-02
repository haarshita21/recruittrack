
import logging
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query

from database.connection import get_connection

router = APIRouter(
    tags=["Assessments"]
)

logger = logging.getLogger(__name__)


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


@router.get("/api/assessments")
def get_assessments(
    company_id: str = Query(default=""),
    year: str = Query(default=""),
    industry: str = Query(default=""),
    status: str = Query(default=""),
    difficulty: str = Query(default=""),
    platform: str = Query(default="")
):
    clauses = []
    params = []

    # Company filter
    company_id = company_id.strip()

    if company_id.isdigit():
        clauses.append("pd.company_id = %s")
        params.append(int(company_id))

    # Placement year filter
    year = year.strip()

    if year.isdigit():
        clauses.append("pd.year = %s")
        params.append(int(year))

    # Industry filter
    industry = industry.strip()

    if industry and industry != "ALL":
        clauses.append("c.industry = %s")
        params.append(industry)

    # Drive status filter
    status = status.strip()

    if status and status != "ALL":
        clauses.append("pd.drive_status = %s")
        params.append(status.upper())

    # Assessment difficulty filter
    difficulty = difficulty.strip().upper()

    if difficulty and difficulty != "ALL":
        clauses.append("a.difficulty_level = %s")
        params.append(difficulty)

    # Assessment platform filter
    platform = platform.strip()

    if platform and platform != "ALL":
        clauses.append("a.platform = %s")
        params.append(platform)

    where_sql = (
        "WHERE " + " AND ".join(clauses)
        if clauses
        else ""
    )

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            f"""
            SELECT
                a.assessment_id,
                a.drive_id,
                a.assessment_type,
                a.duration_minutes,
                a.question_count,
                a.difficulty_level,
                a.platform,
                pd.company_id,
                pd.year,
                pd.role,
                c.name AS company_name,
                GROUP_CONCAT(
                    at.topic_name
                    ORDER BY at.topic_name
                    SEPARATOR ' • '
                ) AS topics
            FROM assessments a
            JOIN placement_drives pd
                ON a.drive_id = pd.drive_id
            JOIN companies c
                ON pd.company_id = c.company_id
            LEFT JOIN assessment_topics at
                ON a.assessment_id = at.assessment_id
            {where_sql}
            GROUP BY a.assessment_id
            ORDER BY pd.year DESC, c.name ASC
            """,
            params
        )

        rows = cur.fetchall()

        return [
            serialize_row(row)
            for row in rows
        ]

    except Exception:
        logger.exception("Failed to fetch assessments")

        raise HTTPException(
            status_code=500,
            detail="Unable to fetch assessments"
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()
