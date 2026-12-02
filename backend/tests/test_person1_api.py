"""Person 1's endpoints on the merged schema (INTEGRATION_PLAN.md step D): answer 200, keep the shape her frontend
reads (frontend/src/pages/*.jsx), translate the new values back to her old ones, and leak no personal data.

Each test gets a throwaway company with two drives, three assessment rounds, four applicants (one per final_status),
and one approved + one pending experience. Everything is deleted afterwards, in both databases.
"""
import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

import auth as p1_auth
import routers.company_intel as company_intel
from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine
from conftest import ADMIN, ALUMNI, STUDENT, needs_databases

pytestmark = needs_databases

STUDENT_NAMES = [("Zelda", "Quorrington"), ("Yorick", "Pemberwell"), ("Xanthe", "Oddlebury"), ("Wilmer", "Nuttingham")]


@pytest.fixture
def world(client):
    """A company of our own, so the numbers are known exactly. Returns its ids and names."""
    tag = uuid.uuid4().hex[:8]
    w = {"tag": tag, "name": f"P1Test {tag}", "industry": f"Industry {tag}", "students": [], "experiences": []}
    with get_engine().begin() as conn:
        def insert(sql, **params):
            return conn.execute(text(sql), params).lastrowid

        w["company_id"] = insert("INSERT INTO companies (name, industry, description) VALUES (:n, :i, 'test company')",
                                 n=w["name"], i=w["industry"])
        w["drive_a"] = insert("INSERT INTO placement_drives (company_id, year, drive_date, role, package_lpa, campus, "
                              "drive_status) VALUES (:c, 2026, '2025-08-18', 'SDE', 24.50, 'on-campus', 'completed')",
                              c=w["company_id"])
        w["drive_b"] = insert("INSERT INTO placement_drives (company_id, year, role, package_lpa, campus, drive_status) "
                              "VALUES (:c, 2025, 'Analyst', 12.00, 'virtual', 'ongoing')", c=w["company_id"])
        a1 = insert("INSERT INTO assessments (drive_id, round_no, type, duration, difficulty_level, platform, question_count) "
                    "VALUES (:d, 1, 'Online Test', 90, 'hard', 'HackerRank', 3)", d=w["drive_a"])
        a2 = insert("INSERT INTO assessments (drive_id, round_no, type, duration, difficulty_level, platform) "
                    "VALUES (:d, 2, 'Technical Interview', 45, 'medium', 'In-person')", d=w["drive_a"])
        insert("INSERT INTO assessments (drive_id, round_no, type) VALUES (:d, 1, 'HR Interview')", d=w["drive_b"])
        for aid, topic in ((a1, "DSA"), (a1, "Aptitude"), (a2, "DBMS"), (a2, "DSA")):
            insert("INSERT INTO assessment_topics (assessment_id, topic) VALUES (:a, :t)", a=aid, t=topic)
        for (first, last), status in zip(STUDENT_NAMES, ("selected", "not_selected", "withdrawn", "in_progress")):
            sid = insert("INSERT INTO students (first_name, last_name, branch, graduation_year) VALUES (:f, :l, 'CSE', 2026)",
                         f=first, l=last)
            w["students"].append(sid)
            insert("INSERT INTO applications (student_id, drive_id, application_date, outcome, final_status) "
                   "VALUES (:s, :d, '2025-08-10', 'HR Interview', :st)", s=sid, d=w["drive_a"], st=status)

    # Experiences through Person 2's real submit + approve (redaction, two databases, trigger)
    def submit(text_):
        r = client.post("/api/experiences", headers=ALUMNI, json={
            "drive_id": w["drive_a"], "round_name": "Technical 1", "experience_date": "2025-08-19", "experience_text": text_})
        assert r.status_code == 201, r.text
        w["experiences"].append(r.json()["experience_id"])
        return r.json()["experience_id"]

    w["approved"] = submit("Rahul Sharma asked me about SQL joins and normalization.")
    assert client.patch(f"/api/experiences/{w['approved']}/status", headers=ADMIN,
                        json={"status": "approved"}).status_code == 200
    w["pending"] = submit("A pending one about operating systems.")
    yield w

    get_experiences_collection().delete_many({"experience_id": {"$in": w["experiences"]}})
    with get_engine().begin() as conn:
        def run(sql, **params):
            conn.execute(text(sql), params)

        drives = {"c": w["company_id"]}
        for eid in w["experiences"]:
            source = conn.execute(text("SELECT source_id FROM student_experiences WHERE experience_id = :e"), {"e": eid}).scalar()
            run("DELETE FROM moderation_log WHERE experience_id = :e", e=eid)
            run("DELETE FROM student_experiences WHERE experience_id = :e", e=eid)
            run("DELETE FROM sources WHERE source_id = :s", s=source)
        run("DELETE FROM applications WHERE drive_id IN (SELECT drive_id FROM placement_drives WHERE company_id = :c)", **drives)
        run("DELETE FROM assessments WHERE drive_id IN (SELECT drive_id FROM placement_drives WHERE company_id = :c)", **drives)
        run("DELETE FROM placement_drives WHERE company_id = :c", **drives)
        run("DELETE FROM companies WHERE company_id = :c", **drives)
        for sid in w["students"]:
            run("DELETE FROM students WHERE student_id = :s", s=sid)


