"""
Step 10c: the public list filtered by company, and the companies for its dropdown.
Uses two throwaway companies; everything is deleted afterwards.
"""
import re
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

from conftest import ADMIN, ALUMNI, needs_databases, query

from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine
from backend.nlp.tagger import TOPIC_KEYWORDS

pytestmark = needs_databases


@pytest.fixture
def world(client):
    """
    A: drives 2026 and 2025 -> one approved SQL post each, one pending post
    B: one drive            -> one rejected post only
    """
    tag = uuid.uuid4().hex[:8]
    companies, drives, made = {}, {}, []
    with get_engine().begin() as c:
        for key, years in (("A", (2026, 2025)), ("B", (2026,))):
            companies[key] = c.execute(text("INSERT INTO companies (name) VALUES (:n)"), {"n": f"{key} Co {tag}"}).lastrowid
            for y in years:
                drives[key, y] = c.execute(
                    text("INSERT INTO placement_drives (company_id, year, role) VALUES (:c, :y, 'SDE')"),
                    {"c": companies[key], "y": y},
                ).lastrowid

    def add(key, year, words, status=None):
        r = client.post("/api/experiences", headers=ALUMNI, json={
            "drive_id": drives[key, year], "round_name": "Technical 1",
            "experience_date": "2025-08-19", "experience_text": words})
        assert r.status_code == 201
        eid = r.json()["experience_id"]
        made.append(eid)
        if status:
            assert client.patch(f"/api/experiences/{eid}/status", headers=ADMIN, json={"status": status}).status_code == 200
        return eid

    try:
        yield {
            "companies": companies, "drives": drives, "tag": tag,
            "a26": add("A", 2026, "They asked SQL joins.", "approved"),
            "a25": add("A", 2025, "They asked deadlock and SQL.", "approved"),
            "pending": add("A", 2026, "They asked SQL indexing."),
            "rejected": add("B", 2026, "They asked SQL.", "rejected"),
        }
    finally:
        with get_engine().begin() as c:
            for eid in made:
                sid = c.execute(text("SELECT source_id FROM student_experiences WHERE experience_id = :e"), {"e": eid}).scalar()
                c.execute(text("DELETE FROM moderation_log WHERE experience_id = :e"), {"e": eid})
                c.execute(text("DELETE FROM student_experiences WHERE experience_id = :e"), {"e": eid})
                c.execute(text("DELETE FROM sources WHERE source_id = :s"), {"s": sid})
            for d in drives.values():
                c.execute(text("DELETE FROM placement_drives WHERE drive_id = :d"), {"d": d})
            for k in companies.values():
                c.execute(text("DELETE FROM companies WHERE company_id = :k"), {"k": k})
        get_experiences_collection().delete_many({"experience_id": {"$in": made}})


def listed(client, **params):
    r = client.get("/api/experiences", params=params)
    assert r.status_code == 200, r.text
    return {i["experience_id"] for i in r.json()["items"]}


# --- company filter -----------------------------------------------------------

def test_company_filter_covers_all_its_drives_and_only_approved(client, world):
    assert listed(client, company_id=world["companies"]["A"]) == {world["a26"], world["a25"]}
    assert listed(client, company_id=world["companies"]["B"]) == set()  # only a rejected post


def test_company_combines_with_topic_and_drive(client, world):
    a = world["companies"]["A"]
    assert listed(client, company_id=a, topic="Operating Systems") == {world["a25"]}
    assert listed(client, company_id=a, drive_id=world["drives"]["A", 2026]) == {world["a26"]}
    assert listed(client, company_id=world["companies"]["B"], drive_id=world["drives"]["A", 2026]) == set()


def test_bad_or_unknown_company(client):
    assert client.get("/api/experiences?company_id=0").status_code == 422
    assert client.get("/api/experiences?company_id=1 OR 1=1").status_code == 422
    assert listed(client, company_id=999999999) == set()


# --- companies for the dropdown -----------------------------------------------

def test_companies_lists_only_those_with_approved_posts(client, world):
    r = client.get("/api/experiences/companies")  # public: no login
    assert r.status_code == 200
    mine = [c for c in r.json()["items"] if c["company_name"].endswith(world["tag"])]
    assert mine == [{"company_id": world["companies"]["A"], "company_name": f"A Co {world['tag']}", "approved_count": 2}]
    names = [c["company_name"] for c in r.json()["items"]]
    assert names == sorted(names, key=str.lower)


def test_companies_is_the_exact_opposite_of_the_fallback_procedure(client, world):
    # every company is in exactly one of the two lists
    with get_engine().connect() as conn:
        fallback = {r.company_id for r in conn.execute(text("CALL sp_fallback_companies()")).all()}
    with_posts = {c["company_id"] for c in client.get("/api/experiences/companies").json()["items"]}
    everyone = {r.company_id for r in query("SELECT company_id FROM companies")}
    assert not fallback & with_posts and fallback | with_posts == everyone


# --- privacy and labels -------------------------------------------------------

def test_public_items_have_exactly_these_fields(client, world):
    # an allow-list: a new field (e.g. student_id, a name) must be a deliberate decision
    item = client.get("/api/experiences", params={"company_id": world["companies"]["A"]}).json()["items"][0]
    assert set(item) == {
        "experience_id", "drive_id", "company_name", "year", "role", "round_name", "experience_date",
        "contributor", "source_type", "source_verification", "input_mode", "text", "topics", "question_types", "created_at",
        "questions", "difficulty",
    }
    assert item["contributor"] == "ISE student, 2026 batch"


def test_frontend_topic_list_matches_the_tagger():
    js = Path(__file__).parents[2] / "frontend" / "src" / "p2" / "topics.js"  # merged repo: Person 2's pages are in src/p2
    assert re.findall(r'"([^"]+)"', js.read_text(encoding="utf-8")) == list(TOPIC_KEYWORDS)
