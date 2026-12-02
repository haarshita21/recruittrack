"""Person 1: FastAPI dashboard, MySQL-backed.
Keep existing authentication token format during migration.
"""
import logging
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request
from database.connection import get_connection
from auth import decode_auth_token, fetch_user_by_id
from routers.legacy_values import OUTCOME, drive_status_filter  # merged schema -> her old names/values

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Dashboard"])

def serialize_row(row):
    if not row:
        return row
    return {k: (float(v) if isinstance(v, Decimal) else v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in row.items()}

def _build_drive_filters(request: Request, alias="pd", company_alias="c"):
    clauses = []
    params = []

    company_id = request.query_params.get("company_id", "").strip()
    year = request.query_params.get("year", "").strip()
    industry = request.query_params.get("industry", "").strip()
    status = request.query_params.get("status", "").strip()

    if company_id and company_id.isdigit():
        clauses.append(f"{alias}.company_id = %s")
        params.append(int(company_id))
    if year and year.isdigit():
        clauses.append(f"{alias}.year = %s")
        params.append(int(year))
    if industry and industry != "ALL":
        clauses.append(f"{company_alias}.industry = %s")
        params.append(industry)
    if status and status != "ALL":
        clauses.append(f"{alias}.drive_status = %s")
        params.append(drive_status_filter(status))

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


@router.get("/api/dashboard")
def get_dashboard(request: Request):
    """Summary metrics, filter options, and interactive chart datasets."""
    user = None
    authorization = request.headers.get("Authorization", "")
    if authorization.lower().startswith("bearer "):
        user_id = decode_auth_token(authorization[7:].strip())
        if user_id:
            user = fetch_user_by_id(user_id)
    is_admin = bool(user and user["role"] == "ADMIN" and user["account_status"] == "ACTIVE")

    where_sql, params = _build_drive_filters(request, alias="pd", company_alias="c")
    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        # Filter options (always global so dropdowns stay populated)
        cur.execute("SELECT company_id, name FROM companies ORDER BY name ASC")
        filter_companies = cur.fetchall()
        cur.execute("SELECT DISTINCT year FROM placement_drives ORDER BY year DESC")
        filter_years = [int(r["year"]) for r in cur.fetchall() if r["year"] is not None]
        cur.execute(
            "SELECT DISTINCT industry FROM companies WHERE industry IS NOT NULL AND industry != '' ORDER BY industry ASC"
        )
        filter_industries = [r["industry"] for r in cur.fetchall()]

        # Filtered drive stats
        cur.execute(
            f"""
            SELECT
                COUNT(DISTINCT pd.company_id) AS filtered_companies,
                COUNT(pd.drive_id) AS total_drives,
                ROUND(AVG(pd.package_lpa), 2) AS avg_package,
                MAX(pd.package_lpa) AS highest_package,
                SUM(CASE WHEN pd.drive_status = 'ongoing' THEN 1 ELSE 0 END) AS ongoing_drives
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            """,
            params,
        )
        drive_stats = serialize_row(cur.fetchone() or {})

        # Total companies (respect industry/company filter if given, else total registered)
        comp_clauses = []
        comp_params = []
        cid_arg = request.query_params.get("company_id", "").strip()
        ind_arg = request.query_params.get("industry", "").strip()
        if cid_arg and cid_arg.isdigit():
            comp_clauses.append("company_id = %s")
            comp_params.append(int(cid_arg))
        if ind_arg and ind_arg != "ALL":
            comp_clauses.append("industry = %s")
            comp_params.append(ind_arg)
        comp_where = ("WHERE " + " AND ".join(comp_clauses)) if comp_clauses else ""
        cur.execute(f"SELECT COUNT(*) AS cnt FROM companies {comp_where}", comp_params)
        total_companies = cur.fetchone()["cnt"]

        # Filtered assessments count
        cur.execute(
            f"""
            SELECT COUNT(*) AS total_assessments
            FROM assessments a
            JOIN placement_drives pd ON a.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            """,
            params,
        )
        total_assessments = cur.fetchone()["total_assessments"]

        # Filtered experiences count (approved for public/students, total + pending for admin)
        exp_extra = "" if is_admin else "se.moderation_status = 'approved'"
        if where_sql and exp_extra:
            exp_where = f"{where_sql} AND {exp_extra}"
        elif exp_extra:
            exp_where = f"WHERE {exp_extra}"
        else:
            exp_where = where_sql

        cur.execute(
            f"""
            SELECT
                COUNT(*) AS total_experiences,
                SUM(CASE WHEN se.moderation_status = 'pending' THEN 1 ELSE 0 END) AS pending_experiences
            FROM student_experiences se
            JOIN placement_drives pd ON se.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {exp_where}
            """,
            params,
        )
        exp_counts = cur.fetchone() or {}

        # Filtered applications & placement outcomes
        cur.execute(
            f"""
            SELECT
                COUNT(*) AS total_applications,
                SUM(CASE WHEN ap.final_status = 'selected' THEN 1 ELSE 0 END) AS selected_count,
                SUM(CASE WHEN ap.final_status = 'not_selected' THEN 1 ELSE 0 END) AS rejected_count,
                SUM(CASE WHEN ap.final_status = 'in_progress' THEN 1 ELSE 0 END) AS in_progress_count,
                SUM(CASE WHEN ap.final_status = 'withdrawn' THEN 1 ELSE 0 END) AS withdrawn_count
            FROM applications ap
            JOIN placement_drives pd ON ap.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            """,
            params,
        )
        app_counts = cur.fetchone() or {}
        total_apps = int(app_counts.get("total_applications") or 0)
        selected_apps = int(app_counts.get("selected_count") or 0)

        stats = {
            "total_companies": int(total_companies or 0),
            "total_drives": int(drive_stats.get("total_drives") or 0),
            "total_assessments": int(total_assessments or 0),
            "total_experiences": int(exp_counts.get("total_experiences") or 0),
            "pending_experiences": int(exp_counts.get("pending_experiences") or 0),
            "total_applications": total_apps,
            "selected_count": selected_apps,
            "placement_rate": round((selected_apps / total_apps) * 100, 1) if total_apps > 0 else 0.0,
            "avg_package": drive_stats.get("avg_package") or 0,
            "highest_package": drive_stats.get("highest_package") or 0,
            "ongoing_drives": int(drive_stats.get("ongoing_drives") or 0),
        }

        # Drives & package trends by year (Bar + Line charts)
        cur.execute(
            f"""
            SELECT
                CAST(pd.year AS CHAR) AS year,
                COUNT(*) AS drive_count,
                ROUND(AVG(pd.package_lpa), 2) AS avg_package,
                MAX(pd.package_lpa) AS max_package
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY pd.year
            ORDER BY pd.year ASC
            """,
            params,
        )
        drives_by_year = [serialize_row(r) for r in cur.fetchall()]

        # Assessment Difficulty Distribution (Doughnut chart)
        cur.execute(
            f"""
            SELECT
                COALESCE(UPPER(a.difficulty_level), 'NOT SPECIFIED') AS difficulty,
                COUNT(*) AS count
            FROM assessments a
            JOIN placement_drives pd ON a.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY a.difficulty_level
            ORDER BY count DESC
            """,
            params,
        )
        difficulty_distribution = [serialize_row(r) for r in cur.fetchall()]

        # Application Outcomes Distribution (Pie chart)
        cur.execute(
            f"""
            SELECT {OUTCOME} AS outcome, COUNT(*) AS count
            FROM applications ap
            JOIN placement_drives pd ON ap.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY ap.final_status
            ORDER BY count DESC
            """,
            params,
        )
        outcome_distribution = [serialize_row(r) for r in cur.fetchall()]

        # Top packages offered
        pkg_where = f"{where_sql} AND pd.package_lpa IS NOT NULL" if where_sql else "WHERE pd.package_lpa IS NOT NULL"
        cur.execute(
            f"""
            SELECT
                c.name AS company_name,
                pd.role,
                pd.year,
                pd.package_lpa AS package
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {pkg_where}
            ORDER BY pd.package_lpa DESC
            LIMIT 6
            """,
            params,
        )
        top_packages = [serialize_row(r) for r in cur.fetchall()]

        # Recent drives
        cur.execute(
            f"""
            SELECT
                pd.drive_id,
                pd.company_id,
                pd.year,
                pd.role,
                pd.package_lpa AS package,
                UPPER(pd.drive_status) AS drive_status,
                c.name AS company_name,
                c.industry
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            ORDER BY pd.year DESC, pd.drive_id DESC
            LIMIT 6
            """,
            params,
        )
        recent_drives = [serialize_row(r) for r in cur.fetchall()]

        return {
                "stats": stats,
                "filter_options": {
                    "companies": filter_companies,
                    "years": filter_years,
                    "industries": filter_industries,
                },
                "drives_by_year": drives_by_year,
                "difficulty_distribution": difficulty_distribution,
                "outcome_distribution": outcome_distribution,
                "top_packages": top_packages,
                "recent_drives": recent_drives,
            }
    except Exception:
        logger.exception("Failed to fetch dashboard data")
        raise HTTPException(status_code=500, detail="Unable to fetch dashboard statistics")
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()