def no_personal_data(response):
    """Public answers: no student's name, no student_id."""
    body = response.text
    for first, last in STUDENT_NAMES:
        assert first not in body and last not in body
    assert "student_id" not in body and "@recruittrack" not in body


# --- /api/companies --------------------------------------------------------------------------------------------------

def test_company_list(client, world):
    r = client.get("/api/companies", params={"search": world["tag"]})
    assert r.status_code == 200
    [row] = r.json()
    assert row == {
        "company_id": world["company_id"], "name": world["name"], "industry": world["industry"],
        "company_website": None, "description": "test company",
        "total_drives": 2, "highest_package": 24.5, "avg_package": 18.25, "total_assessments": 3,
        "total_experiences": 1,  # approved only: the pending one doesn't count
    }
    assert [c["name"] for c in client.get("/api/companies", params={"industry": world["industry"]}).json()] == [world["name"]]
    no_personal_data(r)


def test_company_detail(client, world):
    r = client.get(f"/api/companies/{world['company_id']}")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"company", "selection_by_year", "drives", "assessments", "experiences"}
    assert body["company"]["name"] == world["name"]

    drive_a, drive_b = body["drives"]  # newest year first
    assert (drive_a["role"], drive_a["package"], drive_a["drive_status"], drive_a["application_count"],
            drive_a["selected_count"], drive_a["campus"]) == ("SDE", 24.5, "COMPLETED", 4, 1, "on-campus")
    assert (drive_b["drive_status"], drive_b["package"], drive_b["application_count"]) == ("ONGOING", 12.0, 0)

    assert body["selection_by_year"] == [
        {"year": 2025, "drive_count": 1, "applicants": 0, "selected": 0},
        {"year": 2026, "drive_count": 1, "applicants": 4, "selected": 1},
    ]

    rounds = [(a["year"], a["round_no"], a["assessment_type"], a["difficulty_level"], a["duration_minutes"], a["topics"])
              for a in body["assessments"]]
    assert rounds == [
        (2026, 1, "Online Test", "HARD", 90, "Aptitude • DSA"),
        (2026, 2, "Technical Interview", "MEDIUM", 45, "DBMS • DSA"),
        (2025, 1, "HR Interview", None, None, None),
    ]

    [exp] = body["experiences"]  # only the approved one
    assert exp["experience_id"] == world["approved"]
    assert exp["experience_text"].startswith("[NAME REDACTED] asked me about SQL joins")  # text from MongoDB, redacted
    assert exp["student_name"] == "ISE student, 2026 batch"  # the anonymous label, never a name
    assert (exp["round_name"], exp["year"], exp["submission_status"], exp["verification_status"]) == \
        ("Technical 1", 2026, "APPROVED", "UNVERIFIED")
    assert "Rahul" not in r.text and "Sharma" not in r.text
    no_personal_data(r)


def test_company_detail_unknown_is_404(client):
    assert client.get("/api/companies/999999999").status_code == 404


# --- /api/placement-drives, /api/drives-options ----------------------------------------------------------------------

