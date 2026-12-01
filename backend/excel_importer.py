"""Flexible, relational Excel (.xlsx) importer for RecruitTrack."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

import openpyxl
from database.connection import get_connection

VALID_DIFFICULTIES = {"EASY", "MEDIUM", "HARD", "MIXED"}
VALID_DRIVE_STATUSES = {"UPCOMING", "ONGOING", "COMPLETED", "CANCELLED"}
VALID_OUTCOMES = {"SELECTED", "REJECTED", "IN_PROGRESS", "WITHDRAWN"}
VALID_SUBMISSION_STATUSES = {"PENDING", "APPROVED", "REJECTED"}
VALID_SOURCE_TYPES = {"OFFICIAL", "STUDENT", "INSTITUTIONAL", "OTHER"}
VALID_VERIFICATION_STATUSES = {"PENDING", "VERIFIED", "REJECTED"}

SHEET_CANONICAL_MAP = {
    "company": "companies",
    "companies": "companies",
    "recruiter": "companies",
    "recruiters": "companies",
    "student": "students",
    "students": "students",
    "placement_drive": "placement_drives",
    "placement_drives": "placement_drives",
    "drive": "placement_drives",
    "drives": "placement_drives",
    "assessment": "assessments",
    "assessments": "assessments",
    "oa": "assessments",
    "online_assessments": "assessments",
    "assessment_topic": "assessment_topics",
    "assessment_topics": "assessment_topics",
    "topic": "assessment_topics",
    "topics": "assessment_topics",
    "application": "applications",
    "applications": "applications",
    "source": "sources",
    "sources": "sources",
    "student_experience": "student_experiences",
    "student_experiences": "student_experiences",
    "experience": "student_experiences",
    "experiences": "student_experiences",
    "testimony": "student_experiences",
    "testimonies": "student_experiences",
}

COLUMN_ALIASES = {
    "company_id": "company_id",
    "company": "company_name",
    "company_name": "company_name",
    "recruiter": "company_name",
    "organization": "company_name",
    "industry": "industry",
    "sector": "industry",
    "domain": "industry",
    "company_website": "company_website",
    "website": "company_website",
    "company_url": "company_website",
    "description": "description",
    "company_description": "description",
    "about": "description",
    "drive_id": "drive_id",
    "year": "year",
    "drive_year": "year",
    "placement_year": "year",
    "role": "role",
    "job_role": "role",
    "position": "role",
    "designation": "role",
    "profile": "role",
    "eligibility": "eligibility_criteria",
    "eligibility_criteria": "eligibility_criteria",
    "criteria": "eligibility_criteria",
    "cgpa_cutoff": "eligibility_criteria",
    "campus": "campus",
    "college": "campus",
    "location": "campus",
    "package": "package",
    "package_lpa": "package",
    "ctc": "package",
    "ctc_lpa": "package",
    "salary": "package",
    "compensation": "package",
    "drive_status": "drive_status",
    "status": "drive_status",
    "assessment_id": "assessment_id",
    "assessment_type": "assessment_type",
    "oa_type": "assessment_type",
    "test_type": "assessment_type",
    "test_pattern": "assessment_type",
    "duration_minutes": "duration_minutes",
    "duration": "duration_minutes",
    "duration_mins": "duration_minutes",
    "time_minutes": "duration_minutes",
    "question_count": "question_count",
    "questions": "question_count",
    "num_questions": "question_count",
    "difficulty_level": "difficulty_level",
    "difficulty": "difficulty_level",
    "oa_difficulty": "difficulty_level",
    "platform": "platform",
    "test_platform": "platform",
    "oa_platform": "platform",
    "topic_name": "topics",
    "topics": "topics",
    "tested_topics": "topics",
    "oa_topics": "topics",
    "student_id": "student_id",
    "student_name": "student_name",
    "candidate_name": "student_name",
    "student": "student_name",
    "branch": "branch",
    "department": "branch",
    "dept": "branch",
    "graduation_year": "graduation_year",
    "grad_year": "graduation_year",
    "passing_year": "graduation_year",
    "batch": "graduation_year",
    "public_profile_url": "public_profile_url",
    "profile_url": "public_profile_url",
    "linkedin": "public_profile_url",
    "application_date": "application_date",
    "applied_date": "application_date",
    "outcome": "outcome",
    "application_status": "outcome",
    "result": "outcome",
    "selection_status": "outcome",
    "source_id": "source_id",
    "source_url": "source_url",
    "source_type": "source_type",
    "collection_date": "collection_date",
    "verification_status": "verification_status",
    "round_name": "round_name",
    "round": "round_name",
    "interview_round": "round_name",
    "experience_text": "experience_text",
    "experience": "experience_text",
    "testimony": "experience_text",
    "interview_experience": "experience_text",
    "feedback": "experience_text",
    "experience_date": "experience_date",
    "interview_date": "experience_date",
    "submission_status": "submission_status",
    "experience_status": "submission_status",
}


def _norm_key(raw: Any) -> str:
    if raw is None:
        return ""
    s = str(raw).strip().lower()
    s = re.sub(r"[\s\-/]+", "_", s)
    s = re.sub(r"[^a-z0-9_]", "", s)
    return s.strip("_")


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _parse_int(val: Any, min_val: int | None = None, max_val: int | None = None) -> int | None:
    if val is None or str(val).strip() == "":
        return None
    if isinstance(val, bool):
        raise ValueError("Invalid integer")
    if isinstance(val, (int, float)):
        num = int(round(val))
    else:
        match = re.search(r"-?\d+", str(val).replace(",", ""))
        if not match:
            raise ValueError(f"Invalid integer: {val}")
        num = int(match.group(0))
    if min_val is not None and num < min_val:
        raise ValueError(f"Value {num} below minimum {min_val}")
    if max_val is not None and num > max_val:
        raise ValueError(f"Value {num} above maximum {max_val}")
    return num


def _parse_package(val: Any) -> float | None:
    if val is None or str(val).strip() == "":
        return None
    if isinstance(val, (int, float)):
        num = float(val)
    else:
        cleaned = re.sub(r"[₹,\s]", "", str(val))
        cleaned = re.sub(r"(lpa|lakhs?|l)$", "", cleaned, flags=re.IGNORECASE)
        match = re.search(r"\d+(?:\.\d+)?", cleaned)
        if not match:
            raise ValueError(f"Invalid package value: {val}")
        num = float(match.group(0))
    if num < 0 or num > 500:
        raise ValueError(f"Package {num} out of valid range (0-500 LPA)")
    return round(num, 2)


def _parse_date(val: Any) -> date | None:
    if val is None or str(val).strip() == "":
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, (int, float)) and 20000 < float(val) < 80000:
        return (datetime(1899, 12, 30) + timedelta(days=int(val))).date()
    text = str(val).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid date format: {val}")


def _norm_drive_status(val: Any) -> str:
    s = (_clean_str(val) or "UPCOMING").upper().replace(" ", "_")
    if s in VALID_DRIVE_STATUSES:
        return s
    if s in {"DONE", "FINISHED", "CLOSED"}:
        return "COMPLETED"
    if s in {"ACTIVE", "IN_PROGRESS", "RUNNING"}:
        return "ONGOING"
    if s in {"PLANNED", "SCHEDULED"}:
        return "UPCOMING"
    raise ValueError(f"Invalid drive_status: {val}")


def _norm_difficulty(val: Any) -> str | None:
    s = _clean_str(val)
    if not s:
        return None
    u = s.upper().replace(" ", "_")
    if u in VALID_DIFFICULTIES:
        return u
    if u in {"MODERATE", "INTERMEDIATE"}:
        return "MEDIUM"
    if u in {"TOUGH", "DIFFICULT"}:
        return "HARD"
    raise ValueError(f"Invalid difficulty_level: {val}")


def _norm_outcome(val: Any) -> str:
    s = (_clean_str(val) or "IN_PROGRESS").upper().replace(" ", "_")
    if s in VALID_OUTCOMES:
        return s
    if s in {"PLACED", "OFFERED", "HIRED", "ACCEPTED", "YES"}:
        return "SELECTED"
    if s in {"NOT_SELECTED", "FAILED", "NO", "DECLINED_BY_COMPANY"}:
        return "REJECTED"
    if s in {"PENDING", "ONGOING", "SHORTLISTED", "WAITING"}:
        return "IN_PROGRESS"
    raise ValueError(f"Invalid outcome: {val}")


def _split_topics(raw: Any) -> list[str]:
    text = _clean_str(raw)
    if not text:
        return []
    parts = re.split(r"[,;•|\n]+", text)
    seen = set()
    topics = []
    for p in parts:
        t = p.strip()
        if t and t.lower() not in seen:
            seen.add(t.lower())
            topics.append(t[:150])
    return topics


def _sheet_rows_as_dicts(ws, sheet_type: str | None = None) -> list[tuple[int, dict[str, Any]]]:
    rows_iter = ws.iter_rows(values_only=True)
    header_row = None
    header_idx = 0
    for idx, row in enumerate(rows_iter, start=1):
        if row and any(c is not None and str(c).strip() != "" for c in row):
            header_row = row
            header_idx = idx
            break
    if not header_row:
        return []

    mapped_headers: list[str] = []
    for cell in header_row:
        nk = _norm_key(cell)
        if nk == "name":
            if sheet_type == "students":
                mapped_headers.append("student_name")
            else:
                mapped_headers.append("company_name")
        else:
            mapped_headers.append(COLUMN_ALIASES.get(nk, nk))

    parsed = []
    for row_idx, row in enumerate(rows_iter, start=header_idx + 1):
        if not row or not any(c is not None and str(c).strip() != "" for c in row):
            continue
        item = {}
        for col_idx, col_name in enumerate(mapped_headers):
            if not col_name:
                continue
            val = row[col_idx] if col_idx < len(row) else None
            if col_name not in item or item[col_name] is None:
                item[col_name] = val
        parsed.append((row_idx, item))
    return parsed


class ExcelImporter:
    def __init__(self, conn):
        self.conn = conn
        self.cur = conn.cursor(dictionary=True)
        self.counts = {
            "companies_inserted": 0,
            "students_inserted": 0,
            "drives_inserted": 0,
            "assessments_inserted": 0,
            "topics_inserted": 0,
            "applications_inserted": 0,
            "sources_inserted": 0,
            "experiences_inserted": 0,
        }
        self.rows_processed = 0
        self.rows_inserted = 0
        self.rows_skipped = 0
        self.rows_rejected = 0
        self.errors: list[str] = []

    def _add_error(self, msg: str):
        if len(self.errors) < 50:
            self.errors.append(msg)

    def _get_or_create_company(self, row: dict[str, Any]) -> tuple[int | None, bool]:
        cid = row.get("company_id")
        name = _clean_str(row.get("company_name"))
        if cid is not None and str(cid).strip() != "" and not name:
            cid_int = _parse_int(cid, 1)
            self.cur.execute("SELECT company_id FROM companies WHERE company_id = %s", (cid_int,))
            found = self.cur.fetchone()
            if found:
                return found["company_id"], False
            raise ValueError(f"Company ID {cid_int} not found")

        if not name:
            raise ValueError("Missing company name")

        self.cur.execute("SELECT company_id FROM companies WHERE LOWER(name) = LOWER(%s)", (name,))
        existing = self.cur.fetchone()
        if existing:
            return existing["company_id"], False

        industry = _clean_str(row.get("industry"))
        website = _clean_str(row.get("company_website"))
        desc = _clean_str(row.get("description"))
        self.cur.execute(
            """
            INSERT INTO companies (name, industry, company_website, description)
            VALUES (%s, %s, %s, %s)
            """,
            (name[:150], industry[:100] if industry else None, website[:255] if website else None, desc),
        )
        self.counts["companies_inserted"] += 1
        return self.cur.lastrowid, True

    def _get_or_create_student(self, row: dict[str, Any]) -> tuple[int | None, bool]:
        sid = row.get("student_id")
        name = _clean_str(row.get("student_name"))
        if sid is not None and str(sid).strip() != "" and not name:
            sid_int = _parse_int(sid, 1)
            self.cur.execute("SELECT student_id FROM students WHERE student_id = %s", (sid_int,))
            found = self.cur.fetchone()
            if found:
                return found["student_id"], False
            raise ValueError(f"Student ID {sid_int} not found")

        if not name:
            raise ValueError("Missing student name")
        branch = _clean_str(row.get("branch")) or "Computer Science and Engineering"
        grad_year = _parse_int(row.get("graduation_year"), 1990, 2100) or 2026
        profile_url = _clean_str(row.get("public_profile_url"))

        self.cur.execute(
            """
            SELECT student_id FROM students
            WHERE LOWER(name) = LOWER(%s) AND LOWER(branch) = LOWER(%s) AND graduation_year = %s
            LIMIT 1
            """,
            (name, branch, grad_year),
        )
        existing = self.cur.fetchone()
        if existing:
            return existing["student_id"], False

        self.cur.execute(
            """
            INSERT INTO students (name, branch, graduation_year, public_profile_url)
            VALUES (%s, %s, %s, %s)
            """,
            (name[:150], branch[:100], grad_year, profile_url[:255] if profile_url else None),
        )
        self.counts["students_inserted"] += 1
        return self.cur.lastrowid, True

    def _get_or_create_drive(self, row: dict[str, Any]) -> tuple[int, bool]:
        did = row.get("drive_id")
        company_name = _clean_str(row.get("company_name"))
        role = _clean_str(row.get("role"))
        year_raw = row.get("year")

        if did is not None and str(did).strip() != "" and not (company_name and role):
            did_int = _parse_int(did, 1)
            self.cur.execute("SELECT drive_id FROM placement_drives WHERE drive_id = %s", (did_int,))
            found = self.cur.fetchone()
            if found:
                return found["drive_id"], False
            raise ValueError(f"Drive ID {did_int} not found")

        company_id, _ = self._get_or_create_company(row)
        if not role:
            raise ValueError("Missing placement drive role")
        year = _parse_int(year_raw, 1990, 2100)
        if not year:
            raise ValueError("Missing or invalid placement drive year")
        campus = _clean_str(row.get("campus")) or "RVCE"

        self.cur.execute(
            """
            SELECT drive_id FROM placement_drives
            WHERE company_id = %s AND year = %s AND LOWER(role) = LOWER(%s) AND LOWER(COALESCE(campus, 'RVCE')) = LOWER(%s)
            LIMIT 1
            """,
            (company_id, year, role, campus),
        )
        existing = self.cur.fetchone()
        if existing:
            return existing["drive_id"], False

        package = _parse_package(row.get("package"))
        eligibility = _clean_str(row.get("eligibility_criteria"))
        status = _norm_drive_status(row.get("drive_status"))

        self.cur.execute(
            """
            INSERT INTO placement_drives (company_id, year, role, eligibility_criteria, campus, package, drive_status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (company_id, year, role[:150], eligibility, campus[:150], package, status),
        )
        self.counts["drives_inserted"] += 1
        return self.cur.lastrowid, True

    def _get_or_create_assessment(self, row: dict[str, Any], drive_id: int) -> tuple[int, bool]:
        aid = row.get("assessment_id")
        assessment_type = _clean_str(row.get("assessment_type"))
        if aid is not None and str(aid).strip() != "" and not assessment_type:
            aid_int = _parse_int(aid, 1)
            self.cur.execute("SELECT assessment_id FROM assessments WHERE assessment_id = %s", (aid_int,))
            found = self.cur.fetchone()
            if found:
                return found["assessment_id"], False
            raise ValueError(f"Assessment ID {aid_int} not found")

        if not assessment_type:
            raise ValueError("Missing assessment_type")
        platform = _clean_str(row.get("platform"))
        duration = _parse_int(row.get("duration_minutes"), 1, 1000)
        qcount = _parse_int(row.get("question_count"), 1, 1000)
        difficulty = _norm_difficulty(row.get("difficulty_level"))

        self.cur.execute(
            """
            SELECT assessment_id FROM assessments
            WHERE drive_id = %s AND LOWER(assessment_type) = LOWER(%s)
              AND LOWER(COALESCE(platform, '')) = LOWER(COALESCE(%s, ''))
            LIMIT 1
            """,
            (drive_id, assessment_type, platform),
        )
        existing = self.cur.fetchone()
        inserted = False
        if existing:
            assessment_id = existing["assessment_id"]
        else:
            self.cur.execute(
                """
                INSERT INTO assessments (drive_id, assessment_type, duration_minutes, question_count, difficulty_level, platform)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    drive_id,
                    assessment_type[:100],
                    duration,
                    qcount,
                    difficulty,
                    platform[:150] if platform else None,
                ),
            )
            assessment_id = self.cur.lastrowid
            self.counts["assessments_inserted"] += 1
            inserted = True

        for topic in _split_topics(row.get("topics")):
            if self._insert_topic(assessment_id, topic):
                inserted = True
        return assessment_id, inserted

    def _insert_topic(self, assessment_id: int, topic_name: str) -> bool:
        self.cur.execute(
            """
            SELECT topic_id FROM assessment_topics
            WHERE assessment_id = %s AND LOWER(topic_name) = LOWER(%s)
            LIMIT 1
            """,
            (assessment_id, topic_name),
        )
        if self.cur.fetchone():
            return False
        self.cur.execute(
            "INSERT INTO assessment_topics (assessment_id, topic_name) VALUES (%s, %s)",
            (assessment_id, topic_name[:150]),
        )
        self.counts["topics_inserted"] += 1
        return True

    def _insert_application(self, row: dict[str, Any], student_id: int, drive_id: int) -> bool:
        self.cur.execute(
            "SELECT application_id FROM applications WHERE student_id = %s AND drive_id = %s LIMIT 1",
            (student_id, drive_id),
        )
        if self.cur.fetchone():
            return False
        app_date = _parse_date(row.get("application_date"))
        outcome = _norm_outcome(row.get("outcome"))
        self.cur.execute(
            """
            INSERT INTO applications (student_id, drive_id, application_date, outcome)
            VALUES (%s, %s, %s, %s)
            """,
            (student_id, drive_id, app_date, outcome),
        )
        self.counts["applications_inserted"] += 1
        return True

    def _get_or_create_source(self, row: dict[str, Any], default_type: str = "INSTITUTIONAL") -> tuple[int, bool]:
        sid = row.get("source_id")
        if sid is not None and str(sid).strip() != "":
            sid_int = _parse_int(sid, 1)
            self.cur.execute("SELECT source_id FROM sources WHERE source_id = %s", (sid_int,))
            found = self.cur.fetchone()
            if found:
                return found["source_id"], False
            raise ValueError(f"Source ID {sid_int} not found")

        source_url = _clean_str(row.get("source_url"))
        source_type = (_clean_str(row.get("source_type")) or default_type).upper()
        if source_type not in VALID_SOURCE_TYPES:
            source_type = "OTHER"
        ver_status = (_clean_str(row.get("verification_status")) or "VERIFIED").upper()
        if ver_status not in VALID_VERIFICATION_STATUSES:
            ver_status = "PENDING"
        col_date = _parse_date(row.get("collection_date")) or date.today()

        if source_url:
            self.cur.execute(
                "SELECT source_id FROM sources WHERE source_url = %s AND source_type = %s LIMIT 1",
                (source_url[:500], source_type),
            )
            found = self.cur.fetchone()
            if found:
                return found["source_id"], False

        self.cur.execute(
            """
            INSERT INTO sources (source_url, source_type, collection_date, verification_status)
            VALUES (%s, %s, %s, %s)
            """,
            (source_url[:500] if source_url else None, source_type, col_date, ver_status),
        )
        self.counts["sources_inserted"] += 1
        return self.cur.lastrowid, True

    def _insert_experience(self, row: dict[str, Any], drive_id: int, student_id: int | None) -> bool:
        exp_text = _clean_str(row.get("experience_text"))
        if not exp_text:
            raise ValueError("Missing experience_text")
        round_name = _clean_str(row.get("round_name"))
        exp_date = _parse_date(row.get("experience_date"))
        sub_status = (_clean_str(row.get("submission_status")) or "APPROVED").upper()
        if sub_status not in VALID_SUBMISSION_STATUSES:
            raise ValueError(f"Invalid submission_status: {sub_status}")

        self.cur.execute(
            """
            SELECT experience_id FROM student_experiences
            WHERE drive_id = %s AND COALESCE(student_id, 0) = COALESCE(%s, 0)
              AND LOWER(COALESCE(round_name, '')) = LOWER(COALESCE(%s, ''))
              AND experience_text = %s
            LIMIT 1
            """,
            (drive_id, student_id, round_name, exp_text),
        )
        if self.cur.fetchone():
            return False

        source_id, _ = self._get_or_create_source(
            row, default_type="STUDENT" if student_id else "INSTITUTIONAL"
        )
        self.cur.execute(
            """
            INSERT INTO student_experiences (drive_id, student_id, source_id, round_name, experience_text, experience_date, submission_status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                drive_id,
                student_id,
                source_id,
                round_name[:150] if round_name else None,
                exp_text,
                exp_date,
                sub_status,
            ),
        )
        self.counts["experiences_inserted"] += 1
        return True

    def process_workbook(self, file_stream, file_name: str, uploaded_by: int) -> dict[str, Any]:
        wb = openpyxl.load_workbook(file_stream, data_only=True)
        relational_sheets: dict[str, list[tuple[str, Any]]] = {}
        combined_sheets: list[tuple[str, Any]] = []

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            norm_sheet = _norm_key(sheet_name)
            canonical = SHEET_CANONICAL_MAP.get(norm_sheet)
            if canonical:
                relational_sheets.setdefault(canonical, []).append((sheet_name, ws))
            else:
                combined_sheets.append((sheet_name, ws))

        order = [
            "companies",
            "students",
            "placement_drives",
            "assessments",
            "assessment_topics",
            "sources",
            "applications",
            "student_experiences",
        ]

        for table_type in order:
            for orig_name, ws in relational_sheets.get(table_type, []):
                self._process_relational_sheet(orig_name, ws, table_type)

        for orig_name, ws in combined_sheets:
            self._process_combined_sheet(orig_name, ws)

        self.cur.execute(
            """
            INSERT INTO import_batches (file_name, uploaded_by, rows_processed, rows_inserted, rows_skipped, rows_rejected)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                file_name[:255],
                uploaded_by,
                self.rows_processed,
                self.rows_inserted,
                self.rows_skipped,
                self.rows_rejected,
            ),
        )
        batch_id = self.cur.lastrowid
        self.conn.commit()

        return {
            "batch_id": batch_id,
            "file_name": file_name,
            "rows_processed": self.rows_processed,
            "rows_inserted": self.rows_inserted,
            "rows_skipped": self.rows_skipped,
            "rows_rejected": self.rows_rejected,
            "details": self.counts,
            "errors": self.errors,
        }

    def _process_relational_sheet(self, sheet_name: str, ws, table_type: str):
        rows = _sheet_rows_as_dicts(ws, table_type)
        for row_idx, row in rows:
            self.rows_processed += 1
            try:
                inserted = False
                if table_type == "companies":
                    _, inserted = self._get_or_create_company(row)
                elif table_type == "students":
                    _, inserted = self._get_or_create_student(row)
                elif table_type == "placement_drives":
                    _, inserted = self._get_or_create_drive(row)
                elif table_type == "assessments":
                    drive_id, _ = self._get_or_create_drive(row)
                    _, inserted = self._get_or_create_assessment(row, drive_id)
                elif table_type == "assessment_topics":
                    aid = row.get("assessment_id")
                    if aid is not None and str(aid).strip() != "":
                        assessment_id = _parse_int(aid, 1)
                        self.cur.execute(
                            "SELECT assessment_id FROM assessments WHERE assessment_id = %s",
                            (assessment_id,),
                        )
                        if not self.cur.fetchone():
                            raise ValueError(f"Assessment ID {assessment_id} not found")
                    else:
                        drive_id, _ = self._get_or_create_drive(row)
                        assessment_id, _ = self._get_or_create_assessment(row, drive_id)
                    topics = _split_topics(row.get("topics"))
                    if not topics:
                        raise ValueError("Missing topic_name")
                    for topic in topics:
                        if self._insert_topic(assessment_id, topic):
                            inserted = True
                elif table_type == "sources":
                    _, inserted = self._get_or_create_source(row)
                elif table_type == "applications":
                    student_id, _ = self._get_or_create_student(row)
                    drive_id, _ = self._get_or_create_drive(row)
                    inserted = self._insert_application(row, student_id, drive_id)
                elif table_type == "student_experiences":
                    drive_id, _ = self._get_or_create_drive(row)
                    student_id = None
                    if _clean_str(row.get("student_name")) or (
                        row.get("student_id") is not None and str(row.get("student_id")).strip() != ""
                    ):
                        student_id, _ = self._get_or_create_student(row)
                    inserted = self._insert_experience(row, drive_id, student_id)

                if inserted:
                    self.rows_inserted += 1
                else:
                    self.rows_skipped += 1
            except Exception as exc:
                self.rows_rejected += 1
                self._add_error(f"Sheet '{sheet_name}' row {row_idx}: {exc}")

    def _process_combined_sheet(self, sheet_name: str, ws):
        rows = _sheet_rows_as_dicts(ws, "combined")
        for row_idx, row in rows:
            self.rows_processed += 1
            try:
                any_inserted = False
                has_company = bool(_clean_str(row.get("company_name")) or _clean_str(row.get("company_id")))
                has_student = bool(_clean_str(row.get("student_name")) or _clean_str(row.get("student_id")))
                has_drive = bool(_clean_str(row.get("role")) or _clean_str(row.get("drive_id")))
                has_assessment = bool(_clean_str(row.get("assessment_type")) or _clean_str(row.get("assessment_id")))
                has_experience = bool(_clean_str(row.get("experience_text")))
                has_outcome = bool(_clean_str(row.get("outcome")) or _clean_str(row.get("application_date")))

                if not any([has_company, has_student, has_drive, has_assessment, has_experience]):
                    raise ValueError("Row has no recognizable company, drive, student, assessment, or experience fields")

                if has_company:
                    _, c_ins = self._get_or_create_company(row)
                    any_inserted = any_inserted or c_ins

                student_id = None
                if has_student:
                    student_id, s_ins = self._get_or_create_student(row)
                    any_inserted = any_inserted or s_ins

                drive_id = None
                if has_drive:
                    drive_id, d_ins = self._get_or_create_drive(row)
                    any_inserted = any_inserted or d_ins

                if has_assessment:
                    if not drive_id:
                        raise ValueError("Assessment requires placement drive (role & year)")
                    _, a_ins = self._get_or_create_assessment(row, drive_id)
                    any_inserted = any_inserted or a_ins

                if has_outcome and student_id and drive_id:
                    app_ins = self._insert_application(row, student_id, drive_id)
                    any_inserted = any_inserted or app_ins

                if has_experience:
                    if not drive_id:
                        raise ValueError("Experience requires placement drive (role & year)")
                    exp_ins = self._insert_experience(row, drive_id, student_id)
                    any_inserted = any_inserted or exp_ins

                if any_inserted:
                    self.rows_inserted += 1
                else:
                    self.rows_skipped += 1
            except Exception as exc:
                self.rows_rejected += 1
                self._add_error(f"Sheet '{sheet_name}' row {row_idx}: {exc}")


def import_excel_file(file_stream, file_name: str, uploaded_by: int) -> dict[str, Any]:
    conn = None
    try:
        conn = get_connection()
        importer = ExcelImporter(conn)
        return importer.process_workbook(file_stream, file_name, uploaded_by)
    finally:
        if conn is not None and conn.is_connected():
            conn.close()
