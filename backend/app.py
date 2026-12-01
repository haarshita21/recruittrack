import os
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, g, jsonify, request, send_from_directory
from flask_cors import CORS

# Add backend directory to sys.path so imports work regardless of launch directory
backend_dir = Path(__file__).resolve().parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

load_dotenv(dotenv_path=backend_dir / ".env")

from auth import (
    admin_required,
    approved_alumni_required,
    create_auth_token,
    format_user_payload,
    hash_password,
    load_optional_user,
    login_required,
    verify_password,
)
from database.connection import get_connection
from excel_importer import import_excel_file
from seed_users import ensure_demo_users
from web_intel import search_recent_company_intel

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB Excel upload cap
CORS(app, resources={r"/api/*": {"origins": "*"}, r"/": {"origins": "*"}})

SAMPLE_IMPORTS_DIR = backend_dir.parent / "sample_imports"

# Ensure demo accounts have real password hashes without overwriting user data
try:
    ensure_demo_users(force_reset_passwords=False)
except Exception:
    app.logger.warning("Could not verify demo user hashes at startup; check DB connection.")


def serialize_row(row):
    """Convert Decimals and dates to JSON-serializable types."""
    if not row:
        return row
    result = {}
    for key, val in row.items():
        if isinstance(val, Decimal):
            result[key] = float(val)
        elif isinstance(val, (datetime, date)):
            result[key] = val.isoformat()
        else:
            result[key] = val
    return result


def _build_drive_filters(alias="pd", company_alias="c"):
    clauses = []
    params = []

    company_id = request.args.get("company_id", "").strip()
    year = request.args.get("year", "").strip()
    industry = request.args.get("industry", "").strip()
    status = request.args.get("status", "").strip()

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
        params.append(status.upper())

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


@app.get("/")
def home():
    return jsonify(
        {
            "status": "online",
            "service": "RecruitTrack Institutional Intelligence API",
            "version": "2.0.0",
        }
    )


# =========================================================
# AUTHENTICATION & USER SESSION ROUTES
# =========================================================


