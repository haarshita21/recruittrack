# Merge guide for Person 1

What Person 2's code needs from you, and how to put both halves together.
Endpoint details of Person 2's half: `docs/api_contracts.md`.

**Rehearsed on 1 Dec 2026** in a copy of the project, with your 7 tables taken from the report schema and a stand-in
token login: the backend worked. After step 5 below, 503 of 507 tests passed; the 4 others test the debug login and are
named in step 5. **Not rehearsed:** your real code, the website's login, and the demo after the merge.

## 1. What you must provide

### 1.1 Tables

Exactly these seven, as in `docs/recruittrack_schema_and_data.sql` (the mid-term report), all InnoDB, in this order:

| Table | Must be there (beyond the primary key) |
|---|---|
| `companies` | `name VARCHAR(100) NOT NULL UNIQUE`, `industry`, `company_website`, `description` |
| `placement_drives` | UNIQUE (`company_id`, `year`, `role`), CHECK `year` 2000–2100, CHECK `package_lpa >= 0`, ENUM `campus`, ENUM `drive_status`, `recruitment_month` GENERATED |
| `students` | `first_name`, `middle_name`, `last_name`, `branch VARCHAR(10)`, `graduation_year`, `public_profile_url` |
| `applications` | UNIQUE (`student_id`, `drive_id`), `application_date NOT NULL`, `outcome`, ENUM `final_status` |
| `app_users` | `email UNIQUE`, `password_hash VARCHAR(255)`, `role ENUM('admin','student','alumni')`, `student_id` NULL → `students` |
| `assessments` | `round_no`, UNIQUE (`drive_id`, `round_no`), ENUM `difficulty_level`, CHECKs on `round_no`, `duration`, `question_count` |
| `assessment_topics` | PRIMARY KEY (`assessment_id`, `topic`), CHECK on the 8 labels, ON DELETE CASCADE |

Rules:

- **Don't put `sources`, `student_experiences`, `moderation_log` or `import_batches` in your `schema.sql`.** They are in
  `sql/person2_tables.sql`, which uses `CREATE TABLE IF NOT EXISTS`. If the report's versions exist first, mine are
  **skipped silently**: `student_experiences` then has no `created_at`, and the experience pages fail. (Tried: it happens.)
- A new column must be NULL or have a DEFAULT, otherwise the Excel import can't insert.
- Keep MySQL 8's default collation (`utf8mb4_0900_ai_ci`). The import compares names the way it does.
- Keep the 8 topic labels exactly: DSA, DBMS, OOP, Operating Systems, Computer Networks, Projects, Aptitude, HR.
- A view or procedure of yours must not be called `v_assessment_details`, `sp_fallback_companies` or
  `trg_experience_moderation_log`.

### 1.2 Login: `backend/services/auth.py`

Two names, exactly these. All of my protected endpoints use only them.

```python
def get_current_user(...) -> dict:
    """Checks the login. Returns {"user_id": int, "role": "admin" | "student" | "alumni"}. Otherwise 401."""

def require_role(*allowed_roles):
    def dependency(user: dict = Depends(get_current_user)):
        if user["role"] not in allowed_roles:
            raise HTTPException(403, "Your role cannot do this.")
        return user
    return dependency
```

- `user_id` must be a row in `app_users`. `moderated_by` and `imported_by` have foreign keys to it.
- An alumni account needs `student_id`. Without it, the public label is "Anonymous student" instead of "ISE student, 2026 batch".
- Not logged in = **401**, wrong role = **403**. My tests check both.
- **`get_current_user` must be one shared function** that `require_role` depends on, not a check written inside
  `require_role`. Tests replace exactly that function (step 5).