def test_placement_drives(client, world):
    r = client.get("/api/placement-drives", params={"company_id": world["company_id"]})
    assert r.status_code == 200
    first = r.json()[0]
    assert {"drive_id", "company_id", "year", "role", "eligibility_criteria", "campus", "package", "drive_status",
            "company_name", "industry", "assessment_count", "application_count", "selected_count"} == set(first)
    assert [(d["role"], d["drive_status"], d["package"], d["assessment_count"], d["selected_count"]) for d in r.json()] == \
        [("SDE", "COMPLETED", 24.5, 2, 1), ("Analyst", "ONGOING", 12.0, 1, 0)]
    no_personal_data(r)


@pytest.mark.parametrize("status, roles", [("COMPLETED", ["SDE"]), ("ONGOING", ["Analyst"]), ("CANCELLED", []), ("ALL", ["SDE", "Analyst"])])
def test_placement_drives_status_filter_takes_her_values(client, world, status, roles):
    r = client.get("/api/placement-drives", params={"company_id": world["company_id"], "status": status})
    assert [d["role"] for d in r.json()] == roles


def test_placement_drives_search_and_bad_filters(client, world):
    assert [d["role"] for d in client.get("/api/placement-drives", params={"search": world["tag"]}).json()] == ["SDE", "Analyst"]
    assert client.get("/api/placement-drives", params={"company_id": "abc"}).status_code == 400
    assert client.get("/api/placement-drives", params={"year": "20x6"}).status_code == 400


def test_drives_options(client, world):
    r = client.get("/api/drives-options")
    assert r.status_code == 200
    mine = [d for d in r.json() if d["company_id"] == world["company_id"]]
    assert {(d["role"], d["drive_status"], d["company_name"]) for d in mine} == \
        {("SDE", "COMPLETED", world["name"]), ("Analyst", "ONGOING", world["name"])}
    assert set(mine[0]) == {"drive_id", "company_id", "company_name", "role", "year", "drive_status"}


# --- /api/dashboard --------------------------------------------------------------------------------------------------

def test_dashboard_numbers_and_shape(client, world):
    r = client.get("/api/dashboard", params={"company_id": world["company_id"]})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"stats", "filter_options", "drives_by_year", "difficulty_distribution",
                         "outcome_distribution", "top_packages", "recent_drives"}
    stats = body["stats"]
    assert (stats["total_companies"], stats["total_drives"], stats["total_assessments"], stats["total_applications"],
            stats["selected_count"], stats["placement_rate"], stats["highest_package"], stats["avg_package"],
            stats["ongoing_drives"]) == (1, 2, 3, 4, 1, 25.0, 24.5, 18.25, 1)
    assert (stats["total_experiences"], stats["pending_experiences"]) == (1, 0)  # public: approved only
    assert {(o["outcome"], o["count"]) for o in body["outcome_distribution"]} == \
        {("SELECTED", 1), ("REJECTED", 1), ("WITHDRAWN", 1), ("IN_PROGRESS", 1)}
    assert {(d["difficulty"], d["count"]) for d in body["difficulty_distribution"]} == \
        {("HARD", 1), ("MEDIUM", 1), ("NOT SPECIFIED", 1)}
    assert [(p["role"], p["package"]) for p in body["top_packages"]] == [("SDE", 24.5), ("Analyst", 12.0)]
    assert [d["drive_status"] for d in body["recent_drives"]] == ["COMPLETED", "ONGOING"]
    assert body["drives_by_year"] == [{"year": "2025", "drive_count": 1, "avg_package": 12.0, "max_package": 12.0},
                                      {"year": "2026", "drive_count": 1, "avg_package": 24.5, "max_package": 24.5}]
    assert {"companies", "years", "industries"} == set(body["filter_options"])
    no_personal_data(r)


def test_dashboard_admin_also_counts_pending(client, world):
    """Her rule: an admin (real token) sees all experiences and how many wait for moderation."""
    headers = {"Authorization": "Bearer " + p1_auth.create_auth_token(1)}
    stats = client.get("/api/dashboard", params={"company_id": world["company_id"]}, headers=headers).json()["stats"]
    assert (stats["total_experiences"], stats["pending_experiences"]) == (2, 1)
    student = {"Authorization": "Bearer " + p1_auth.create_auth_token(3)}
    assert client.get("/api/dashboard", params={"company_id": world["company_id"]}, headers=student).json()["stats"][
        "total_experiences"] == 1


