"""API tests for submitting and listing experiences (shared setup is in conftest.py)."""
from datetime import date, datetime, timedelta, timezone

from conftest import ADMIN, ALUMNI, STUDENT, needs_databases, query

from backend.database.mongo import get_experiences_collection
from backend.routes import experiences as experiences_module

pytestmark = needs_databases


def listed_ids(client, q=""):
    return [i["experience_id"] for i in client.get("/api/experiences" + q).json()["items"]]


def count_rows():
    return (
        query("SELECT COUNT(*) FROM student_experiences")[0][0],
        query("SELECT COUNT(*) FROM sources")[0][0],
    )


# --- submit -------------------------------------------------------------------

def test_submit_returns_201_pending_redacted_and_saved_in_both_dbs(submit):
    r = submit("Priya Nair asked about SQL joins. Mail me at me@example.com")
    assert r.status_code == 201
    body = r.json()
    assert body["moderation_status"] == "pending"
    assert "me@example.com" not in body["text"] and "[EMAIL REDACTED]" in body["text"]
    assert "DBMS" in body["topics"]

    eid = body["experience_id"]
    doc = get_experiences_collection().find_one({"experience_id": eid})
    assert doc["text"] == body["text"]  # Mongo holds only the cleaned text
    row = query(
        "SELECT moderation_status, student_id FROM student_experiences WHERE experience_id = :id", id=eid
    )[0]
    assert row.moderation_status == "pending"
    assert row.student_id == 1  # taken from the logged-in user, not the request body


VALID = {"drive_id": 1, "round_name": "R1", "experience_date": "2025-08-19", "experience_text": "SQL joins"}


def test_submit_unknown_drive_is_400(client):
    r = client.post("/api/experiences", headers=ALUMNI, json={**VALID, "drive_id": 999999})
    assert r.status_code == 400


def test_submit_bad_body_is_422(client):
    # each case breaks exactly ONE field of an otherwise valid body
    without_text = {k: v for k, v in VALID.items() if k != "experience_text"}
    without_date = {k: v for k, v in VALID.items() if k != "experience_date"}
    assert client.post("/api/experiences", headers=ALUMNI, json=without_text).status_code == 422
    assert client.post("/api/experiences", headers=ALUMNI, json={**VALID, "experience_text": "   "}).status_code == 422
    assert client.post("/api/experiences", headers=ALUMNI, json=without_date).status_code == 422
    assert client.post("/api/experiences", headers=ALUMNI, json={**VALID, "experience_date": "19-08-2025"}).status_code == 422


# --- roles --------------------------------------------------------------------

def test_roles(client, submit, approve):
    assert client.post("/api/experiences", json={}).status_code == 401  # not logged in
    assert submit(headers=STUDENT).status_code == 403  # current students can't post
    eid = submit().json()["experience_id"]
    assert approve(eid, headers=ALUMNI).status_code == 403  # only admin moderates


def test_debug_auth_off_blocks_everyone(submit, monkeypatch):
    monkeypatch.setenv("DEBUG_AUTH", "0")
    assert submit(headers=ADMIN).status_code == 401


# --- moderation + public list -------------------------------------------------

def test_only_approved_are_listed_with_anonymous_label(client, submit, approve):
    eid = submit().json()["experience_id"]
    assert eid not in listed_ids(client)

    r = approve(eid)
    assert r.status_code == 200 and r.json()["moderation_status"] == "approved"

    item = next(i for i in client.get("/api/experiences").json()["items"] if i["experience_id"] == eid)
    assert item["contributor"] == "ISE student, 2026 batch"
    assert item["source_verification"] == "unverified"
    assert "student_id" not in item


def test_rejected_is_not_listed(client, submit, approve):
    eid = submit().json()["experience_id"]
    approve(eid, "rejected")
    assert eid not in listed_ids(client)


def test_filters_by_topic_and_drive(client, submit, approve):
    eid = submit("They asked about deadlock and paging in operating systems.").json()["experience_id"]
    approve(eid)
    assert eid in listed_ids(client, "?topic=Operating Systems&drive_id=1")
    assert eid not in listed_ids(client, "?topic=HR")
    assert client.get("/api/experiences?topic=Cooking").status_code == 422


def test_status_change_only_from_pending(submit, approve, client):
    eid = submit().json()["experience_id"]
    assert approve(eid).status_code == 200
    assert approve(eid, "rejected").status_code == 409
    assert approve(999999).status_code == 404
    assert approve(eid, "pending").status_code == 422


# --- the two-database rollback ------------------------------------------------

class BrokenMongo:
    """Stands in for the Mongo collection and fails on insert, like a dropped connection."""

    def insert_one(self, doc):
        raise ConnectionError("simulated MongoDB failure")


def test_mongo_failure_rolls_back_mysql(submit, monkeypatch):
    before = count_rows()
    monkeypatch.setattr(experiences_module, "get_experiences_collection", lambda: BrokenMongo())

    r = submit()

    assert r.status_code == 503
    assert count_rows() == before  # no student_experiences or sources row left behind


# --- experience_date can't be in the future -----------------------------------

def test_future_experience_date_is_422_and_stores_nothing(client):
    tomorrow = experiences_module.today_in_india() + timedelta(days=1)
    before = count_rows()
    r = client.post("/api/experiences", headers=ALUMNI, json={**VALID, "experience_date": tomorrow.isoformat()})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "experience_date"]
    assert "future" in r.json()["detail"][0]["msg"]
    assert count_rows() == before


def test_today_is_accepted(client, created):
    today = experiences_module.today_in_india().isoformat()
    r = client.post("/api/experiences", headers=ALUMNI, json={**VALID, "experience_date": today})
    assert r.status_code == 201
    created.append(r.json()["experience_id"])


def test_today_means_today_in_india_not_utc():
    # 20:00 UTC on 30 Nov is already 01:30 on 1 Dec in India (Render's clock is UTC)
    assert experiences_module.today_in_india(datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)) == date(2026, 12, 1)


# --- round_name is stored as typed, unless it holds personal details -----------

def test_round_name_is_stored_correctly(client, created):
    for typed, stored in [
        ("Queue test", "Queue test"), ("Technical 1", "Technical 1"), ("HR round", "HR round"),
        ("Group Discussion", "Group Discussion"), ("Round with Rahul", "Round with [NAME REDACTED]"),
    ]:
        r = client.post("/api/experiences", headers=ALUMNI, json={**VALID, "round_name": typed})
        assert r.status_code == 201
        eid = r.json()["experience_id"]
        created.append(eid)
        row = query("SELECT round_name FROM student_experiences WHERE experience_id = :id", id=eid)[0]
        assert row.round_name == r.json()["round_name"] == stored


def test_round_name_that_grows_past_the_column_is_422_not_a_server_error(client):
    before = count_rows()  # VARCHAR(100): a name at the end makes the redacted text longer than 100
    r = client.post("/api/experiences", headers=ALUMNI, json={**VALID, "round_name": "x" * 90 + " Rahul"})
    assert r.status_code == 422
    assert count_rows() == before
