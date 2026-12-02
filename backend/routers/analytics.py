
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query
from database.connection import get_connection
from routers.legacy_values import OUTCOME, drive_status_filter  # merged schema -> her old names/values

router = APIRouter(tags=["Analytics"])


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


@router.get("/api/analytics")
def get_analytics(
    company_id: str = Query(default=""),
    year: str = Query(default=""),
    industry: str = Query(default=""),
    status: str = Query(default="")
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

    where_sql = (
        "WHERE " + " AND ".join(clauses)
        if clauses else ""
    )

    conn = None
    cur = None

    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        # 1. Industry distribution
        cur.execute(
            f"""
            SELECT
                COALESCE(c.industry, 'Unspecified') AS industry,
                COUNT(DISTINCT c.company_id) AS count
            FROM companies c
            LEFT JOIN placement_drives pd
                ON c.company_id = pd.company_id
            {where_sql}
            GROUP BY COALESCE(c.industry, 'Unspecified')
            ORDER BY count DESC
            """,
            params
        )
        industries = [serialize_row(r) for r in cur.fetchall()]

        # 2. Top tested topics
        cur.execute(
            f"""
            SELECT
                at.topic AS topic_name,
                COUNT(*) AS frequency
            FROM assessment_topics at
            JOIN assessments a
                ON at.assessment_id = a.assessment_id
            JOIN placement_drives pd
                ON a.drive_id = pd.drive_id
            JOIN companies c
                ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY at.topic
            ORDER BY frequency DESC
            LIMIT 10
            """,
            params
        )
        top_topics = [serialize_row(r) for r in cur.fetchall()]

        # 3. Assessment platforms
        cur.execute(
            f"""
            SELECT
                COALESCE(a.platform, 'Custom / Other') AS platform,
                COUNT(*) AS count
            FROM assessments a
            JOIN placement_drives pd
                ON a.drive_id = pd.drive_id
            JOIN companies c
                ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY COALESCE(a.platform, 'Custom / Other')
            ORDER BY count DESC
            """,
            params
        )
        platforms = [serialize_row(r) for r in cur.fetchall()]

        # 4. Drive status summary
        cur.execute(
            f"""
            SELECT
                UPPER(pd.drive_status) AS drive_status,
                COUNT(*) AS count
            FROM placement_drives pd
            JOIN companies c
                ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY pd.drive_status
            """,
            params
        )
        status_counts = [serialize_row(r) for r in cur.fetchall()]

        # 5. Application outcomes
        cur.execute(
            f"""
            SELECT
                {OUTCOME} AS outcome,
                COUNT(*) AS count
            FROM applications ap
            JOIN placement_drives pd
                ON ap.drive_id = pd.drive_id
            JOIN companies c
                ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY ap.final_status
            ORDER BY count DESC
            """,
            params
        )
        outcome_counts = [serialize_row(r) for r in cur.fetchall()]

        # 6. Package statistics by industry
        pkg_where = (
            f"{where_sql} AND pd.package_lpa IS NOT NULL"
            if where_sql
            else "WHERE pd.package_lpa IS NOT NULL"
        )

        cur.execute(
            f"""
            SELECT
                COALESCE(c.industry, 'General') AS industry,
                ROUND(AVG(pd.package_lpa), 2) AS avg_package,
                MAX(pd.package_lpa) AS max_package,
                COUNT(*) AS drive_count
            FROM placement_drives pd
            JOIN companies c
                ON pd.company_id = c.company_id
            {pkg_where}
            GROUP BY COALESCE(c.industry, 'General')
            ORDER BY avg_package DESC
            LIMIT 8
            """,
            params
        )
        package_by_industry = [
            serialize_row(r) for r in cur.fetchall()
        ]

        # 7. Branch-wise applications and selections
        cur.execute(
            f"""
            SELECT
                s.branch,
                COUNT(*) AS total_applications,
                SUM(
                    CASE WHEN ap.final_status = 'selected'
                    THEN 1 ELSE 0 END
                ) AS selected_count
            FROM applications ap
            JOIN students s
                ON ap.student_id = s.student_id
            JOIN placement_drives pd
                ON ap.drive_id = pd.drive_id
            JOIN companies c
                ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY s.branch
            ORDER BY total_applications DESC
            """,
            params
        )
        branch_stats = [
            serialize_row(r) for r in cur.fetchall()
        ]

        # 8. Year-wise placement trends
        cur.execute(
            f"""
            SELECT
                CAST(pd.year AS CHAR) AS year,
                COUNT(DISTINCT pd.drive_id) AS drives,
                ROUND(AVG(pd.package_lpa), 2) AS avg_package,
                MAX(pd.package_lpa) AS max_package
            FROM placement_drives pd
            JOIN companies c
                ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY pd.year
            ORDER BY pd.year ASC
            """,
            params
        )
        yearly_trends = [
            serialize_row(r) for r in cur.fetchall()
        ]

        return {
            "industries": industries,
            "top_topics": top_topics,
            "platforms": platforms,
            "status_counts": status_counts,
            "outcome_counts": outcome_counts,
            "package_by_industry": package_by_industry,
            "branch_stats": branch_stats,
            "yearly_trends": yearly_trends,
        }

    except HTTPException:
        raise

    except Exception as exc:
        print("Analytics query failed:", exc)
        raise HTTPException(
            status_code=500,
            detail="Unable to fetch analytics"
        )

    finally:
        if cur is not None:
            cur.close()

        if conn is not None and conn.is_connected():
            conn.close()