def test_dashboard_status_filter(client, world):
    stats = client.get("/api/dashboard", params={"company_id": world["company_id"], "status": "ONGOING"}).json()["stats"]
    assert stats["total_drives"] == 1


# --- /api/analytics --------------------------------------------------------------------------------------------------

def test_analytics(client, world):
    r = client.get("/api/analytics", params={"company_id": world["company_id"]})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"industries", "top_topics", "platforms", "status_counts", "outcome_counts",
                         "package_by_industry", "branch_stats", "yearly_trends"}
    assert body["industries"] == [{"industry": world["industry"], "count": 1}]
    assert {(t["topic_name"], t["frequency"]) for t in body["top_topics"]} == {("DSA", 2), ("Aptitude", 1), ("DBMS", 1)}
    assert {(p["platform"], p["count"]) for p in body["platforms"]} == \
        {("HackerRank", 1), ("In-person", 1), ("Custom / Other", 1)}
    assert {(s["drive_status"], s["count"]) for s in body["status_counts"]} == {("COMPLETED", 1), ("ONGOING", 1)}
    assert {(o["outcome"], o["count"]) for o in body["outcome_counts"]} == \
        {("SELECTED", 1), ("REJECTED", 1), ("WITHDRAWN", 1), ("IN_PROGRESS", 1)}
    assert body["package_by_industry"] == [{"industry": world["industry"], "avg_package": 18.25, "max_package": 24.5,
                                            "drive_count": 2}]
    assert body["branch_stats"] == [{"branch": "CSE", "total_applications": 4, "selected_count": 1}]  # counts, no names
    assert [y["year"] for y in body["yearly_trends"]] == ["2025", "2026"]
    no_personal_data(r)


def test_analytics_topics_are_the_same_labels_as_person2(client, world):
    """D.3: her topic chart counts the same assessment_topics (the 8 NLP labels) as /api/assessments/topic-counts."""
    mine = {t["topic_name"]: t["frequency"] for t in
            client.get("/api/analytics", params={"company_id": world["company_id"]}).json()["top_topics"]}
    theirs = client.get("/api/assessments/topic-counts", params={"company_id": world["company_id"]}).json()
    assessment_counts = {t["topic"]: t["assessment_count"] for t in theirs["topics"] if t["assessment_count"]}
    assert mine == assessment_counts


# --- /api/company-intel (her news feed; the internet part is replaced in the tests) ----------------------------------

def test_company_intel(client, world, monkeypatch):
    asked = []
    monkeypatch.setattr(company_intel, "search_recent_company_intel",
                        lambda name, days: asked.append((name, days)) or {"articles": []})
    r = client.get("/api/company-intel", params={"company": world["name"], "days": "500"})
    assert r.status_code == 200
    body = r.json()
    assert asked == [(world["name"], 180)]  # days limited to 7..180, as before
    [row] = body["institutional_verified"]
    assert (row["name"], row["total_drives"], row["highest_package"], row["total_assessments"], row["total_experiences"]) == \
        (world["name"], 2, 24.5, 3, 1)
    assert body["online_unverified"] == {"articles": []}
    assert client.get("/api/company-intel").status_code == 400
    no_personal_data(r)


# --- /api/admin/companies, /api/admin/drives (admin only; the 401/403 cases are in test_auth.py) --------------------

def test_admin_create_company_and_drive(client, world):
    name = f"P1Test new {world['tag']}"
    r = client.post("/api/admin/companies", headers=ADMIN, json={"name": name, "industry": "Software",
                                                                 "company_website": "https://example.com"})
    assert r.status_code == 201 and r.json()["name"] == name
    cid = r.json()["company_id"]
    try:
        assert client.post("/api/admin/companies", headers=ADMIN, json={"name": name.upper()}).status_code == 409
        body = {"company_id": cid, "role": "SDE", "year": 2026, "package": 18.5, "campus": "RVCE", "drive_status": "UPCOMING"}
        r = client.post("/api/admin/drives", headers=ADMIN, json=body)
        assert r.status_code == 201
        with get_engine().connect() as conn:
            row = conn.execute(text("SELECT package_lpa, campus, drive_status FROM placement_drives WHERE drive_id = :d"),
                               {"d": r.json()["drive_id"]}).one()
        assert (float(row.package_lpa), row.campus, row.drive_status) == (18.5, "on-campus", "upcoming")
        # the UNIQUE (company_id, year, role) constraint: the same drive twice
        assert client.post("/api/admin/drives", headers=ADMIN, json=body).status_code == 409
    finally:
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM placement_drives WHERE company_id = :c"), {"c": cid})
            conn.execute(text("DELETE FROM companies WHERE company_id = :c"), {"c": cid})