- Read the role from the database, or from a signed token that expires. Never from something the browser can change.
- Passwords: a salted hash (bcrypt, argon2, or Werkzeug's scrypt/pbkdf2), never plain text. Login errors must not say which part was wrong.
- Recommended: send the token as `Authorization: Bearer ...`. My `client.js` then needs one line. With cookies you would
  also need `allow_credentials=True` in CORS and protection against CSRF.
- Plain `def` endpoints, parameterized SQL only. Secrets only in `.env` (add the name, not the value, to `.env.example`).

### 1.3 Endpoints I need or expect

| Endpoint | Why | Needed? |
|---|---|---|
| `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` | replaces the dev login | **yes** |
| `GET /api/drives` → `drive_id`, `company_name`, `year`, `role` (public) | the Submit page still asks for a drive number | yes, small change on my side |
| `/api/companies`, `/api/applications`, `/api/students`, dashboard, analytics | your features | yours; I don't call them |

Your paths, only proposals: choose others if you like, but tell me the first three. **Taken by me:** `/api/experiences`,
`/api/sources`, `/api/assessments`, `/api/transcribe`, `/api/structure`, `/api/imports`, `/api/intelligence`, `/api/health`.

Never return student names or `student_id` from a public endpoint. For topic charts on your dashboard, reuse
`GET /api/assessments/topic-counts`: it counts only approved experiences.

## 2. Who owns which file

| Person 1 | Person 2 |
|---|---|
| `sql/schema.sql` and your programs file | `sql/person2_tables.sql`, `sql/person2_programs.sql` |
| routes: companies, drives, applications, students, dashboard, analytics, auth | `routes/experiences, sources, assessments, transcribe, structure, imports, intelligence` |
| `backend/services/auth.py` | the rest of `backend/services/`, `backend/nlp/` |
| `frontend/src/auth/`, your pages | `pages/` Submit, Student Experiences, Assessments, Verification Queue, Data Import, Recruitment Intelligence |

Shared, so change them together and keep edits to single lines: `backend/app.py` (one import + one `include_router`),
`frontend/src/App.jsx` (one `<Route>` + one link), `requirements-prod.txt`, `.env.example`, `docs/api_contracts.md`,
`backend/tests/conftest.py`, `frontend/src/api/client.js`, `styles.css`.
Temporary, deleted at the end: `sql/dev_stubs.sql`, `backend/services/auth_stub.py`, `frontend/src/auth/devLogin.js`.

## 3. Merging, step by step (PowerShell)

Stop at the first step that fails. Write the commit id of `main` down before you start: that is the way back.

**Step 0 — Person 2: back up and share.** Use a **private** GitHub repository: the mid-term report contains our names and USNs.

```powershell
.venv\Scripts\python.exe scripts\backup.py
git status            # clean, on main
git ls-files .env     # must print nothing
git remote add origin <URL of the EMPTY private repository>
git push -u origin main
```

Create the repository **empty** (no README, no .gitignore), otherwise the histories don't match.

**Step 1 — Person 1: get it running.**

```powershell
git clone <URL> ; cd recruittrack
git switch -c p1/merge
python -m venv .venv ; .venv\Scripts\activate      # Python 3.12
pip install -r requirements.txt
Copy-Item .env.example .env                        # then fill in your own MySQL password
cd frontend ; npm install ; cd ..                  # Node 24
```

Copy your files into this clone. Don't merge a separately created repository: Git would refuse ("unrelated histories").

**Step 2 — databases.** Person 1 starts with an empty MySQL database `recruittrack`. Load in this order:

```powershell
mysql -u root -p -e "CREATE DATABASE recruittrack"
mysql -u root -p recruittrack -e "source sql/schema.sql"
mysql -u root -p recruittrack -e "source sql/person2_tables.sql"
mysql -u root -p recruittrack -e "source sql/person2_programs.sql"
```

- Never load `dev_stubs.sql` or any `migrate_*.sql` into this database.
- **A new MySQL database needs a new MongoDB database too.** MySQL would start again at `experience_id` 1, and MongoDB's
  unique index would refuse the old ids: every submit would answer 503. The backend creates the collection, validator
  and indexes at start.
- Person 2 keeps the existing `recruittrack` (same schema). To try the merged schema first, use a second pair:
  `MYSQL_URL=.../recruittrack_merged` **and** `MONGO_DB=recruittrack_merged`. The backup scripts cover only `recruittrack`.
- Error 1419 when creating the trigger: an administrator must set `log_bin_trust_function_creators = ON`.

**Step 3 — routers.** In `backend/app.py`, add your `include_router` lines. Start the server. `/docs` must list both halves.

**Step 4 — swap the login in the backend.** Six files, one line each:

```powershell
Get-ChildItem backend\routes\*.py | Where-Object { Select-String -Path $_ -Pattern 'auth_stub' -Quiet } | Select-Object Name
```

It lists experiences, imports, intelligence, sources, structure, transcribe (6 files) — plus any of yours that used the stub. Change
`from backend.services.auth_stub import require_role` to `from backend.services.auth import require_role`.

**Step 5 — tell the tests.** My tests log in with `X-Debug-*` headers. Add to `backend/tests/conftest.py`, so they keep
working without passwords (in the tests only):

```python
from fastapi import Header, HTTPException
from backend.services.auth import get_current_user

def user_from_headers(x_debug_role: str | None = Header(default=None), x_debug_user: int | None = Header(default=None)):
    if x_debug_role is None or x_debug_user is None:
        raise HTTPException(401, "Not logged in.")
    return {"user_id": x_debug_user, "role": x_debug_role}

@pytest.fixture(autouse=True)
def test_login():
    app.dependency_overrides[get_current_user] = user_from_headers
    yield
    app.dependency_overrides.pop(get_current_user, None)
```

These four then fail, as expected:

- `test_deploy.py::test_debug_login_is_refused_on_render_even_with_debug_auth` and
  `test_experiences_api.py::test_debug_auth_off_blocks_everyone`: delete them, they test the stub.
- `test_deploy.py::test_app_starts_without_whisper_when_backend_is_groq` and
  `test_local_backend_without_whisper_is_503_not_a_crash`: they run in their own process; override the login there too.

The override means my tests no longer test the login. **Write tests for `auth.py` itself:** no token, wrong, expired and
changed token → 401; each role against each admin endpoint → 403.

The API tests also need drive 1, company 1, student 1 (ISE, 2026), user 1 (admin) and user 2 (alumni, `student_id` 1). On
a database made only for tests, run the INSERT lines from `sql/dev_stubs.sql`. Never do that on real data.

**Step 6 — swap the login on the website.** Keep the shape `{ role, userId }`: my pages receive it as `login`. In
`client.js`, `authHeaders()` returns `{ Authorization: "Bearer " + token }`. On a 401, send the user to the login page.
Replace the dropdown in `App.jsx`. `App.test.jsx` sets the old `recruittrack.devLogin` value: change it there too.

**Step 7 — the demo.** `scripts/demo.py` starts with the debug login, and the report's `password_hash` values are not real
hashes: nobody can log in. Give the three demo users real hashes after the reset, and update `docs/DEMO_CHECKLIST.md`.

**Step 8 — check, then delete the temporary files.**

```powershell
python -m pytest -q
cd frontend ; npm test -- --run ; npm run build ; cd ..
Select-String -Path backend\*.py,backend\*\*.py -Pattern 'auth_stub|DEBUG_AUTH'
```

When nothing of the app uses them any more, delete `auth_stub.py`, `devLogin.js`, and `DEBUG_AUTH` from `.env.example`.
**The merge is not finished while `auth_stub.py` is still imported:** with `DEBUG_AUTH=1`, anyone can claim to be admin.

**Step 9 — by hand, together.**

1. Not logged in: `/admin/queue` refused. A student can't submit. An alumnus can't approve.
2. Alumnus submits "Rahul Sharma asked about SQL joins": stored as "[NAME REDACTED] asked about SQL joins".
3. Admin approves it: it appears publicly as "ISE student, 2026 batch", and `moderation_log.changed_by` is that admin's id.
4. Import the Excel template with one company: your company page shows it.
5. `CALL sp_fallback_companies();` in Workbench, and compare with `/admin/intelligence`.

**Step 10 — merge.** Pull request from `p1/merge` into `main`. The other person reviews it. Nobody pushes directly to `main`.

## 4. Going back

Before the merge reaches `main`: just delete the branch. Afterwards: `git revert -m 1 <merge commit>`. Code going back doesn't bring
data back; that needs `scripts\restore.py`, which **replaces** the current data.

## 5. To decide together

| Question | Proposal |
|---|---|
| Is "moderator" in the SRS the same as `admin`? | Yes; change the SRS |
| Who owns the `assessments` tables? | Person 1 (`schema.sql`); Person 2 only reads them and imports into them |
| Unique student identifier? | Add `usn VARCHAR(15) UNIQUE NULL`. Without it, two students with the same name, branch and year can't be told apart. It is personal data: never show it publicly |
| `import_batches` and `moderation_log` | Stay in `person2_tables.sql`; add `import_batches` (table 11) to the report |
| `graduation_year` 2000–2100, web addresses only http(s) | Add as CHECKs; so far only the import enforces them |
| Who creates accounts? | Admin creates them, or sign-up that can never choose the role `admin` |
