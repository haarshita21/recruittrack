"""
Step 8a: stored procedure sp_fallback_companies (report Query 6): companies with no approved experience.
Uses a throwaway company with one drive; experiences are inserted directly in SQL (the procedure
only reads MySQL, so no MongoDB document is needed). Everything is deleted afterwards.
"""
import uuid

import pytest
from sqlalchemy import text

from conftest import needs_databases

from backend.database.mysql import get_engine

pytestmark = needs_databases


def call_fallback():
    with get_engine().connect() as conn:
        return [tuple(r) for r in conn.execute(text("CALL sp_fallback_companies()")).all()]


def report_q6():
    q6 = open("docs/recruittrack_report_queries.sql", encoding="utf-8").read()
    q6 = q6.split("-- Q6")[1].split("-- Q7")[0].strip().rstrip(";")
    with get_engine().connect() as conn:
        return [tuple(r) for r in conn.execute(text(q6)).all()]


@pytest.fixture
def company():
    """A company with one drive and no experiences; add_experience(status) adds one."""
    name = "Fallback Co " + uuid.uuid4().hex[:8]
    with get_engine().begin() as c:
        cid = c.execute(text("INSERT INTO companies (name) VALUES (:n)"), {"n": name}).lastrowid
        did = c.execute(
            text("INSERT INTO placement_drives (company_id, year, role) VALUES (:c, 2026, 'SDE')"), {"c": cid}
        ).lastrowid
    made = []

    def add_experience(status):
        with get_engine().begin() as c:
            sid = c.execute(
                text("INSERT INTO sources (source_type, collection_date) VALUES ('student', CURDATE())")
            ).lastrowid
            eid = c.execute(
                text(
                    "INSERT INTO student_experiences "
                    "(drive_id, source_id, round_name, experience_date, moderation_status) "
                    "VALUES (:d, :s, 'Technical 1', '2025-08-19', :st)"
                ),
                {"d": did, "s": sid, "st": status},
            ).lastrowid
        made.append((eid, sid))

    yield {"row": (cid, name), "add_experience": add_experience}

    with get_engine().begin() as c:
        for eid, sid in made:
            c.execute(text("DELETE FROM moderation_log WHERE experience_id = :e"), {"e": eid})
            c.execute(text("DELETE FROM student_experiences WHERE experience_id = :e"), {"e": eid})
            c.execute(text("DELETE FROM sources WHERE source_id = :s"), {"s": sid})
        c.execute(text("DELETE FROM placement_drives WHERE drive_id = :d"), {"d": did})
        c.execute(text("DELETE FROM companies WHERE company_id = :c"), {"c": cid})


def test_company_without_experiences_needs_fallback(company):
    assert company["row"] in call_fallback()


def test_pending_and_rejected_experiences_do_not_count(company):
    company["add_experience"]("pending")
    company["add_experience"]("rejected")
    assert company["row"] in call_fallback()


def test_one_approved_experience_removes_the_company(company):
    company["add_experience"]("pending")
    company["add_experience"]("approved")
    assert company["row"] not in call_fallback()


def test_procedure_returns_exactly_report_query_6(company):
    company["add_experience"]("pending")
    assert call_fallback() == report_q6()


def test_sorted_by_company_name():
    names = [name for _, name in call_fallback()]
    assert names == sorted(names, key=str.casefold)  # MySQL compares names without case (utf8mb4_0900_ai_ci)
