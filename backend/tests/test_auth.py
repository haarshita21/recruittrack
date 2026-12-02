"""The real login (INTEGRATION_PLAN.md step C): backend/services/auth.py, Person 1's /api/auth endpoints and the
alumni approval endpoints.

Here the tests' header login (conftest.py, test_login) is switched OFF, so every request needs a real token, made
with Person 1's create_auth_token() and the test SECRET_KEY. Uses users 1 = admin, 2 = alumni, 3 = student of
sql/seed_merged.sql; every account a test registers is deleted afterwards.
"""
import pytest
from fastapi.testclient import TestClient

import auth as p1_auth  # Person 1's token helpers (backend/auth.py), the same module the app uses
from backend.main import app
from backend.services.auth import get_current_user
from conftest import ADMIN, needs_databases, query
from backend.database.mysql import get_engine
from sqlalchemy import text

pytestmark = needs_databases

DOMAIN = "@auth-test.invalid"  # every account registered here; .invalid can never be a real address

# Every admin-only endpoint of both halves. Bodies are left out: the login check answers before the body is read.
ADMIN_ENDPOINTS = [
    ("GET", "/api/experiences/pending"),
    ("GET", "/api/experiences/1/history"),
    ("PATCH", "/api/experiences/1/status"),
    ("GET", "/api/sources"),
    ("PATCH", "/api/sources/1/verification"),
    ("GET", "/api/imports/template"),
    ("POST", "/api/imports/preview"),
    ("POST", "/api/imports/confirm"),
    ("GET", "/api/intelligence/companies"),
    ("POST", "/api/intelligence/search"),
    ("POST", "/api/intelligence/read"),
    ("POST", "/api/intelligence/summarise"),
    ("POST", "/api/intelligence"),
    ("POST", "/api/admin/companies"),  # Person 1's
    ("POST", "/api/admin/drives"),     # Person 1's
    ("GET", "/api/admin/alumni"),      # ported from her Flask app
    ("PATCH", "/api/admin/alumni/2"),  # ported from her Flask app
]
# Alumni and admin only (a current student may not post)
ALUMNI_ENDPOINTS = [("POST", "/api/experiences"), ("POST", "/api/structure"), ("POST", "/api/transcribe")]


@pytest.fixture
def real_login():
    """Switch conftest's header login off for this test: only real tokens count."""
    saved = app.dependency_overrides.pop(get_current_user, None)
    yield
    if saved is not None:
        app.dependency_overrides[get_current_user] = saved


@pytest.fixture
def client(real_login):
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def remove_test_accounts():
    yield
    with get_engine().begin() as conn:
        ids = [r.student_id for r in conn.execute(
            text("SELECT student_id FROM app_users WHERE email LIKE :d AND student_id IS NOT NULL"), {"d": "%" + DOMAIN})]
        conn.execute(text("DELETE FROM app_users WHERE email LIKE :d"), {"d": "%" + DOMAIN})
        for sid in ids:
            conn.execute(text("DELETE FROM students WHERE student_id = :id"), {"id": sid})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def as_user(user_id):
    return bearer(p1_auth.create_auth_token(user_id))


def register(client, **fields):
    body = {"name": "Test Person", "email": "x" + DOMAIN, "password": "secret-123", "branch": "ISE",
            "graduation_year": 2025, "student_type": "ALUMNI", **fields}
    return client.post("/api/auth/register", json=body)


def db_user(email):
    return query("SELECT u.user_id, u.role, u.account_status, s.first_name, s.middle_name, s.last_name, s.branch "
                 "FROM app_users u LEFT JOIN students s USING (student_id) WHERE u.email = :e", e=email)[0]


# --- get_current_user: who may pass --------------------------------------------------------------------------------

def test_a_valid_admin_token_passes(client):
    assert client.get("/api/experiences/pending", headers=as_user(1)).status_code == 200


@pytest.mark.parametrize("headers", [
    {},                                              # no token
    {"Authorization": "Bearer"},                     # empty
    {"Authorization": "Basic YWRtaW46YWRtaW4="},      # another scheme
    bearer("not-a-token"),                           # garbage
])
def test_missing_or_garbage_token_is_401(client, headers):
    assert client.get("/api/experiences/pending", headers=headers).status_code == 401


def test_changed_token_is_401(client):
    token = p1_auth.create_auth_token(3)  # a student's token, changed into... anything
    # Change the FIRST character of the signature (after the last "."). Not the last character of the token: in
    # base64 its lowest bits can be padding, so changing it sometimes left the signature valid (a flaky test).
    head, sig = token.rsplit(".", 1)
    changed = f"{head}.{'A' if sig[0] != 'A' else 'B'}{sig[1:]}"
    assert client.get("/api/experiences/pending", headers=bearer(changed)).status_code == 401


def test_token_signed_with_another_key_is_401(client):
    from itsdangerous import URLSafeTimedSerializer
    forged = URLSafeTimedSerializer("someone-elses-key-" + "x" * 40).dumps({"user_id": 1}, salt=p1_auth.TOKEN_SALT)
    assert client.get("/api/experiences/pending", headers=bearer(forged)).status_code == 401


