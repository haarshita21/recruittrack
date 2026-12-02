
import logging
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query

from database.connection import get_connection
from web_intel import search_recent_company_intel

router = APIRouter(
    tags=["Company Intelligence"]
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


@router.get("/api/company-intel")
def get_company_online_intel(
    company: str = Query(default=""),
    days: str = Query(default="90")
):
    # Match the original Flask input handling.
    company_query = company.strip()

    days = days.strip()
    days_value = int(days) if days.isdigit() else 90
    days_value = max(7, min(days_value, 180))

    if not company_query:
        raise HTTPException(
            status_code=400,
            detail="Please enter a company name to search."
        )

    conn = None
    cur = None
    institutional_matches = []

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            """
            SELECT
                c.company_id,
                c.name,
                c.industry,
                c.company_website,
                c.description,
                COUNT(DISTINCT pd.drive_id) AS total_drives,
                MAX(pd.package_lpa) AS highest_package,
                COUNT(DISTINCT a.assessment_id) AS total_assessments,
                COUNT(
                    DISTINCT CASE
                        WHEN se.moderation_status = 'approved'
                        THEN se.experience_id
                    END
                ) AS total_experiences
            FROM companies c
            LEFT JOIN placement_drives pd
                ON c.company_id = pd.company_id
            LEFT JOIN assessments a
                ON pd.drive_id = a.drive_id
            LEFT JOIN student_experiences se
                ON pd.drive_id = se.drive_id
            WHERE LOWER(c.name) LIKE LOWER(%s)
            GROUP BY c.company_id
            ORDER BY c.name ASC
            """,
            (f"%{company_query}%",)
        )

        institutional_matches = [
            serialize_row(row)
            for row in cur.fetchall()
        ]

    except Exception:
        # Same behavior as the original Flask route:
        # online search can still work if MySQL lookup fails.
        logger.exception(
            "Institutional lookup failed during company-intel search"
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()

    try:
        online_data = search_recent_company_intel(
            company_query,
            days=days_value
        )

    except Exception:
        logger.exception("Online company intelligence search failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to search recent company intelligence."
        )

    return {
        "query": company_query,
        "institutional_verified": institutional_matches,
        "online_unverified": online_data
    }
