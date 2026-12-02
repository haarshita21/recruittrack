"""
Step 7: assessment patterns, topic counts, platforms, difficulty.
Each test uses its own throwaway company (fixture below), so results don't depend on seed data.
"""
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from conftest import ADMIN, ALUMNI, needs_databases

from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine

pytestmark = needs_databases


@pytest.fixture
def company():
    """
    Test Co: drive 2026 with 3 assessments, drive 2025 with 1.
      a1 2026 round 1 Online Test          90 min  medium  HackerRank  3 questions  DSA, Aptitude
      a2 2026 round 2 Technical Interview  45 min  hard    In-person   -            DSA, DBMS
      a3 2026 round 3 HR Interview          -      -        -          -            (no topics)
      a4 2025 round 1 Online Test          60 min  medium  HackerRank  5 questions  DSA
    a3 is inserted FIRST on purpose, so entry order (assessment_id) differs from round order.
    """
    def insert(conn, sql, **params):
        return conn.execute(text(sql), params).lastrowid

    with get_engine().begin() as c:
        cid = insert(c, "INSERT INTO companies (name) VALUES (:n)", n="Test Co " + uuid.uuid4().hex[:8])
        d26 = insert(c, "INSERT INTO placement_drives (company_id, year, role) VALUES (:c, 2026, 'SDE')", c=cid)
        d25 = insert(c, "INSERT INTO placement_drives (company_id, year, role) VALUES (:c, 2025, 'SDE')", c=cid)
        add = (
            "INSERT INTO assessments "
            "(drive_id, round_no, type, duration, difficulty_level, platform, question_count) "
            "VALUES (:d, :r, :t, :dur, :diff, :p, :q)"
        )
        a3 = insert(c, add, d=d26, r=3, t="HR Interview", dur=None, diff=None, p=None, q=None)
        a1 = insert(c, add, d=d26, r=1, t="Online Test", dur=90, diff="medium", p="HackerRank", q=3)
        a2 = insert(c, add, d=d26, r=2, t="Technical Interview", dur=45, diff="hard", p="In-person", q=None)
        a4 = insert(c, add, d=d25, r=1, t="Online Test", dur=60, diff="medium", p="HackerRank", q=5)
        for a, topic in [(a1, "DSA"), (a1, "Aptitude"), (a2, "DSA"), (a2, "DBMS"), (a4, "DSA")]:
            c.execute(text("INSERT INTO assessment_topics VALUES (:a, :t)"), {"a": a, "t": topic})

    yield {"id": cid, "d26": d26, "d25": d25, "a1": a1, "a2": a2, "a3": a3, "a4": a4}

    # Remove everything, experiences first (they reference the drives).
    drives = {"d26": d26, "d25": d25}
    with get_engine().begin() as c:
        exp = c.execute(
            text("SELECT experience_id, source_id FROM student_experiences WHERE drive_id IN (:d26, :d25)"), drives
        ).all()
        for eid, sid in exp:
            c.execute(text("DELETE FROM moderation_log WHERE experience_id = :e"), {"e": eid})
            c.execute(text("DELETE FROM student_experiences WHERE experience_id = :e"), {"e": eid})
            c.execute(text("DELETE FROM sources WHERE source_id = :s"), {"s": sid})
        c.execute(text("DELETE FROM assessments WHERE drive_id IN (:d26, :d25)"), drives)  # topics cascade
        c.execute(text("DELETE FROM placement_drives WHERE drive_id IN (:d26, :d25)"), drives)
        c.execute(text("DELETE FROM companies WHERE company_id = :c"), {"c": cid})
    get_experiences_collection().delete_many({"experience_id": {"$in": [e for e, _ in exp]}})


def get(client, endpoint, **query):
    r = client.get("/api/assessments/" + endpoint, params=query)
    assert r.status_code == 200, r.text
    return r.json()


# --- patterns -----------------------------------------------------------------

def test_patterns_group_rounds_by_drive_newest_year_first(client, company):
    body = get(client, "patterns", company_id=company["id"])
    assert body["count"] == 2
    d2026, d2025 = body["drives"]
    assert (d2026["year"], d2025["year"]) == (2026, 2025)
    # round order, not entry order (HR was inserted first but is round 3)
    assert [(a["round_no"], a["type"]) for a in d2026["assessments"]] == [
        (1, "Online Test"), (2, "Technical Interview"), (3, "HR Interview")]
    first = d2026["assessments"][0]
    assert first["topics"] == ["Aptitude", "DSA"]  # split back into a list, sorted
    assert (first["duration"], first["difficulty_level"], first["platform"], first["question_count"]) == (
        90, "medium", "HackerRank", 3)
    assert d2026["assessments"][2]["topics"] == []  # no topics recorded -> empty list, not [""]


def test_patterns_year_filter(client, company):
    body = get(client, "patterns", company_id=company["id"], year=2025)
    assert body["count"] == 1 and body["drives"][0]["assessments"][0]["assessment_id"] == company["a4"]