@pytest.mark.parametrize("change, status", [
    ({"drive_status": "CANCELLED"}, 400),      # not in the merged schema
    ({"campus": "Bangalore"}, 400),
    ({"year": 1999}, 400),
    ({"package": -1}, 400),
    ({"package": 1000}, 400),                  # DECIMAL(5,2)
    ({"role": "x" * 101}, 400),
    ({"company_id": 999999999}, 404),
    ({"campus": "virtual", "drive_status": "completed", "drive_date": "2025-07-01"}, 201),
])
def test_admin_create_drive_checks(client, world, change, status):
    body = {"company_id": world["company_id"], "role": f"Role {uuid.uuid4().hex[:6]}", "year": 2027, **change}
    assert client.post("/api/admin/drives", headers=ADMIN, json=body).status_code == status


def test_admin_create_drive_accepts_empty_optional_boxes(client, world):
    """Step E2 bug: her form sends "" for an empty Package box (a number input) -> it was 422. Empty means NULL."""
    body = {"company_id": world["company_id"], "role": f"Role {uuid.uuid4().hex[:6]}", "year": "2027",
            "package": "", "eligibility_criteria": "  ", "drive_date": "", "campus": "RVCE", "drive_status": "UPCOMING"}
    r = client.post("/api/admin/drives", headers=ADMIN, json=body)
    assert r.status_code == 201, r.text
    with get_engine().connect() as conn:
        row = conn.execute(text("SELECT package_lpa, eligibility_criteria, drive_date FROM placement_drives "
                                "WHERE drive_id = :d"), {"d": r.json()["drive_id"]}).one()
    assert tuple(row) == (None, None, None)
    # a box that is filled but wrong is still refused, with FastAPI's message
    r = client.post("/api/admin/drives", headers=ADMIN, json={**body, "role": "Other", "package": "abc"})
    assert r.status_code == 422 and r.json()["detail"][0]["loc"][-1] == "package"


def test_admin_create_company_accepts_empty_optional_boxes(client):
    name = f"P1Test empty {uuid.uuid4().hex[:8]}"
    r = client.post("/api/admin/companies", headers=ADMIN,
                    json={"name": name, "industry": "", "company_website": "", "description": " "})
    try:
        assert r.status_code == 201, r.text
        with get_engine().connect() as conn:
            row = conn.execute(text("SELECT industry, company_website, description FROM companies WHERE name = :n"),
                               {"n": name}).one()
        assert tuple(row) == (None, None, None)
    finally:
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM companies WHERE name = :n"), {"n": name})


@pytest.mark.parametrize("body", [
    {"name": "x" * 101},
    {"name": "Fine name", "company_website": "javascript:alert(1)"},
    {"name": "   "},
])
def test_admin_create_company_checks(client, body):
    assert client.post("/api/admin/companies", headers=ADMIN, json=body).status_code == 400


def test_admin_endpoints_refuse_students(client):
    assert client.post("/api/admin/companies", headers=STUDENT, json={"name": "x"}).status_code == 403


def test_admin_create_drive_with_the_real_form_body(client, world):
    """Step H: the exact body her Add Placement Drive form sends with an empty Package (recorded by
    frontend/src/pages/AdminPanel.test.jsx). Only the company is swapped for this test's own."""
    shape = json.loads((Path(__file__).parent / "data" / "admin_drive_form_empty_package.json").read_text(encoding="utf-8"))
    body = {**shape, "company_id": str(world["company_id"]), "role": f"Role {uuid.uuid4().hex[:6]}"}
    r = client.post("/api/admin/drives", headers=ADMIN, json=body)
    assert r.status_code == 201, r.text
    with get_engine().connect() as conn:
        row = conn.execute(text("SELECT package_lpa, eligibility_criteria, campus, drive_status FROM placement_drives "
                                "WHERE drive_id = :d"), {"d": r.json()["drive_id"]}).one()
    assert tuple(row) == (None, None, "on-campus", "upcoming")
