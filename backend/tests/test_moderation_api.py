"""
Step 6: moderation queue, the audit trigger, and the approval transaction.
Shared setup (client, submit, approve, cleanup) is in conftest.py.
"""
from sqlalchemy import text

from conftest import ADMIN, ALUMNI, needs_databases, query

from backend.database.mysql import get_engine

pytestmark = needs_databases


def log_rows(eid):
    return query(
        "SELECT old_status, new_status, changed_by FROM moderation_log WHERE experience_id = :id ORDER BY log_id",
        id=eid,
    )


def status_of(eid):
    return query("SELECT moderation_status FROM student_experiences WHERE experience_id = :id", id=eid)[0][0]


# --- audit trigger ------------------------------------------------------------

def test_approve_writes_one_audit_row_with_the_admin(submit, approve):
    eid = submit().json()["experience_id"]
    assert log_rows(eid) == []  # nothing logged while pending

    approve(eid)

    assert [tuple(r) for r in log_rows(eid)] == [("pending", "approved", 1)]
    row = query(
        "SELECT moderated_by, moderated_at FROM student_experiences WHERE experience_id = :id", id=eid
    )[0]
    assert row.moderated_by == 1 and row.moderated_at is not None


def test_reject_is_logged_too(submit, approve):
    eid = submit().json()["experience_id"]
    approve(eid, "rejected")
    assert [tuple(r) for r in log_rows(eid)] == [("pending", "rejected", 1)]


def test_refused_change_writes_no_audit_row(submit, approve):
    eid = submit().json()["experience_id"]
    approve(eid)
    assert approve(eid, "rejected").status_code == 409
    assert len(log_rows(eid)) == 1  # still only the first change


def test_trigger_also_logs_changes_made_outside_the_api(submit):
    # This is why the log is a trigger and not Python code: a direct SQL update
    # (Workbench, a script) is still recorded.
    eid = submit().json()["experience_id"]
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE student_experiences SET moderation_status = 'approved' WHERE experience_id = :id"),
            {"id": eid},
        )
    assert [tuple(r) for r in log_rows(eid)] == [("pending", "approved", None)]


def test_update_without_status_change_is_not_logged(submit):
    eid = submit().json()["experience_id"]
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE student_experiences SET round_name = 'Technical 2' WHERE experience_id = :id"),
            {"id": eid},
        )
    assert log_rows(eid) == []


# --- approval transaction -----------------------------------------------------

def test_status_change_and_audit_row_roll_back_together(submit):
    eid = submit().json()["experience_id"]
    with get_engine().connect() as conn:
        trans = conn.begin()
        conn.execute(
            text(
                "UPDATE student_experiences SET moderation_status = 'approved', moderated_by = 1 "
                "WHERE experience_id = :id"
            ),
            {"id": eid},
        )
        inside = conn.execute(
            text("SELECT COUNT(*) FROM moderation_log WHERE experience_id = :id"), {"id": eid}
        ).scalar()
        trans.rollback()

    assert inside == 1  # the trigger wrote its row inside the transaction...
    assert log_rows(eid) == []  # ...and the rollback removed it with the status change
    assert status_of(eid) == "pending"


def test_unknown_admin_changes_nothing(submit, approve):
    eid = submit().json()["experience_id"]
    r = approve(eid, headers={"X-Debug-Role": "admin", "X-Debug-User": "999999"})
    assert r.status_code == 401
    assert status_of(eid) == "pending" and log_rows(eid) == []


# --- queue and history endpoints ----------------------------------------------

def test_queue_lists_pending_oldest_first_and_drops_decided(client, submit, approve):
    first = submit().json()["experience_id"]
    second = submit().json()["experience_id"]

    queue = [i["experience_id"] for i in client.get("/api/experiences/pending", headers=ADMIN).json()["items"]]
    assert queue.index(first) < queue.index(second)  # first in, first out

    approve(first)
    queue = [i["experience_id"] for i in client.get("/api/experiences/pending", headers=ADMIN).json()["items"]]
    assert first not in queue and second in queue


