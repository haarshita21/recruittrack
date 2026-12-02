"""
Shared test setup. pytest loads this file automatically; its fixtures are available to
every test file without importing them.

The API tests use the REAL local MySQL and MongoDB (from .env), because the point is to
prove the databases stay consistent. They need sql/schema.sql, sql/person2_tables.sql,
sql/person2_programs.sql and sql/seed_merged.sql loaded (users 1 = admin, 2 = alumni, 3 = student).
The drive the tests submit to is their own: TEST_DRIVE_ID below, a throwaway company + drive made when the tests start
and deleted when they end (Step H: the dev data no longer needs a made-up "Example Tech" that users would see).
Every row a test creates is deleted afterwards.

Login: the API tests say who they are with the X-Debug-Role / X-Debug-User headers. That works ONLY in the tests:
the fixture test_login below replaces the real get_current_user (backend/services/auth.py) by a function that reads
those headers. The app itself never reads them. The real login is tested in test_auth.py, with the override off.
"""
import os

# Before the app is imported: backend/auth.py refuses to start without a SECRET_KEY. A fixed test-only key, so the
# tests never depend on (or sign anything with) the real key from .env.
os.environ.setdefault("SECRET_KEY", "test-only-secret-key-not-used-anywhere-else-0123456789")

import uuid  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi import Header, HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from backend.main import app  # noqa: E402
from backend.services.auth import get_current_user  # noqa: E402
from backend.database.mongo import get_experiences_collection
from backend.database.mysql import get_engine

ALUMNI = {"X-Debug-Role": "alumni", "X-Debug-User": "2"}
STUDENT = {"X-Debug-Role": "student", "X-Debug-User": "3"}
ADMIN = {"X-Debug-Role": "admin", "X-Debug-User": "1"}


def databases_ready():
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1 FROM student_experiences LIMIT 1"))
            conn.execute(text("SELECT 1 FROM moderation_log LIMIT 1"))
            conn.execute(text("SELECT 1 FROM v_assessment_details LIMIT 1"))
            if conn.execute(text(
                "SELECT 1 FROM information_schema.ROUTINES "
                "WHERE ROUTINE_SCHEMA = DATABASE() AND ROUTINE_NAME = 'sp_fallback_companies'"
            )).first() is None:
                return False
            if conn.execute(text("SHOW TRIGGERS LIKE 'student_experiences'")).first() is None:
                return False
        get_experiences_collection().database.client.admin.command("ping")
        return True
    except Exception:
        return False


TEST_COMPANY_PREFIX = "Pytest Company "


def _remove_test_companies(conn, company_ids):
    """Deletes throwaway test companies and their drives. One that a test row still points to stays (FK error)."""
    for cid in company_ids:
        try:
            with conn.begin_nested():
                conn.execute(text("DELETE FROM placement_drives WHERE company_id = :c"), {"c": cid})
                conn.execute(text("DELETE FROM companies WHERE company_id = :c"), {"c": cid})
        except Exception:
            pass


def _make_test_drive():
    """The company + drive every experience test submits to. Leftovers of an interrupted run are removed first.
    Made once per test process: this file can be imported twice (as "conftest" and as "backend.tests.conftest"), and a
    second copy must reuse the drive, not delete it as a leftover. The ids are kept in an environment variable."""
    if not DATABASES_READY:
        return None, None, None
    if os.environ.get("RT_TEST_DRIVE_PID") == str(os.getpid()):
        cid, did, name = os.environ["RT_TEST_DRIVE"].split(",", 2)
        return int(cid), int(did), name
    name = f"{TEST_COMPANY_PREFIX}{uuid.uuid4().hex[:6]}"
    with get_engine().begin() as conn:
        old = conn.execute(text("SELECT company_id FROM companies WHERE name LIKE :p"),
                           {"p": TEST_COMPANY_PREFIX + "%"}).scalars().all()
        _remove_test_companies(conn, old)
        cid = conn.execute(text("INSERT INTO companies (name) VALUES (:n)"), {"n": name}).lastrowid
        did = conn.execute(text("INSERT INTO placement_drives (company_id, year, role) VALUES (:c, 2026, 'SDE Intern')"),
                           {"c": cid}).lastrowid
    os.environ["RT_TEST_DRIVE"] = f"{cid},{did},{name}"
    os.environ["RT_TEST_DRIVE_PID"] = str(os.getpid())
    return cid, did, name


def pytest_sessionfinish(session, exitstatus):
    if TEST_COMPANY_ID is not None:
        with get_engine().begin() as conn:
            _remove_test_companies(conn, [TEST_COMPANY_ID])


DATABASES_READY = databases_ready()
TEST_COMPANY_ID, TEST_DRIVE_ID, TEST_COMPANY_NAME = _make_test_drive()

# API test files use:  pytestmark = needs_databases
needs_databases = pytest.mark.skipif(
    not DATABASES_READY,
    reason="MySQL/MongoDB not reachable, or the sql/ files (stubs, tables, programs) not loaded",
)


@pytest.fixture(autouse=True)
def no_groq(monkeypatch):
    """No test may reach Groq, even when .env holds a real key. Tests that need it install a fake."""
    def blocked(*args, **kwargs):
        raise AssertionError("a test tried to call Groq")

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(httpx, "post", blocked)


def user_from_headers(x_debug_role: str | None = Header(default=None), x_debug_user: int | None = Header(default=None)):
    """Tests only (docs/MERGE_GUIDE.md step 5): who the caller is, from two headers instead of a token."""
    if x_debug_role is None or x_debug_user is None:
        raise HTTPException(401, "Not logged in.")
    return {"user_id": x_debug_user, "role": x_debug_role}


@pytest.fixture(autouse=True)
def test_login():
    """Every test logs in with the headers above. test_auth.py turns this off to test the real login."""
    app.dependency_overrides[get_current_user] = user_from_headers
    yield
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def created():
    """Collects experience_ids made by a test, then removes them from both databases."""
    ids = []
    yield ids
    if not ids:
        return
    get_experiences_collection().delete_many({"experience_id": {"$in": ids}})
    with get_engine().begin() as conn:
        for eid in ids:
            source_id = conn.execute(
                text("SELECT source_id FROM student_experiences WHERE experience_id = :id"), {"id": eid}
            ).scalar()
            conn.execute(text("DELETE FROM moderation_log WHERE experience_id = :id"), {"id": eid})
            conn.execute(text("DELETE FROM student_experiences WHERE experience_id = :id"), {"id": eid})
            if source_id is not None:
                conn.execute(text("DELETE FROM sources WHERE source_id = :id"), {"id": source_id})


@pytest.fixture
def submit(client, created):
    """submit(text, headers) -> response; remembers the new id so `created` cleans it up."""

    def _submit(text_="I explained SQL joins and normalization.", headers=ALUMNI):
        r = client.post(
            "/api/experiences",
            headers=headers,
            json={
                "drive_id": TEST_DRIVE_ID, "round_name": "Technical 1",
                "experience_date": "2025-08-19", "experience_text": text_,
            },
        )
        if r.status_code == 201:
            created.append(r.json()["experience_id"])
        return r

    return _submit


@pytest.fixture
def approve(client):
    def _approve(experience_id, status="approved", headers=ADMIN):
        return client.patch(
            f"/api/experiences/{experience_id}/status", headers=headers, json={"status": status}
        )

    return _approve


def query(sql, **params):
    """Run one SQL query and return all rows (for checking the database directly)."""
    with get_engine().connect() as conn:
        return conn.execute(text(sql), params).all()
