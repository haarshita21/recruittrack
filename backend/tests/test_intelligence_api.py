"""
Step 11: external posts. Real local databases; Groq is faked (conftest.py blocks the real one).
Each test has its own throwaway company, so it doesn't depend on which companies have experiences.
"""
import json
import uuid

import httpx
import pytest
from sqlalchemy import text

from conftest import ADMIN, ALUMNI, STUDENT, needs_databases, query

from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine
from backend.nlp.tagger import redact_personal_information
from backend.routes import experiences as experiences_module
from backend.services import structure

pytestmark = needs_databases

POST = "Zara (9876543210) asked about SQL joins and process scheduling. Mail me at zara.k@mail.com"


@pytest.fixture
def company():
    name = "External Co " + uuid.uuid4().hex[:8]
    with get_engine().begin() as c:
        cid = c.execute(text("INSERT INTO companies (name) VALUES (:n)"), {"n": name}).lastrowid
        dids = [c.execute(text("INSERT INTO placement_drives (company_id, year, role) VALUES (:c, :y, 'SDE')"),
                          {"c": cid, "y": y}).lastrowid for y in (2025, 2026)]
    info = {"id": cid, "name": name, "drives": dids, "url": f"https://www.reddit.com/r/x/comments/{uuid.uuid4().hex}/post"}
    yield info
    eids = [r[0] for d in dids for r in query("SELECT experience_id FROM student_experiences WHERE drive_id = :d", d=d)]
    get_experiences_collection().delete_many({"experience_id": {"$in": eids}})
    with get_engine().begin() as c:
        sids = set()
        for e in eids:
            sids.add(c.execute(text("SELECT source_id FROM student_experiences WHERE experience_id = :e"), {"e": e}).scalar())
            c.execute(text("DELETE FROM moderation_log WHERE experience_id = :e"), {"e": e})
            c.execute(text("DELETE FROM student_experiences WHERE experience_id = :e"), {"e": e})
        for s in sids:
            c.execute(text("DELETE FROM sources WHERE source_id = :s"), {"s": s})
        c.execute(text("DELETE FROM placement_drives WHERE company_id = :c"), {"c": cid})
        c.execute(text("DELETE FROM companies WHERE company_id = :c"), {"c": cid})


@pytest.fixture
def add(client, company):
    def _add(headers=ADMIN, **change):
        body = {"drive_id": company["drives"][1], "source_url": company["url"], "round_name": "Technical 1",
                "experience_date": "2025-08-19", "experience_text": POST, **change}
        return client.post("/api/intelligence", headers=headers, json={k: v for k, v in body.items() if v is not None})
    return _add


def totals():
    return (*(query(f"SELECT COUNT(*) FROM {t}")[0][0] for t in ("sources", "student_experiences")),
            get_experiences_collection().count_documents({}))


def listed(client):
    return {i["company_id"]: i for i in client.get("/api/intelligence/companies", headers=ADMIN).json()["items"]}


def public(client, company):
    return client.get("/api/experiences", params={"company_id": company["id"]}).json()["items"]


# --- who and which company ------------------------------------------------------

@pytest.mark.parametrize("headers, status", [({}, 401), (STUDENT, 403), (ALUMNI, 403)])
def test_admin_only(client, add, headers, status):
    before = totals()
    assert client.get("/api/intelligence/companies", headers=headers).status_code == status
    assert add(headers=headers).status_code == status
    assert totals() == before


def test_the_list_is_exactly_the_stored_procedure(client, company):
    found = listed(client)
    with get_engine().connect() as c:
        rows = c.execute(text("CALL sp_fallback_companies()")).all()
    assert {k: v["company_name"] for k, v in found.items()} == {r.company_id: r.company for r in rows}
    assert found[company["id"]]["drives"] == [
        {"drive_id": company["drives"][1], "year": 2026, "role": "SDE"}, {"drive_id": company["drives"][0], "year": 2025, "role": "SDE"}]


def test_a_company_leaves_the_list_when_a_post_is_approved(client, company, add, approve):
    first = add().json()["experience_id"]
    assert company["id"] in listed(client)  # pending doesn't count
    assert approve(first).status_code == 200
    assert company["id"] not in listed(client)
    before = totals()
    r = add(round_name="HR round")  # e.g. from a page opened earlier
    assert r.status_code == 409 and "already has approved" in r.json()["detail"]
    assert totals() == before