# --- topic counts -------------------------------------------------------------

def topics_of(body):
    return {t["topic"]: (t["assessment_count"], t["experience_count"]) for t in body["topics"]}


def test_topic_counts_from_assessments(client, company):
    body = get(client, "topic-counts", company_id=company["id"])
    assert [t["topic"] for t in body["topics"]] == [
        "DSA", "DBMS", "OOP", "Operating Systems", "Computer Networks", "Projects", "Aptitude", "HR"]
    counts = topics_of(body)
    assert counts["DSA"] == (3, 0)
    assert counts["DBMS"] == (1, 0) and counts["Aptitude"] == (1, 0)
    assert counts["HR"] == (0, 0)  # every label is listed, even with zero
    assert topics_of(get(client, "topic-counts", company_id=company["id"], year=2025))["DSA"] == (1, 0)


def test_topic_counts_include_only_approved_experiences(client, company):
    def post(text_):
        r = client.post("/api/experiences", headers=ALUMNI, json={
            "drive_id": company["d26"], "round_name": "Technical 1",
            "experience_date": "2026-08-19", "experience_text": text_})
        assert r.status_code == 201
        return r.json()["experience_id"]

    approved = post("They asked SQL joins and normalization questions.")
    post("Another question about SQL indexing and transactions.")  # stays pending
    client.patch(f"/api/experiences/{approved}/status", headers=ADMIN, json={"status": "approved"})

    body = get(client, "topic-counts", company_id=company["id"])
    assert body["approved_experiences"] == 1
    assert topics_of(body)["DBMS"] == (1, 1)  # 1 assessment, 1 approved experience (pending one ignored)


# --- platforms and difficulty -------------------------------------------------

def test_platforms(client, company):
    rows = {p["platform"]: p for p in get(client, "platforms", company_id=company["id"])["platforms"]}
    assert (rows["HackerRank"]["assessment_count"], rows["HackerRank"]["drive_count"]) == (2, 2)
    assert rows["In-person"]["assessment_count"] == 1
    assert rows[None]["assessment_count"] == 1  # not recorded, still counted


def test_difficulty_averages_ignore_missing_values(client, company):
    levels = {l["difficulty_level"]: l for l in get(client, "difficulty", company_id=company["id"])["levels"]}
    assert list(levels) == ["easy", "medium", "hard", None]
    assert levels["medium"] == {
        "difficulty_level": "medium", "assessment_count": 2, "avg_duration": 75.0, "avg_question_count": 4.0}
    assert levels["hard"]["avg_question_count"] is None  # its only question_count is NULL
    assert levels["easy"] == {
        "difficulty_level": "easy", "assessment_count": 0, "avg_duration": None, "avg_question_count": None}
    assert levels[None]["assessment_count"] == 1


# --- validation and access ----------------------------------------------------

def test_public_and_validated(client):
    assert client.get("/api/assessments/patterns").status_code == 200  # no login needed
    assert client.get("/api/assessments/patterns?year=1999").status_code == 422
    assert client.get("/api/assessments/difficulty?company_id=0").status_code == 422
    assert get(client, "patterns", company_id=999999)["count"] == 0  # unknown company: empty, not an error


# --- database constraints (1NF topics table) ----------------------------------

def rejected(sql, params):
    with get_engine().connect() as c:
        t = c.begin()
        try:
            c.execute(text(sql), params)
            return False
        except (IntegrityError, OperationalError):
            return True
        finally:
            t.rollback()


def test_constraints_reject_bad_topic_duplicates_and_negative_counts(company):
    assert rejected("INSERT INTO assessment_topics VALUES (:a, 'Cooking')", {"a": company["a1"]})
    assert rejected("INSERT INTO assessment_topics VALUES (:a, 'DSA')", {"a": company["a1"]})  # already there
    assert rejected(
        "INSERT INTO assessments (drive_id, round_no, type, question_count) VALUES (:d, 9, 'Online Test', -1)",
        {"d": company["d26"]},
    )


def test_round_no_rules(company):
    add = "INSERT INTO assessments (drive_id, round_no, type) VALUES (:d, :r, 'Online Test')"
    assert rejected(add, {"d": company["d26"], "r": 2})  # round 2 already exists in this drive
    assert rejected(add, {"d": company["d26"], "r": 0})  # CHECK round_no >= 1
    assert rejected("INSERT INTO assessments (drive_id, type) VALUES (:d, 'Online Test')", {"d": company["d26"]})
    assert not rejected(add, {"d": company["d25"], "r": 2})  # round 2 is free in the other drive


def test_deleting_an_assessment_cascades_to_its_topics(company):
    with get_engine().connect() as c:
        t = c.begin()
        c.execute(text("DELETE FROM assessments WHERE assessment_id = :a"), {"a": company["a2"]})
        left = c.execute(
            text("SELECT COUNT(*) FROM assessment_topics WHERE assessment_id = :a"), {"a": company["a2"]}
        ).scalar()
        t.rollback()
    assert left == 0