def test_expired_token_is_401(client, monkeypatch):
    headers = as_user(1)
    assert client.get("/api/experiences/pending", headers=headers).status_code == 200
    monkeypatch.setattr(p1_auth, "TOKEN_MAX_AGE", -1)  # every token is now older than allowed
    assert client.get("/api/experiences/pending", headers=headers).status_code == 401


def test_token_of_a_deleted_account_is_401(client):
    assert client.get("/api/experiences/pending", headers=as_user(999999999)).status_code == 401


def test_inactive_account_is_403_until_approved(client):
    """403, not 401: they ARE logged in (her login lets them in), so the website must not send them to the login page."""
    user_id = register(client).json()["user"]["user_id"]  # alumni start inactive
    headers = as_user(user_id)
    r = client.post("/api/experiences", headers=headers, json={})
    assert r.status_code == 403 and r.json()["detail"] == "Your account is awaiting admin approval."
    assert client.patch(f"/api/admin/alumni/{user_id}", headers=as_user(1),
                        json={"account_status": "ACTIVE"}).status_code == 200
    assert client.post("/api/experiences", headers=headers, json={}).status_code == 422  # logged in; body refused


def test_role_comes_from_the_database_not_the_token(client):
    """A token only says who; if an admin blocks the account, the same token stops working at once."""
    user_id = register(client).json()["user"]["user_id"]
    client.patch(f"/api/admin/alumni/{user_id}", headers=as_user(1), json={"account_status": "ACTIVE"})
    headers = as_user(user_id)
    assert client.post("/api/experiences", headers=headers, json={}).status_code == 422
    client.patch(f"/api/admin/alumni/{user_id}", headers=as_user(1), json={"account_status": "INACTIVE"})
    assert client.post("/api/experiences", headers=headers, json={}).status_code == 403


# --- require_role: each role against each protected endpoint ------------------------------------------------------

@pytest.mark.parametrize("method, path", ADMIN_ENDPOINTS)
def test_admin_endpoints_refuse_everyone_else(client, method, path):
    assert client.request(method, path).status_code == 401              # not logged in
    assert client.request(method, path, headers=as_user(2)).status_code == 403  # alumni
    assert client.request(method, path, headers=as_user(3)).status_code == 403  # student


@pytest.mark.parametrize("method, path", ALUMNI_ENDPOINTS)
def test_posting_endpoints_refuse_students(client, method, path):
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers=as_user(3)).status_code == 403


# --- register (Person 1's /api/auth/register on the merged schema) -------------------------------------------------

def test_alumni_register_inactive_and_keep_her_json_shape(client):
    r = register(client, name="Ravi Kumar Rao Shetty", email="ravi" + DOMAIN, branch="Computer Science and Engineering")
    assert r.status_code == 201
    user = r.json()["user"]
    assert (user["role"], user["student_type"], user["account_status"], user["app_role"]) == \
        ("STUDENT", "ALUMNI", "INACTIVE", "alumni")
    assert user["is_alumni"] and not user["is_approved_alumni"] and not user["is_admin"]
    assert user["name"] == "Ravi Kumar Rao Shetty" and r.json()["token"]
    row = db_user("ravi" + DOMAIN)
    assert (row.role, row.account_status) == ("alumni", "inactive")
    assert (row.first_name, row.middle_name, row.last_name, row.branch) == ("Ravi", "Kumar Rao", "Shetty", "CSE")


def test_current_student_registers_active(client):
    user = register(client, name="Asha", email="asha" + DOMAIN, student_type="current").json()["user"]
    assert (user["role"], user["student_type"], user["account_status"], user["app_role"]) == \
        ("STUDENT", "CURRENT", "ACTIVE", "student")
    row = db_user("asha" + DOMAIN)
    assert (row.role, row.account_status, row.first_name, row.middle_name, row.last_name) == \
        ("student", "active", "Asha", None, None)


@pytest.mark.parametrize("fields", [
    {"student_type": "ADMIN"},
    {"student_type": "admin"},
    {"student_type": "STAFF"},
])
def test_nobody_can_register_as_admin(client, fields):
    assert register(client, **fields).status_code == 400
    assert query("SELECT 1 FROM app_users WHERE email LIKE :d", d="%" + DOMAIN) == []


def test_a_role_field_is_ignored(client):
    r = register(client, email="sneaky" + DOMAIN, student_type="CURRENT", role="admin", account_status="active")
    assert r.status_code == 201 and r.json()["user"]["is_admin"] is False
    assert db_user("sneaky" + DOMAIN).role == "student"


@pytest.mark.parametrize("fields", [
    {"branch": "Some Very Long Branch Name"},             # not a known name, longer than VARCHAR(10)
    {"graduation_year": 1999},
    {"public_profile_url": "javascript:alert(1)"},
    {"email": "a" * 120 + DOMAIN},                        # longer than VARCHAR(120)
    {"name": "A" * 51},
    {"password": "12345"},
])
def test_register_refuses_bad_values(client, fields):
    assert register(client, **fields).status_code == 400
    assert query("SELECT 1 FROM app_users WHERE email LIKE :d", d="%" + DOMAIN) == []