def test_unknown_drive(add):
    before = totals()
    assert add(drive_id=99999999).status_code == 400
    assert totals() == before


# --- what is stored -------------------------------------------------------------

def test_stored_as_external_unverified_pending_without_a_student(company, add):
    r = add(questions=["Zara: explain joins"], difficulty="hard")
    assert r.status_code == 201 and r.json()["source_verification"] == "unverified"
    eid = r.json()["experience_id"]
    row = query("""SELECT e.student_id, e.moderation_status, e.moderated_by, s.source_type, s.source_url, s.verification_status
                   FROM student_experiences e JOIN sources s USING (source_id) WHERE experience_id = :e""", e=eid)[0]
    assert tuple(row) == (None, "pending", None, "external", company["url"], "unverified")
    doc = get_experiences_collection().find_one({"experience_id": eid})
    assert doc["input_mode"] == "text" and {"DBMS", "Operating Systems"} <= set(doc["topics"])
    assert doc["difficulty"] == "hard" and len(doc["questions"]) == 1


def test_only_redacted_text_is_stored_anywhere(add):
    post = POST + " Also see linkedin.com/in/zara-k and ask u/zara_codes or https://x.com/zara"
    eid = add(experience_text=post, questions=["Call 9876543210"], round_name="Round with Mr. Sharma").json()["experience_id"]
    doc = json.dumps(get_experiences_collection().find_one({"experience_id": eid}, {"_id": 0}), default=str)
    for private in ("9876543210", "zara.k@mail.com", "zara-k", "zara_codes", "x.com"):
        assert private not in doc, private
    assert "Sharma" not in query("SELECT round_name FROM student_experiences WHERE experience_id = :e", e=eid)[0][0]


def test_student_id_is_null_even_if_the_admin_has_one(add):
    # user 2 is linked to student 1; sent as admin, the post must still not be attributed to that student
    eid = add(headers={"X-Debug-Role": "admin", "X-Debug-User": "2"}).json()["experience_id"]
    assert query("SELECT student_id FROM student_experiences WHERE experience_id = :e", e=eid)[0][0] is None


def test_mongo_failure_rolls_everything_back(add, monkeypatch):
    class Broken:
        def insert_one(self, doc):
            raise RuntimeError("down")
    before = totals()
    monkeypatch.setattr(experiences_module, "get_experiences_collection", lambda: Broken())
    assert add().status_code == 503
    monkeypatch.undo()
    assert totals() == before


# --- one source, many experiences -----------------------------------------------

def test_the_same_post_keeps_one_source(company, add):
    a = add().json()["experience_id"]
    b = add(round_name="HR round", source_url=company["url"] + "?utm_source=share#comment").json()["experience_id"]
    c = add(drive_id=company["drives"][0]).json()["experience_id"]
    assert len({query("SELECT source_id FROM student_experiences WHERE experience_id = :e", e=e)[0][0] for e in (a, b, c)}) == 1


def test_upper_and_lower_case_urls_are_different_posts(company, add):
    a = add(source_url=company["url"] + "/AbC").json()["experience_id"]
    b = add(source_url=company["url"] + "/abc").json()["experience_id"]
    assert len({query("SELECT source_id FROM student_experiences WHERE experience_id = :e", e=e)[0][0] for e in (a, b)}) == 2


def test_the_same_post_twice_is_refused_until_the_first_is_rejected(add, approve):
    first = add().json()["experience_id"]
    before = totals()
    r = add(round_name="technical 1")
    assert r.status_code == 409 and f"#{first}" in r.json()["detail"]
    assert totals() == before
    approve(first, status="rejected")
    assert add().status_code == 201


def test_a_source_marked_as_not_trusted_is_refused(client, add):
    eid = add().json()["experience_id"]
    sid = query("SELECT source_id FROM student_experiences WHERE experience_id = :e", e=eid)[0][0]
    client.patch(f"/api/sources/{sid}/verification", headers=ADMIN, json={"verification_status": "rejected"})
    assert add(round_name="HR round").status_code == 409
    client.patch(f"/api/sources/{sid}/verification", headers=ADMIN, json={"verification_status": "verified"})
    assert add(round_name="HR round").json()["source_verification"] == "verified"  # a known source keeps its credibility


# --- input checks ---------------------------------------------------------------

