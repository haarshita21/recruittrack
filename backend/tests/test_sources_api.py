"""
Step 6: sources and their verification status (kept separate from moderation).
Shared setup is in conftest.py.
"""
from conftest import ADMIN, ALUMNI, needs_databases, query

pytestmark = needs_databases


def source_of(eid):
    return query("SELECT source_id FROM student_experiences WHERE experience_id = :id", id=eid)[0][0]


def find_source(client, source_id, q=""):
    items = client.get("/api/sources" + q, headers=ADMIN).json()["items"]
    return next((i for i in items if i["source_id"] == source_id), None)


def set_verification(client, source_id, status, headers=ADMIN):
    return client.patch(
        f"/api/sources/{source_id}/verification", headers=headers, json={"verification_status": status}
    )


def test_list_counts_experiences_and_approved(client, submit, approve):
    eid = submit().json()["experience_id"]
    sid = source_of(eid)

    s = find_source(client, sid)
    assert s["source_type"] == "student" and s["verification_status"] == "unverified"
    assert (s["experience_count"], s["approved_count"]) == (1, 0)

    approve(eid)
    assert find_source(client, sid)["approved_count"] == 1


def test_verification_can_change_and_is_separate_from_moderation(client, submit):
    eid = submit().json()["experience_id"]
    sid = source_of(eid)

    assert set_verification(client, sid, "corroborated").status_code == 200
    assert set_verification(client, sid, "verified").status_code == 200  # can be re-assessed
    assert find_source(client, sid)["verification_status"] == "verified"

    # verifying the source does NOT approve its experience
    assert query("SELECT moderation_status FROM student_experiences WHERE experience_id = :id", id=eid)[0][0] == "pending"


def test_public_list_shows_source_verification(client, submit, approve):
    eid = submit().json()["experience_id"]
    set_verification(client, source_of(eid), "verified")
    approve(eid)
    item = next(i for i in client.get("/api/experiences").json()["items"] if i["experience_id"] == eid)
    assert item["source_verification"] == "verified"


def test_filter_by_verification_status(client, submit):
    sid = source_of(submit().json()["experience_id"])
    set_verification(client, sid, "rejected")
    assert find_source(client, sid, "?verification_status=rejected") is not None
    assert find_source(client, sid, "?verification_status=verified") is None


def test_errors_and_roles(client, submit):
    sid = source_of(submit().json()["experience_id"])
    assert set_verification(client, 999999, "verified").status_code == 404
    assert set_verification(client, sid, "trusted").status_code == 422
    assert set_verification(client, sid, "verified", headers=ALUMNI).status_code == 403
    assert client.get("/api/sources", headers=ALUMNI).status_code == 403
    assert client.get("/api/sources").status_code == 401