def test_same_email_twice_is_409_whatever_the_case(client):
    assert register(client, email="twice" + DOMAIN).status_code == 201
    assert register(client, email="TWICE" + DOMAIN.upper()).status_code == 409


# --- login and /me ---------------------------------------------------------------------------------------------------

def test_login_and_me_keep_her_json_shape(client):
    register(client, email="me" + DOMAIN, student_type="CURRENT")
    r = client.post("/api/auth/login", json={"email": "ME" + DOMAIN, "password": "secret-123"})
    assert r.status_code == 200
    me = client.get("/api/auth/me", headers=bearer(r.json()["token"])).json()["user"]
    assert me["email"] == "me" + DOMAIN and me["role"] == "STUDENT" and me["app_role"] == "student"
    assert {"user_id", "student_id", "student_type", "account_status", "name", "branch", "graduation_year",
            "is_admin", "is_alumni", "is_approved_alumni"} <= set(me)


def test_login_errors_do_not_say_which_part_was_wrong(client):
    register(client, email="who" + DOMAIN)
    wrong_password = client.post("/api/auth/login", json={"email": "who" + DOMAIN, "password": "wrong-pass"})
    no_such_email = client.post("/api/auth/login", json={"email": "nobody" + DOMAIN, "password": "secret-123"})
    assert wrong_password.status_code == no_such_email.status_code == 401
    assert wrong_password.json() == no_such_email.json()


def test_placeholder_hashes_can_never_log_in(client):
    # sql/seed_merged.sql's placeholder, as long as seed_users.py hasn't replaced it (temporary account)
    with get_engine().begin() as conn:
        conn.execute(text("INSERT INTO app_users (email, password_hash, role) VALUES (:e, '!placeholder-not-a-hash', 'admin')"),
                     {"e": "placeholder" + DOMAIN})
    for password in ("", "!placeholder-not-a-hash", "placeholder"):
        assert client.post("/api/auth/login", json={"email": "placeholder" + DOMAIN, "password": password}).status_code in (400, 401)


def test_an_alumnus_awaiting_approval_may_log_in(client):
    """Person 1's rule: they see 'awaiting approval' in her app; my endpoints still refuse them (403 above)."""
    register(client, email="wait" + DOMAIN)
    r = client.post("/api/auth/login", json={"email": "wait" + DOMAIN, "password": "secret-123"})
    assert r.status_code == 200 and r.json()["user"]["account_status"] == "INACTIVE"


# --- alumni approval (ported from her Flask app) ---------------------------------------------------------------------

def test_alumni_list_and_approval(client):
    user_id = register(client, email="list" + DOMAIN).json()["user"]["user_id"]
    rows = client.get("/api/admin/alumni", headers=as_user(1)).json()
    mine = next(r for r in rows if r["user_id"] == user_id)
    assert (mine["account_status"], mine["student_type"], mine["name"], mine["testimony_count"]) == \
        ("INACTIVE", "ALUMNI", "Test Person", 0)
    assert rows[0]["account_status"] == "INACTIVE"  # waiting ones first
    r = client.patch(f"/api/admin/alumni/{user_id}", headers=as_user(1), json={"account_status": "active"})
    assert r.json() == {"user_id": user_id, "account_status": "ACTIVE"}
    assert db_user("list" + DOMAIN).account_status == "active"


@pytest.mark.parametrize("user_id, body, status", [
    (1, {"account_status": "INACTIVE"}, 400),   # an admin is not an alumnus: can't be switched off here
    (3, {"account_status": "INACTIVE"}, 400),   # nor a current student
    (999999999, {"account_status": "ACTIVE"}, 404),
    (2, {"account_status": "deleted"}, 400),
])
def test_alumni_status_refuses(client, user_id, body, status):
    assert client.patch(f"/api/admin/alumni/{user_id}", headers=as_user(1), json=body).status_code == status


def test_header_login_only_exists_in_the_tests(client):
    """Without conftest's override the X-Debug headers mean nothing."""
    assert client.get("/api/experiences/pending", headers=ADMIN).status_code == 401


def test_unknown_email_costs_one_password_check_like_a_known_one(client, monkeypatch):
    """Login timing: every failed login runs exactly one real hash check, so the time doesn't reveal known emails."""
    register(client, email="known" + DOMAIN)
    with get_engine().begin() as conn:
        conn.execute(text("INSERT INTO app_users (email, password_hash, role) VALUES (:e, '!placeholder-not-a-hash', 'admin')"),
                     {"e": "seedlike" + DOMAIN})
    checks = []
    real = p1_auth.check_password_hash
    monkeypatch.setattr(p1_auth, "check_password_hash", lambda h, pw: checks.append(h) or real(h, pw))
    for email in ("known" + DOMAIN, "nobody" + DOMAIN, "seedlike" + DOMAIN):  # wrong password / no account / placeholder
        checks.clear()
        r = client.post("/api/auth/login", json={"email": email, "password": "wrong-pass"})
        assert r.status_code == 401 and r.json()["detail"] == "Invalid email or password."
        assert len(checks) == 1 and checks[0].startswith("pbkdf2:sha256:"), email