@pytest.mark.parametrize("url", [
    None, "", "reddit.com/r/x", "javascript:alert(1)", "ftp://a.com/x", "http://", "https://localhost/x", "https://a b.com/x",
    "https://user:pw@reddit.com/x", "https://reddit.com\\@evil.com/", "https://a.com:99999/x", "https://a.com/‮x",
    "https://a.com/" + "x" * 500, "https://a.com/?q=" + "é" * 200])
def test_bad_urls(add, url):
    before = totals()
    assert add(source_url=url).status_code == 422
    assert totals() == before


@pytest.mark.parametrize("change", [
    {"experience_text": "   "}, {"experience_text": "x" * 10001}, {"round_name": ""}, {"experience_date": "2999-01-01"},
    {"experience_date": None}, {"input_mode": "audio"}, {"drive_id": 0}, {"difficulty": "extreme"}])
def test_bad_fields(add, change):
    before = totals()
    assert add(**change).status_code == 422
    assert totals() == before


def test_the_server_never_opens_the_url(add, monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("tried to open a URL")
    for name in ("get", "request", "stream"):
        monkeypatch.setattr(httpx, name, blocked)
    monkeypatch.setattr("urllib.request.urlopen", blocked)
    assert add().status_code == 201  # httpx.post is blocked by conftest: storing doesn't need Groq either


# --- queue, approval, public pages ----------------------------------------------

def test_the_whole_way_with_the_ai_mocked(client, company, add, approve, monkeypatch):
    sent = []

    def fake(url, **kw):
        sent.append(json.dumps(kw["json"]))
        answer = {"cleaned_text": "They asked about SQL joins and process scheduling.", "company": company["name"],
                  "round_name": "Technical 1", "typical_questions": ["Explain SQL joins"], "difficulty": "medium"}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}]})

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(structure.httpx, "post", fake)
    s = client.post("/api/structure", headers=ADMIN, json={"text": POST}).json()
    assert len(sent) == 1
    for private in ("Zara", "9876543210", "zara.k@mail.com", company["url"]):
        assert private not in sent[0], private

    eid = add(experience_text=s["cleaned_text"], questions=s["questions"], difficulty=s["difficulty"],
              round_name=s["round_name"]).json()["experience_id"]
    assert public(client, company) == []  # nothing public before approval
    item = next(i for i in client.get("/api/experiences/pending?limit=100", headers=ADMIN).json()["items"] if i["experience_id"] == eid)
    assert (item["source_type"], item["source_url"], item["source_verification"], item["contributor"]) == (
        "external", company["url"], "unverified", "External source")

    assert approve(eid).status_code == 200
    (seen,) = public(client, company)
    assert (seen["source_type"], seen["source_verification"], seen["contributor"]) == ("external", "unverified", "External source")
    assert company["url"] not in json.dumps(seen) and "source_url" not in seen
    log = client.get(f"/api/experiences/{eid}/history", headers=ADMIN).json()["history"]
    assert [(h["old_status"], h["new_status"], h["changed_by"]) for h in log] == [("pending", "approved", 1)]


def test_topic_counts_say_how_many_are_external(client, company, add, approve):
    get = lambda: client.get("/api/assessments/topic-counts", params={"company_id": company["id"]}).json()
    eid = add().json()["experience_id"]
    assert (get()["approved_experiences"], get()["external_experiences"]) == (0, 0)
    approve(eid)
    assert (get()["approved_experiences"], get()["external_experiences"]) == (1, 1)


# --- redaction added for pasted web text ----------------------------------------

@pytest.mark.parametrize("raw, hidden", [
    ("See linkedin.com/in/some-one for more", "some-one"), ("Posted on old.reddit.com/user/abc_1 today", "abc_1"),
    ("Thanks to u/placement_guy there", "placement_guy"), ("By /u/code-king!", "code-king")])
def test_links_without_https_and_reddit_users_are_redacted(raw, hidden):
    assert hidden not in redact_personal_information(raw)


@pytest.mark.parametrize("raw", [
    "They asked about CPU/GPU scheduling.", "Explain node.js/express and socket.io/redis.", "I used ASP.NET/C# there.",
    "Find edges u/v in the graph.", "Explain the @Override annotation.", "It was and/or logic."])
def test_technical_text_is_not_redacted(raw):
    assert redact_personal_information(raw) == raw


def test_redacting_again_changes_nothing():
    once = redact_personal_information("u/placement_guy wrote linkedin.com/in/some-one/ yesterday")
    assert redact_personal_information(once) == once