@app.post("/api/auth/login")
def auth_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT
                u.*,
                s.name,
                s.branch,
                s.graduation_year,
                s.public_profile_url
            FROM app_users u
            LEFT JOIN students s ON u.student_id = s.student_id
            WHERE LOWER(u.email) = %s
            LIMIT 1
            """,
            (email,),
        )
        user = cur.fetchone()
        if not user or not verify_password(user["password_hash"], password):
            return jsonify({"error": "Invalid email or password."}), 401

        if user["account_status"] != "ACTIVE" and not (
            user["role"] == "STUDENT" and user["student_type"] == "ALUMNI"
        ):
            return jsonify({"error": "This account is currently inactive."}), 403

        token = create_auth_token(user["user_id"])
        return jsonify({"token": token, "user": format_user_payload(user)})
    except Exception:
        app.logger.exception("Login failed")
        return jsonify({"error": "Login failed due to a server error."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.post("/api/auth/register")
def auth_register():
    """Allow Alumni or Current Students to create an account (Alumni start INACTIVE pending Admin approval)."""
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    branch = (data.get("branch") or "Computer Science and Engineering").strip()
    grad_year_raw = data.get("graduation_year")
    student_type = (data.get("student_type") or "ALUMNI").strip().upper()
    profile_url = (data.get("public_profile_url") or "").strip() or None

    if not name or not email or len(password) < 6:
        return jsonify({"error": "Name, valid email, and password (min 6 chars) are required."}), 400
    if student_type not in ("CURRENT", "ALUMNI"):
        return jsonify({"error": "student_type must be CURRENT or ALUMNI."}), 400

    try:
        grad_year = int(grad_year_raw or (2025 if student_type == "ALUMNI" else 2026))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid graduation year."}), 400

    account_status = "INACTIVE" if student_type == "ALUMNI" else "ACTIVE"
    pw_hash = hash_password(password)

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT user_id FROM app_users WHERE LOWER(email) = %s", (email,))
        if cur.fetchone():
            return jsonify({"error": "An account with this email already exists."}), 409

        cur.execute(
            """
            INSERT INTO students (name, branch, graduation_year, public_profile_url)
            VALUES (%s, %s, %s, %s)
            """,
            (name[:150], branch[:100], grad_year, profile_url[:255] if profile_url else None),
        )
        student_id = cur.lastrowid

        cur.execute(
            """
            INSERT INTO app_users (student_id, email, password_hash, role, student_type, account_status)
            VALUES (%s, %s, %s, 'STUDENT', %s, %s)
            """,
            (student_id, email[:255], pw_hash, student_type, account_status),
        )
        user_id = cur.lastrowid
        conn.commit()

        cur.execute(
            """
            SELECT u.*, s.name, s.branch, s.graduation_year, s.public_profile_url
            FROM app_users u
            LEFT JOIN students s ON u.student_id = s.student_id
            WHERE u.user_id = %s
            """,
            (user_id,),
        )
        created_user = cur.fetchone()
        token = create_auth_token(user_id)
        message = (
            "Alumni account registered! Testimony submission will unlock once an administrator approves your account."
            if student_type == "ALUMNI"
            else "Student account created successfully."
        )
        return jsonify({"message": message, "token": token, "user": format_user_payload(created_user)}), 201
    except Exception:
        app.logger.exception("Registration failed")
        return jsonify({"error": "Unable to register account."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.get("/api/auth/me")
@login_required
def auth_me():
    return jsonify({"user": format_user_payload(g.current_user)})


# =========================================================
# DASHBOARD & ANALYTICS ROUTES
# =========================================================


@app.get("/api/dashboard")
def get_dashboard():
    """Summary metrics, filter options, and interactive chart datasets."""
    user = load_optional_user()
    is_admin = bool(user and user["role"] == "ADMIN" and user["account_status"] == "ACTIVE")

    where_sql, params = _build_drive_filters(alias="pd", company_alias="c")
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
                ROUND(AVG(pd.package), 2) AS avg_package,
                MAX(pd.package) AS highest_package,
                SUM(CASE WHEN pd.drive_status = 'ONGOING' THEN 1 ELSE 0 END) AS ongoing_drives
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            """,
            params,
        )
        drive_stats = serialize_row(cursor_row := (cur.fetchone() or {}))

        # Total companies (respect industry/company filter if given, else total registered)
        comp_clauses = []
        comp_params = []
        cid_arg = request.args.get("company_id", "").strip()
        ind_arg = request.args.get("industry", "").strip()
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
        exp_extra = "" if is_admin else "se.submission_status = 'APPROVED'"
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
                SUM(CASE WHEN se.submission_status = 'PENDING' THEN 1 ELSE 0 END) AS pending_experiences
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
                SUM(CASE WHEN ap.outcome = 'SELECTED' THEN 1 ELSE 0 END) AS selected_count,
                SUM(CASE WHEN ap.outcome = 'REJECTED' THEN 1 ELSE 0 END) AS rejected_count,
                SUM(CASE WHEN ap.outcome = 'IN_PROGRESS' THEN 1 ELSE 0 END) AS in_progress_count,
                SUM(CASE WHEN ap.outcome = 'WITHDRAWN' THEN 1 ELSE 0 END) AS withdrawn_count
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
                ROUND(AVG(pd.package), 2) AS avg_package,
                MAX(pd.package) AS max_package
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
                COALESCE(a.difficulty_level, 'MIXED') AS difficulty,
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
            SELECT ap.outcome, COUNT(*) AS count
            FROM applications ap
            JOIN placement_drives pd ON ap.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY ap.outcome
            ORDER BY count DESC
            """,
            params,
        )
        outcome_distribution = [serialize_row(r) for r in cur.fetchall()]

        # Top packages offered
        pkg_where = f"{where_sql} AND pd.package IS NOT NULL" if where_sql else "WHERE pd.package IS NOT NULL"
        cur.execute(
            f"""
            SELECT
                c.name AS company_name,
                pd.role,
                pd.year,
                pd.package
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {pkg_where}
            ORDER BY pd.package DESC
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
                pd.package,
                pd.drive_status,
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

        return jsonify(
            {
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
        )
    except Exception:
        app.logger.exception("Failed to fetch dashboard data")
        return jsonify({"error": "Unable to fetch dashboard statistics"}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


# =========================================================
# COMPANIES & LIVE ONLINE INTELLIGENCE ROUTES
# =========================================================


@app.get("/api/companies")
def get_companies():
    search = request.args.get("search", "").strip()
    industry = request.args.get("industry", "").strip()

    clauses = []
    params = []
    if search:
        clauses.append("(c.name LIKE %s OR COALESCE(c.industry, '') LIKE %s OR COALESCE(c.description, '') LIKE %s)")
        like = f"%{search}%"
        params.extend([like, like, like])
    if industry and industry != "ALL":
        clauses.append("c.industry = %s")
        params.append(industry)
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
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
                COUNT(DISTINCT CASE WHEN se.submission_status = 'APPROVED' THEN se.experience_id END) AS total_experiences
            FROM companies c
            LEFT JOIN placement_drives pd ON c.company_id = pd.company_id
            LEFT JOIN assessments a ON pd.drive_id = a.drive_id
            LEFT JOIN student_experiences se ON pd.drive_id = se.drive_id
            {where_sql}
            GROUP BY c.company_id
            ORDER BY c.name ASC
            """,
            params,
        )
        return jsonify([serialize_row(r) for r in cur.fetchall()])
    except Exception:
        app.logger.exception("Failed to fetch companies")
        return jsonify({"error": "Unable to fetch companies"}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.get("/api/companies/<int:company_id>")
def get_company_detail(company_id: int):
    user = load_optional_user()
    is_admin = bool(user and user["role"] == "ADMIN" and user["account_status"] == "ACTIVE")
    student_id = user.get("student_id") if user else None

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute("SELECT * FROM companies WHERE company_id = %s", (company_id,))
        company = serialize_row(cur.fetchone())
        if not company:
            return jsonify({"error": "Company not found"}), 404

        cur.execute(
            """
            SELECT
                pd.*,
                COUNT(DISTINCT ap.application_id) AS application_count,
                SUM(CASE WHEN ap.outcome = 'SELECTED' THEN 1 ELSE 0 END) AS selected_count
            FROM placement_drives pd
            LEFT JOIN applications ap ON pd.drive_id = ap.drive_id
            WHERE pd.company_id = %s
            GROUP BY pd.drive_id
            ORDER BY pd.year DESC, pd.package DESC
            """,
            (company_id,),
        )
        drives = [serialize_row(r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT
                pd.year,
                COUNT(DISTINCT pd.drive_id) AS drive_count,
                COUNT(DISTINCT ap.student_id) AS applicants,
                COUNT(DISTINCT CASE WHEN ap.outcome = 'SELECTED' THEN ap.student_id END) AS selected
            FROM placement_drives pd
            LEFT JOIN applications ap ON ap.drive_id = pd.drive_id
            WHERE pd.company_id = %s
            GROUP BY pd.year
            ORDER BY pd.year ASC
            """,
            (company_id,),
        )
        selection_by_year = [serialize_row(r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT
                a.*,
                pd.year,
                pd.role,
                GROUP_CONCAT(at.topic_name ORDER BY at.topic_name SEPARATOR ' • ') AS topics
            FROM assessments a
            JOIN placement_drives pd ON a.drive_id = pd.drive_id
            LEFT JOIN assessment_topics at ON a.assessment_id = at.assessment_id
            WHERE pd.company_id = %s
            GROUP BY a.assessment_id
            ORDER BY pd.year DESC
            """,
            (company_id,),
        )
        assessments = [serialize_row(r) for r in cur.fetchall()]

        if is_admin:
            exp_filter = ""
            exp_params = [company_id]
        elif student_id and user and user.get("student_type") == "ALUMNI":
            exp_filter = "AND (se.submission_status = 'APPROVED' OR se.student_id = %s)"
            exp_params = [company_id, student_id]
        else:
            exp_filter = "AND se.submission_status = 'APPROVED'"
            exp_params = [company_id]

        cur.execute(
            f"""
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
                COALESCE(src.verification_status, 'VERIFIED') AS verification_status
            FROM student_experiences se
            JOIN placement_drives pd ON se.drive_id = pd.drive_id
            LEFT JOIN students s ON se.student_id = s.student_id
            LEFT JOIN sources src ON se.source_id = src.source_id
            WHERE pd.company_id = %s {exp_filter}
            ORDER BY se.experience_id DESC
            """,
            exp_params,
        )
        experiences = [serialize_row(r) for r in cur.fetchall()]

        return jsonify(
            {
                "company": company,
                "selection_by_year": selection_by_year,
                "drives": drives,
                "assessments": assessments,
                "experiences": experiences,
            }
        )
    except Exception:
        app.logger.exception("Failed to fetch company detail")
        return jsonify({"error": "Unable to fetch company records"}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.get("/api/company-intel")
def get_company_online_intel():
    """Return both verified institutional matches and live recent online information."""
    company_query = request.args.get("company", "").strip()
    days_raw = request.args.get("days", "90").strip()
    days = int(days_raw) if days_raw.isdigit() else 90
    days = max(7, min(days, 180))

    if not company_query:
        return jsonify({"error": "Please enter a company name to search."}), 400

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
                MAX(pd.package) AS highest_package,
                COUNT(DISTINCT a.assessment_id) AS total_assessments,
                COUNT(DISTINCT CASE WHEN se.submission_status = 'APPROVED' THEN se.experience_id END) AS total_experiences
            FROM companies c
            LEFT JOIN placement_drives pd ON c.company_id = pd.company_id
            LEFT JOIN assessments a ON pd.drive_id = a.drive_id
            LEFT JOIN student_experiences se ON pd.drive_id = se.drive_id
            WHERE LOWER(c.name) LIKE LOWER(%s)
            GROUP BY c.company_id
            ORDER BY c.name ASC
            """,
            (f"%{company_query}%",),
        )
        institutional_matches = [serialize_row(r) for r in cur.fetchall()]
    except Exception:
        app.logger.exception("Institutional lookup failed during company-intel search")
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()

    online_data = search_recent_company_intel(company_query, days=days)
    return jsonify(
        {
            "query": company_query,
            "institutional_verified": institutional_matches,
            "online_unverified": online_data,
        }
    )


# =========================================================
# PLACEMENT DRIVES & ASSESSMENTS ROUTES
# =========================================================


@app.get("/api/placement-drives")
def get_placement_drives():
    where_sql, params = _build_drive_filters(alias="pd", company_alias="c")
    search = request.args.get("search", "").strip()
    if search:
        clause = "(c.name LIKE %s OR pd.role LIKE %s OR COALESCE(pd.campus, '') LIKE %s OR COALESCE(pd.eligibility_criteria, '') LIKE %s)"
        where_sql = f"{where_sql} AND {clause}" if where_sql else f"WHERE {clause}"
        like = f"%{search}%"
        params.extend([like, like, like, like])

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
                pd.package,
                pd.drive_status,
                c.name AS company_name,
                c.industry,
                COUNT(DISTINCT a.assessment_id) AS assessment_count,
                COUNT(DISTINCT ap.application_id) AS application_count,
                SUM(CASE WHEN ap.outcome = 'SELECTED' THEN 1 ELSE 0 END) AS selected_count
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            LEFT JOIN assessments a ON pd.drive_id = a.drive_id
            LEFT JOIN applications ap ON pd.drive_id = ap.drive_id
            {where_sql}
            GROUP BY pd.drive_id
            ORDER BY pd.year DESC, pd.package DESC, pd.drive_id DESC
            """,
            params,
        )
        return jsonify([serialize_row(r) for r in cur.fetchall()])
    except Exception:
        app.logger.exception("Failed to fetch placement drives")
        return jsonify({"error": "Unable to fetch placement drives"}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.get("/api/drives-options")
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
                pd.drive_status
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            ORDER BY pd.year DESC, c.name ASC, pd.role ASC
            """
        )
        return jsonify([serialize_row(r) for r in cur.fetchall()])
    except Exception:
        app.logger.exception("Failed to fetch drive options")
        return jsonify({"error": "Unable to fetch placement drive options"}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.get("/api/assessments")
def get_assessments():
    where_sql, params = _build_drive_filters(alias="pd", company_alias="c")
    difficulty = request.args.get("difficulty", "").strip().upper()
    platform = request.args.get("platform", "").strip()

    extra = []
    if difficulty and difficulty != "ALL":
        extra.append("a.difficulty_level = %s")
        params.append(difficulty)
    if platform and platform != "ALL":
        extra.append("a.platform = %s")
        params.append(platform)
    if extra:
        where_sql = f"{where_sql} AND {' AND '.join(extra)}" if where_sql else f"WHERE {' AND '.join(extra)}"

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
                GROUP_CONCAT(at.topic_name ORDER BY at.topic_name SEPARATOR ' • ') AS topics
            FROM assessments a
            JOIN placement_drives pd ON a.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            LEFT JOIN assessment_topics at ON a.assessment_id = at.assessment_id
            {where_sql}
            GROUP BY a.assessment_id
            ORDER BY pd.year DESC, c.name ASC
            """,
            params,
        )
        return jsonify([serialize_row(r) for r in cur.fetchall()])
    except Exception:
        app.logger.exception("Failed to fetch assessments")
        return jsonify({"error": "Unable to fetch assessments"}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


# =========================================================
# STUDENT EXPERIENCES & VOICE TESTIMONIES
# =========================================================


@app.get("/api/experiences")
def get_experiences():
    """Role-aware testimony feed: students see only APPROVED; alumni see APPROVED + own; admin sees all."""
    user = load_optional_user()
    is_admin = bool(user and user["role"] == "ADMIN" and user["account_status"] == "ACTIVE")
    student_id = user.get("student_id") if user else None
    is_alumni = bool(user and user["role"] == "STUDENT" and user["student_type"] == "ALUMNI")

    where_sql, params = _build_drive_filters(alias="pd", company_alias="c")
    extra_clauses = []

    if is_admin:
        status_filter = request.args.get("status", "").strip().upper()
        if status_filter in ("PENDING", "APPROVED", "REJECTED"):
            extra_clauses.append("se.submission_status = %s")
            params.append(status_filter)
    elif is_alumni and student_id:
        extra_clauses.append("(se.submission_status = 'APPROVED' OR se.student_id = %s)")
        params.append(student_id)
    else:
        extra_clauses.append("se.submission_status = 'APPROVED'")

    if extra_clauses:
        extra_sql = " AND ".join(extra_clauses)
        where_sql = f"{where_sql} AND {extra_sql}" if where_sql else f"WHERE {extra_sql}"

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            f"""
            SELECT
                se.experience_id,
                se.drive_id,
                se.student_id,
                se.round_name,
                se.experience_text,
                CAST(se.experience_date AS CHAR) AS experience_date,
                se.submission_status,
                pd.company_id,
                pd.role,
                pd.year,
                c.name AS company_name,
                s.name AS student_name,
                s.branch AS student_branch,
                s.graduation_year,
                COALESCE(src.verification_status, 'PENDING') AS verification_status,
                COALESCE(src.source_type, 'STUDENT') AS source_type
            FROM student_experiences se
            JOIN placement_drives pd ON se.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            LEFT JOIN students s ON se.student_id = s.student_id
            LEFT JOIN sources src ON se.source_id = src.source_id
            {where_sql}
            ORDER BY se.experience_id DESC
            """,
            params,
        )
        rows = [serialize_row(r) for r in cur.fetchall()]
        for r in rows:
            r["is_mine"] = bool(student_id and r.get("student_id") == student_id)
        return jsonify(rows)
    except Exception:
        app.logger.exception("Failed to fetch experiences")
        return jsonify({"error": "Unable to fetch experiences"}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.post("/api/experiences")
@approved_alumni_required
def submit_experience():
    """Submit a voice-transcribed or typed testimony (only administrator-approved alumni)."""
    user = g.current_user
    data = request.get_json(silent=True) or {}

    drive_id_raw = data.get("drive_id")
    round_name = (data.get("round_name") or "").strip() or "Overall Recruitment Experience"
    experience_text = (data.get("experience_text") or "").strip()
    exp_date_raw = (data.get("experience_date") or "").strip()

    if not drive_id_raw or not str(drive_id_raw).isdigit():
        return jsonify({"error": "Please select a valid company placement drive."}), 400
    if len(experience_text) < 15:
        return jsonify({"error": "Testimony text must be at least 15 characters long."}), 400

    drive_id = int(drive_id_raw)
    exp_date = date.today()
    if exp_date_raw:
        try:
            exp_date = date.fromisoformat(exp_date_raw)
        except ValueError:
            return jsonify({"error": "Invalid experience_date format (expected YYYY-MM-DD)."}), 400

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        cur.execute("SELECT drive_id FROM placement_drives WHERE drive_id = %s", (drive_id,))
        if not cur.fetchone():
            return jsonify({"error": "Selected placement drive was not found."}), 404

        cur.execute(
            """
            INSERT INTO sources (source_url, source_type, collection_date, verification_status)
            VALUES (%s, 'STUDENT', %s, 'PENDING')
            """,
            (user.get("public_profile_url"), date.today()),
        )
        source_id = cur.lastrowid

        cur.execute(
            """
            INSERT INTO student_experiences
                (drive_id, student_id, source_id, round_name, experience_text, experience_date, submission_status)
            VALUES (%s, %s, %s, %s, %s, %s, 'PENDING')
            """,
            (
                drive_id,
                user.get("student_id"),
                source_id,
                round_name[:150],
                experience_text,
                exp_date,
            ),
        )
        experience_id = cur.lastrowid
        conn.commit()

        return (
            jsonify(
                {
                    "message": "Testimony submitted and queued for administrator approval.",
                    "experience_id": experience_id,
                    "submission_status": "PENDING",
                }
            ),
            201,
        )
    except Exception:
        app.logger.exception("Failed to submit testimony")
        return jsonify({"error": "Unable to save testimony."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


# =========================================================
# ANALYTICS ROUTE
# =========================================================


@app.get("/api/analytics")
def get_analytics():
    where_sql, params = _build_drive_filters(alias="pd", company_alias="c")
    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        # 1. Industry distribution
        cur.execute(
            f"""
            SELECT COALESCE(c.industry, 'Unspecified') AS industry, COUNT(DISTINCT c.company_id) AS count
            FROM companies c
            LEFT JOIN placement_drives pd ON c.company_id = pd.company_id
            {where_sql}
            GROUP BY COALESCE(c.industry, 'Unspecified')
            ORDER BY count DESC
            """,
            params,
        )
        industries = [serialize_row(r) for r in cur.fetchall()]

        # 2. Top tested topics
        cur.execute(
            f"""
            SELECT at.topic_name, COUNT(*) AS frequency
            FROM assessment_topics at
            JOIN assessments a ON at.assessment_id = a.assessment_id
            JOIN placement_drives pd ON a.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY at.topic_name
            ORDER BY frequency DESC
            LIMIT 10
            """,
            params,
        )
        top_topics = [serialize_row(r) for r in cur.fetchall()]

        # 3. Assessment platforms
        cur.execute(
            f"""
            SELECT COALESCE(a.platform, 'Custom / Other') AS platform, COUNT(*) AS count
            FROM assessments a
            JOIN placement_drives pd ON a.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY COALESCE(a.platform, 'Custom / Other')
            ORDER BY count DESC
            """,
            params,
        )
        platforms = [serialize_row(r) for r in cur.fetchall()]

        # 4. Drive status summary
        cur.execute(
            f"""
            SELECT pd.drive_status, COUNT(*) AS count
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY pd.drive_status
            """,
            params,
        )
        status_counts = [serialize_row(r) for r in cur.fetchall()]

        # 5. Application outcomes
        cur.execute(
            f"""
            SELECT ap.outcome, COUNT(*) AS count
            FROM applications ap
            JOIN placement_drives pd ON ap.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY ap.outcome
            ORDER BY count DESC
            """,
            params,
        )
        outcome_counts = [serialize_row(r) for r in cur.fetchall()]

        # 6. Average & highest package by industry
        pkg_where = f"{where_sql} AND pd.package IS NOT NULL" if where_sql else "WHERE pd.package IS NOT NULL"
        cur.execute(
            f"""
            SELECT
                COALESCE(c.industry, 'General') AS industry,
                ROUND(AVG(pd.package), 2) AS avg_package,
                MAX(pd.package) AS max_package,
                COUNT(*) AS drive_count
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {pkg_where}
            GROUP BY COALESCE(c.industry, 'General')
            ORDER BY avg_package DESC
            LIMIT 8
            """,
            params,
        )
        package_by_industry = [serialize_row(r) for r in cur.fetchall()]

        # 7. Branch-wise applications & selections
        cur.execute(
            f"""
            SELECT
                s.branch,
                COUNT(*) AS total_applications,
                SUM(CASE WHEN ap.outcome = 'SELECTED' THEN 1 ELSE 0 END) AS selected_count
            FROM applications ap
            JOIN students s ON ap.student_id = s.student_id
            JOIN placement_drives pd ON ap.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY s.branch
            ORDER BY total_applications DESC
            """,
            params,
        )
        branch_stats = [serialize_row(r) for r in cur.fetchall()]

        # 8. Yearly trend (line chart)
        cur.execute(
            f"""
            SELECT
                CAST(pd.year AS CHAR) AS year,
                COUNT(DISTINCT pd.drive_id) AS drives,
                ROUND(AVG(pd.package), 2) AS avg_package,
                MAX(pd.package) AS max_package
            FROM placement_drives pd
            JOIN companies c ON pd.company_id = c.company_id
            {where_sql}
            GROUP BY pd.year
            ORDER BY pd.year ASC
            """,
            params,
        )
        yearly_trends = [serialize_row(r) for r in cur.fetchall()]

        return jsonify(
            {
                "industries": industries,
                "top_topics": top_topics,
                "platforms": platforms,
                "status_counts": status_counts,
                "outcome_counts": outcome_counts,
                "package_by_industry": package_by_industry,
                "branch_stats": branch_stats,
                "yearly_trends": yearly_trends,
            }
        )
    except Exception:
        app.logger.exception("Failed to fetch analytics")
        return jsonify({"error": "Unable to fetch analytics"}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


# =========================================================
# ADMIN ROUTES (EXCEL UPLOAD, ALUMNI & TESTIMONY APPROVALS)
# =========================================================


@app.post("/api/admin/upload-excel")
@admin_required
def admin_upload_excel():
    if "file" not in request.files:
        return jsonify({"error": "No file part in upload request."}), 400

    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"error": "Please select an Excel (.xlsx) file."}), 400

    filename = file.filename
    if not filename.lower().endswith((".xlsx", ".xlsm")):
        return jsonify({"error": "Unsupported file format. Please upload an .xlsx or .xlsm Excel workbook."}), 400

    try:
        summary = import_excel_file(file.stream, filename, g.current_user["user_id"])
        return jsonify(summary), 200
    except Exception as exc:
        app.logger.exception("Excel import failed")
        return jsonify({"error": f"Excel import failed: {exc}"}), 400


@app.get("/api/admin/import-batches")
@admin_required
def admin_import_batches():
    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT
                ib.batch_id,
                ib.file_name,
                ib.uploaded_by,
                ib.upload_time,
                ib.rows_processed,
                ib.rows_inserted,
                ib.rows_skipped,
                ib.rows_rejected,
                u.email AS uploaded_by_email
            FROM import_batches ib
            JOIN app_users u ON ib.uploaded_by = u.user_id
            ORDER BY ib.batch_id DESC
            """
        )
        return jsonify([serialize_row(r) for r in cur.fetchall()])
    except Exception:
        app.logger.exception("Failed to fetch import batches")
        return jsonify({"error": "Unable to fetch import batch history."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.get("/api/admin/sample-files")
@admin_required
def list_sample_files():
    if not SAMPLE_IMPORTS_DIR.exists():
        return jsonify([])
    files = [f.name for f in sorted(SAMPLE_IMPORTS_DIR.glob("*.xlsx"))]
    return jsonify(files)


@app.get("/api/admin/sample-files/<path:filename>")
@admin_required
def download_sample_file(filename: str):
    safe_name = Path(filename).name
    target = SAMPLE_IMPORTS_DIR / safe_name
    if not target.exists() or target.suffix.lower() != ".xlsx":
        return jsonify({"error": "Sample Excel file not found."}), 404
    return send_from_directory(SAMPLE_IMPORTS_DIR, safe_name, as_attachment=True)


@app.get("/api/admin/alumni")
@admin_required
def admin_list_alumni():
    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            SELECT
                u.user_id,
                u.email,
                u.account_status,
                u.student_type,
                u.student_id,
                s.name,
                s.branch,
                s.graduation_year,
                s.public_profile_url,
                COUNT(se.experience_id) AS testimony_count
            FROM app_users u
            LEFT JOIN students s ON u.student_id = s.student_id
            LEFT JOIN student_experiences se ON u.student_id = se.student_id
            WHERE u.role = 'STUDENT' AND u.student_type = 'ALUMNI'
            GROUP BY u.user_id
            ORDER BY (u.account_status = 'INACTIVE') DESC, u.user_id DESC
            """
        )
        return jsonify([serialize_row(r) for r in cur.fetchall()])
    except Exception:
        app.logger.exception("Failed to list alumni accounts")
        return jsonify({"error": "Unable to load alumni accounts."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.patch("/api/admin/alumni/<int:user_id>")
@admin_required
def admin_update_alumni_status(user_id: int):
    data = request.get_json(silent=True) or {}
    new_status = (data.get("account_status") or "").strip().upper()
    if new_status not in ("ACTIVE", "INACTIVE"):
        return jsonify({"error": "account_status must be ACTIVE or INACTIVE."}), 400

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT user_id, student_type FROM app_users WHERE user_id = %s",
            (user_id,),
        )
        row = cur.fetchone()
        if not row:
            return jsonify({"error": "Alumni account not found."}), 404
        if row["student_type"] != "ALUMNI":
            return jsonify({"error": "Target account is not an alumni user."}), 400

        cur.execute(
            "UPDATE app_users SET account_status = %s WHERE user_id = %s",
            (new_status, user_id),
        )
        conn.commit()
        return jsonify({"user_id": user_id, "account_status": new_status})
    except Exception:
        app.logger.exception("Failed to update alumni status")
        return jsonify({"error": "Unable to update alumni status."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.get("/api/admin/experiences")
@admin_required
def admin_list_experiences():
    status = request.args.get("status", "").strip().upper()
    where_sql = "WHERE se.submission_status = %s" if status in ("PENDING", "APPROVED", "REJECTED") else ""
    params = [status] if where_sql else []

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            f"""
            SELECT
                se.experience_id,
                se.drive_id,
                se.student_id,
                se.source_id,
                se.round_name,
                se.experience_text,
                CAST(se.experience_date AS CHAR) AS experience_date,
                se.submission_status,
                pd.role,
                pd.year,
                c.name AS company_name,
                s.name AS student_name,
                s.branch AS student_branch,
                s.graduation_year,
                u.email AS student_email,
                COALESCE(src.verification_status, 'PENDING') AS verification_status
            FROM student_experiences se
            JOIN placement_drives pd ON se.drive_id = pd.drive_id
            JOIN companies c ON pd.company_id = c.company_id
            LEFT JOIN students s ON se.student_id = s.student_id
            LEFT JOIN app_users u ON s.student_id = u.student_id
            LEFT JOIN sources src ON se.source_id = src.source_id
            {where_sql}
            ORDER BY (se.submission_status = 'PENDING') DESC, se.experience_id DESC
            """,
            params,
        )
        return jsonify([serialize_row(r) for r in cur.fetchall()])
    except Exception:
        app.logger.exception("Failed to list experiences for admin")
        return jsonify({"error": "Unable to load testimonies."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.patch("/api/admin/experiences/<int:experience_id>")
@admin_required
def admin_moderate_experience(experience_id: int):
    data = request.get_json(silent=True) or {}
    new_status = (data.get("submission_status") or "").strip().upper()
    if new_status not in ("APPROVED", "REJECTED", "PENDING"):
        return jsonify({"error": "submission_status must be APPROVED, REJECTED, or PENDING."}), 400

    ver_status = "VERIFIED" if new_status == "APPROVED" else ("REJECTED" if new_status == "REJECTED" else "PENDING")

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT experience_id, source_id FROM student_experiences WHERE experience_id = %s",
            (experience_id,),
        )
        row = cur.fetchone()
        if not row:
            return jsonify({"error": "Testimony not found."}), 404

        cur.execute(
            "UPDATE student_experiences SET submission_status = %s WHERE experience_id = %s",
            (new_status, experience_id),
        )
        if row.get("source_id"):
            cur.execute(
                "UPDATE sources SET verification_status = %s WHERE source_id = %s",
                (ver_status, row["source_id"]),
            )
        conn.commit()
        return jsonify({"experience_id": experience_id, "submission_status": new_status})
    except Exception:
        app.logger.exception("Failed to moderate experience")
        return jsonify({"error": "Unable to update testimony status."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.post("/api/admin/companies")
@admin_required
def admin_create_company():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    industry = (data.get("industry") or "").strip() or None
    website = (data.get("company_website") or "").strip() or None
    desc = (data.get("description") or "").strip() or None
    if not name:
        return jsonify({"error": "Company name is required."}), 400

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT company_id FROM companies WHERE LOWER(name) = LOWER(%s)", (name,))
        if cur.fetchone():
            return jsonify({"error": "Company already exists."}), 409
        cur.execute(
            "INSERT INTO companies (name, industry, company_website, description) VALUES (%s, %s, %s, %s)",
            (name[:150], industry[:100] if industry else None, website[:255] if website else None, desc),
        )
        conn.commit()
        return jsonify({"company_id": cur.lastrowid, "name": name}), 201
    except Exception:
        app.logger.exception("Failed to create company")
        return jsonify({"error": "Unable to create company."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.post("/api/admin/drives")
@admin_required
def admin_create_drive():
    data = request.get_json(silent=True) or {}
    company_id = data.get("company_id")
    role = (data.get("role") or "").strip()
    year = data.get("year")
    package = data.get("package")
    campus = (data.get("campus") or "RVCE").strip()
    eligibility = (data.get("eligibility_criteria") or "").strip() or None
    status = (data.get("drive_status") or "UPCOMING").strip().upper()

    if not company_id or not str(company_id).isdigit() or not role or not str(year).isdigit():
        return jsonify({"error": "Valid company_id, role, and year are required."}), 400
    if status not in ("UPCOMING", "ONGOING", "COMPLETED", "CANCELLED"):
        return jsonify({"error": "Invalid drive_status."}), 400

    pkg_val = None
    if package is not None and str(package).strip() != "":
        try:
            pkg_val = round(float(package), 2)
        except ValueError:
            return jsonify({"error": "Invalid package value."}), 400

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            """
            INSERT INTO placement_drives (company_id, year, role, eligibility_criteria, campus, package, drive_status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (int(company_id), int(year), role[:150], eligibility, campus[:150], pkg_val, status),
        )
        conn.commit()
        return jsonify({"drive_id": cur.lastrowid}), 201
    except Exception:
        app.logger.exception("Failed to create placement drive")
        return jsonify({"error": "Unable to create placement drive."}), 500
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


if __name__ == "__main__":
    app.run(debug=True, port=5000)
