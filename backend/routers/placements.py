
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query
from database.connection import get_connection
from routers.legacy_values import drive_status_filter  # merged schema -> her old names/values

router = APIRouter(tags=["Placement History"])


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


@router.get("/api/placement-drives")
def get_placement_drives(
    company_id: str = Query(default=""),
    year: str = Query(default=""),
    industry: str = Query(default=""),
    status: str = Query(default=""),
    search: str = Query(default="")
):
    clauses = []
    params = []

    # Company filter
    if company_id.strip() and company_id != "ALL":
        if not company_id.isdigit():
            raise HTTPException(
                status_code=400,
                detail="Invalid company ID"
            )
        clauses.append("pd.company_id = %s")
        params.append(int(company_id))

    # Year filter
    if year.strip() and year != "ALL":
        if not year.isdigit():
            raise HTTPException(
                status_code=400,
                detail="Invalid year"
            )
        clauses.append("pd.year = %s")
        params.append(int(year))

    # Industry filter
    if industry.strip() and industry != "ALL":
        clauses.append("c.industry = %s")
        params.append(industry.strip())

    # Drive status filter
    if status.strip() and status != "ALL":
        clauses.append("pd.drive_status = %s")
        params.append(drive_status_filter(status))

    # Search bar
    if search.strip():
        clauses.append(
            "("
            "c.name LIKE %s OR "
            "pd.role LIKE %s OR "
            "COALESCE(pd.campus, '') LIKE %s OR "
            "COALESCE(pd.eligibility_criteria, '') LIKE %s"
            ")"
        )
        like = f"%{search.strip()}%"
        params.extend([like, like, like, like])

    where_sql = (
        "WHERE " + " AND ".join(clauses)
        if clauses else ""
    )

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            f"""
            SELECT
                pd.drive_id,
                pd.company_id,
                pd.year,
                pd.role,
                pd.eligibility_criteria,
                pd.campus,
                pd.package_lpa AS package,
                UPPER(pd.drive_status) AS drive_status,
                c.name AS company_name,
                c.industry,
                COUNT(DISTINCT a.assessment_id)
                    AS assessment_count,
                COUNT(DISTINCT ap.application_id)
                    AS application_count,
                COUNT(DISTINCT CASE
                    WHEN ap.final_status = 'selected'
                    THEN ap.application_id
                END) AS selected_count
            FROM placement_drives pd
            JOIN companies c
                ON pd.company_id = c.company_id
            LEFT JOIN assessments a
                ON pd.drive_id = a.drive_id
            LEFT JOIN applications ap
                ON pd.drive_id = ap.drive_id
            {where_sql}
            GROUP BY pd.drive_id
            ORDER BY
                pd.year DESC,
                pd.package_lpa DESC,
                pd.drive_id DESC
            """,
            params
        )

        return [
            serialize_row(row)
            for row in cur.fetchall()
        ]

    except HTTPException:
        raise

    except Exception as exc:
        print("Placement drives query failed:", exc)
        raise HTTPException(
            status_code=500,
            detail="Unable to fetch placement drives"
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()


@router.get("/api/drives-options")
def get_drives_options():
    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute(
            """
            SELECT
                pd.drive_id,
                pd.company_id,
                c.name AS company_name,
                pd.role,
                pd.year,
                UPPER(pd.drive_status) AS drive_status
            FROM placement_drives pd
            JOIN companies c
                ON pd.company_id = c.company_id
            ORDER BY
                pd.year DESC,
                c.name ASC,
                pd.role ASC
            """
        )

        return [
            serialize_row(row)
            for row in cur.fetchall()
        ]

    except Exception as exc:
        print("Drive options query failed:", exc)

        raise HTTPException(
            status_code=500,
            detail="Unable to fetch placement drive options"
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()