def test_queue_item_shows_source_for_judging(client, submit):
    eid = submit().json()["experience_id"]
    item = next(
        i for i in client.get("/api/experiences/pending", headers=ADMIN).json()["items"]
        if i["experience_id"] == eid
    )
    assert item["source_type"] == "student" and item["source_verification"] == "unverified"
    assert item["text"] and "topics" in item


def test_queue_flags_possible_names_but_not_companies(client, submit):
    # the company of drive 1, whatever the seed calls it (dev stubs: "Example Tech"; merged seed: the same)
    company = query("SELECT c.name FROM companies c JOIN placement_drives d USING (company_id) WHERE d.drive_id = 1")[0][0]
    eid = submit(f"Zubin from {company} asked me about SQL joins.").json()["experience_id"]
    item = next(
        i for i in client.get("/api/experiences/pending", headers=ADMIN).json()["items"]
        if i["experience_id"] == eid
    )
    assert "possible_names" in item
    # whichever way the tagger handled "Zubin" (unlisted), it is either redacted or flagged
    assert ("Zubin" not in item["text"]) or ("Zubin" in item["possible_names"])
    assert not set(company.split()) & set(item["possible_names"])


def test_company_in_the_companies_table_is_not_flagged(client, submit):
    """Step E2: "Microsoft" was flagged as a possible name because it was not in the companies table. A company that
    IS in the table is never flagged; a real-looking name next to it still is."""
    def flags():
        items = client.get("/api/experiences/pending?limit=100", headers=ADMIN).json()["items"]
        return next(i for i in items if i["experience_id"] == eid)["possible_names"]

    eid = submit("Zubin from Microsoft asked me about SQL joins.").json()["experience_id"]
    with get_engine().begin() as conn:
        existed = conn.execute(text("SELECT COUNT(*) FROM companies WHERE name = 'Microsoft'")).scalar()
        if not existed:
            assert "Microsoft" in flags()  # not a known company yet: flagged, the moderator checks it
            conn.execute(text("INSERT INTO companies (name) VALUES ('Microsoft')"))
    try:
        assert "Microsoft" not in flags()
        assert "Zubin" in flags()
    finally:
        if not existed:
            with get_engine().begin() as conn:
                conn.execute(text("DELETE FROM companies WHERE name = 'Microsoft'"))


def test_queue_and_history_are_admin_only(client, submit):
    eid = submit().json()["experience_id"]
    assert client.get("/api/experiences/pending").status_code == 401
    assert client.get("/api/experiences/pending", headers=ALUMNI).status_code == 403
    assert client.get(f"/api/experiences/{eid}/history", headers=ALUMNI).status_code == 403


def test_history_endpoint_shows_the_trigger_rows(client, submit, approve):
    eid = submit().json()["experience_id"]
    approve(eid, "rejected")
    body = client.get(f"/api/experiences/{eid}/history", headers=ADMIN).json()
    assert body["moderation_status"] == "rejected"
    assert [(h["old_status"], h["new_status"], h["changed_by"]) for h in body["history"]] == [
        ("pending", "rejected", 1)
    ]
    assert client.get("/api/experiences/999999/history", headers=ADMIN).status_code == 404


def test_problem_titles_are_not_flagged_as_names_but_question_sentences_are(client, created):
    r = client.post("/api/experiences", headers=ALUMNI, json={
        "drive_id": 1, "round_name": "Technical 1", "experience_date": "2025-08-19", "experience_text": "I solved two problems.",
        "questions": ["Making The Largest Island", "Number of Paths with Sum", "Kth Smallest Element Wadia", "Zubin asked paging"]})
    eid = r.json()["experience_id"]
    created.append(eid)
    item = next(i for i in client.get("/api/experiences/pending?limit=100", headers=ADMIN).json()["items"] if i["experience_id"] == eid)
    assert item["possible_names"] == ["Zubin"]
