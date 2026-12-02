# RecruitTrack: integration plan (Person 2 into Person 1's FastAPI branch)

Agreed on 2 Dec 2026. Claude Code: read this file fully at the start of every session, together with `CLAUDE.md` and
`docs/MERGE_GUIDE.md`. Do **one step per session/prompt**, stop at the end of the step, and report what changed and how
it was checked. The human runs **every git command** and makes every commit. Never run `git commit`, `git push`,
`git merge`, `git rebase` or `git reset` yourself.

## 0. Where we are

- Repo: Person 1's GitHub repo `haarshita21/recruittrack`, local folder `C:\Users\mbara\Desktop\projects\recruittrack-team`.
- Branch: `person2-integration`, created from `origin/person1-fastapi` (Person 1's FastAPI migration, commit `cbf9b27`).
- Person 2's original project stays untouched in `C:\Users\mbara\Desktop\projects\recruittrack` (archive, own git history).
- Person 2's files were copied in by hand (step 1 below). Nothing is wired together yet.
- `docs/MERGE_GUIDE.md` was written when the plan was the other way round (Person 1 joining Person 2's repo). Its rules
  about the login contract, tests and the demo still apply; its git steps do **not**. Where it disagrees with this file,
  this file wins.

## 1. Decisions (final)

| # | Topic | Decision |
|---|---|---|
| 1 | Database schema | **Person 2's** = the report schema (`docs/recruittrack_schema_and_data.sql`: 7 tables) + `sql/person2_tables.sql` + `sql/person2_programs.sql`. Plus one column for Person 1's login: `app_users.account_status` (see step C). |
| 2 | Experiences + moderation | **Person 2's** (MongoDB text, NLP, voice, redaction, trigger, `moderation_log`). Person 1's Flask experience code is not ported. |
| 3 | Assessments | **Person 2's** (`/api/assessments...`). Person 1's `routers/assessments.py` is not included in the app. |
| 4 | Excel import | **Person 2's** (`/api/imports`: preview, validation, all-or-nothing, `import_batches` of `person2_tables.sql`). Person 1's importer targets her own schema and writes experience text into MySQL, bypassing NLP and moderation. `routers/imports.py` and `excel_importer.py` stay in the repo but are not included in the app. Person 1's Admin Panel "Data Import" opens Person 2's Data Import page. |
| 5 | Online intelligence | **Both.** Person 1's news feed (`/api/company-intel`, Companies page) and Person 2's Groq search (`/api/intelligence`, Recruitment Intelligence page). |
| 6 | Login | **Person 1's** token login (`/api/auth/login`, `/register`, `/me`, itsdangerous token, `Authorization: Bearer`). |
| 7 | Flask | Person 1's Flask `backend/app.py` **stays in the repo, unchanged and unused.** Everything runs on FastAPI. Flask stays in the requirements because `backend/auth.py` imports it. |
| 8 | Entry point | One FastAPI app: **`backend/main.py`**, started from the project root with `uvicorn backend.main:app --port 8000`. |
| 9 | Port | **8000** for the backend. Vite dev server 5173, proxy `/api` → 8000. |
| 10 | Config | **One `.env` in the project root.** Person 1's code reads `MYSQL_URL` too (no second set of DB_* settings). |
| 11 | Databases | New pair for the merged app: MySQL `recruittrack_merged` **and** MongoDB `recruittrack_merged`. The old `recruittrack` databases are not touched. |
| 12 | Frontend | **Person 1's app is the shell** (her login page, layout, navigation, styles). Person 2's pages live in `frontend/src/p2/` and are added to her navigation. Her old Experiences and Assessments pages leave the navigation (files stay). |

## 2. Safety rules (every step)

- **Never run `database/schema.sql` (Person 1's).** It starts with `DROP TABLE IF EXISTS` on every table.
- Never load `sql/dev_stubs.sql` or any `sql/migrate_*.sql` into `recruittrack_merged`.
- Only `recruittrack_merged` (MySQL and MongoDB) may be changed, plus `recruittrack_merged_demo` (MySQL and MongoDB),
  and that one only by the demo reset (`scripts/demo.py reset`, Step F; decided 2 Dec 2026). Never connect to or change
  `recruittrack` or `recruittrack_demo`.
- Never print or commit `.env` values. New settings: add the **name** to `.env.example`, the value only to `.env`.
- Parameterized SQL only. Plain `def` endpoints. Never return student names or `student_id` from a public endpoint.
- Do not delete Person 1's files. Files that are no longer used stay where they are unless a step says otherwise.
- Keep Person 1's API response shapes where her frontend depends on them; translate in the backend instead.
- Ask before installing anything not listed in a step.

## 3. Collisions found (2 Dec 2026)

| Collision | Resolution |
|---|---|
| Both have `backend/app.py` (hers Flask, mine FastAPI) | Hers stays. Mine was copied as `backend/app_person2.py` and is merged into `backend/main.py` in step A, then deleted. |
| Both have a `backend/main.py`-style FastAPI app | One `backend/main.py` with both sets of routers. |
| Import styles: hers `from routers.x`, `from auth import`, `from database.connection import` (backend folder on the path); mine `from backend.x` (project root) | `backend/main.py` puts the backend folder on `sys.path` (as her Flask app does) so both styles work. Don't rewrite her imports. |
| `GET /api/assessments` in both | Only mine is included. |
| `/api/health` in both | Only mine (it checks both databases). |
| `import_batches` in both, different columns | Mine (`person2_tables.sql`). |
| `app_users`: hers `role ENUM('ADMIN','STUDENT')` + `student_type` + `account_status`; mine `role ENUM('admin','student','alumni')` | Mine + `account_status ENUM('active','inactive') NOT NULL DEFAULT 'active'`. Her auth code maps: `admin` → ADMIN; `student` → STUDENT/CURRENT; `alumni` → STUDENT/ALUMNI, so her frontend still gets the JSON it expects. |
| Different column names and enum values (her routers + her schema vs the report schema) | Step D. Main ones: `students.name` → `first_name, middle_name, last_name`; `package` → `package_lpa`; `assessment_type` → `type`; `duration_minutes` → `duration`; `topic_name` → `topic` (no `topic_id`); `applications.outcome` (her ENUM) → `final_status` (`selected / not_selected / withdrawn / in_progress`) and `outcome` is free text; `drive_status` lowercase, no CANCELLED; `campus` ENUM `on-campus / off-campus / virtual`; `difficulty_level` lowercase, no MIXED; `sources.source_type` `placement_cell / student / external`; `verification_status` `unverified / corroborated / verified / rejected`; `student_experiences.submission_status` → `moderation_status` (lowercase); `experience_text` is **not** in MySQL (MongoDB, by `experience_id`). |
| `.env`: hers `backend/.env` with `DB_*`; mine root `.env` with `MYSQL_URL` | Root `.env` only. Her `load_dotenv(...)` paths point to the root `.env`; her `get_connection()` builds its settings from `MYSQL_URL`. |
| `backend/requirements.txt` (hers, UTF-16) and root `requirements*.txt` (mine) | Root files are the real ones (UTF-8). Hers gets converted to UTF-8 and points to the root file. |
| Two React apps (same file names: `App.jsx`, `main.jsx`, `package.json`, `vite.config.js`, `pages/Assessments.jsx`) | Her files stay. Mine were copied to `frontend/src/p2/` (without `App.jsx`, `main.jsx`, `App.test.jsx`) and `frontend/vite.config.person2.js` (reference, deleted in step E). |
| Routing: hers switches pages with state (`activePage`), mine uses `react-router` and a `login` prop `{ role, userId }` | Her navigation gets entries for my pages; my pages get `login` built from her logged-in user. |
| Her `SECRET_KEY` has a hard-coded default | Must come from `.env`; refuse to start without it (except in tests). |

## 4. Steps

### Step 1 (human, by hand): clone, branch, copy, first commit

Done by the human with the commands from the chat. Result: branch `person2-integration` with one commit
"Copy Person 2 code into integration branch (not wired yet)".

### Step A: one backend app

0. **First**, `.env`: `MYSQL_URL=.../recruittrack_merged`, `MONGO_DB=recruittrack_merged`, and a `SECRET_KEY`
   (`secrets.token_urlsafe(48)`). Reason (found 2 Dec 2026): the root `.env` still pointed at `recruittrack`; the app's
   start runs `ensure_indexes()` (changes the MongoDB validator) and step A.3 makes her code read `MYSQL_URL` too, so
   the step A check would have touched the old databases.
1. Replace `backend/main.py` (Person 1's file already exists: her routers + `/` + `/api/health`) with one built from `backend/app_person2.py` (lifespan, BodyLimitMiddleware, CORS from `CORS_ORIGINS`,
   the MySQL/Mongo 503 handlers, all my routers) **plus** Person 1's routers: auth, admin, companies, dashboard,
   placements, analytics, company_intel. **Not** her assessments or imports routers, not her `/` and `/api/health`.
   Put the backend folder at the **end** of `sys.path` so her imports work (at the end, so generic names in `backend/`
   such as `config`, `database`, `tests` can't shadow installed packages). Delete `backend/app_person2.py`.
2. Change every `backend.app` reference of mine to `backend.main` (`backend/tests/conftest.py`, `test_protection.py`,
   `test_deploy.py`, `scripts/demo.py`, `scripts/start_demo.ps1`, `CLAUDE.md`). Port 8000 in `start_demo.ps1`,
   `scripts/demo.py`, `scripts/restore.py` (its "is a backend running?" check looked at ports 5000/5001 only), in the
   Vite proxy default (step E) and in the docs (`docs/api_contracts.md`, `docs/DEMO_CHECKLIST.md`, `README.md`).
3. Her `backend/database/connection.py` and `backend/fastapi_auth.py`: load the root `.env`; `get_connection()` takes
   host, port, user, password and database from `MYSQL_URL` (`sqlalchemy.engine.make_url`).
4. Requirements: root `requirements-prod.txt` gets `mysql-connector-python`, `Flask`, `flask-cors`, `itsdangerous`,
   `openpyxl`, `requests`, `feedparser`, `beautifulsoup4` (her versions). Convert
   `backend/requirements.txt` to UTF-8 with one line `-r ../requirements.txt` and a comment. **No `python-multipart`**:
   only her excluded `routers/imports.py` uses `UploadFile`; my import reads the raw body on purpose.
5. `.gitignore`: keep hers, add mine (`.pytest_cache/`, `frontend/.env`, `backups/`).
6. `.env.example`: add `SECRET_KEY=` and `SERPER_API_KEY=` (optional), port and database names as in section 1.
7. Create `.venv` in this folder (Python 3.12), install `requirements.txt`.
8. **Check:** `uvicorn backend.main:app --port 8000` starts; `/docs` lists both halves; no duplicate paths (write a
   short script that lists `app.routes` and fails on duplicates). DB errors are expected until step B.

### Step B: one schema, new databases

1. Create `sql/schema.sql` = the 7 `CREATE TABLE`s of `docs/recruittrack_schema_and_data.sql` (no data), with
   `app_users.account_status ENUM('active','inactive') NOT NULL DEFAULT 'active'`. Header comment: this replaces
   `database/schema.sql`, which is Person 1's old schema and must not be run.
2. `sql/seed_merged.sql`: the minimum the tests and the demo need, on `recruittrack_merged` only: company 1, drive 1,
   student 1 (ISE, 2026), users 1 = admin, 2 = alumni (`student_id` 1), 3 = student. Password hashes come from step C;
   until then a placeholder that can't log in.
3. `.env`: already switched to `recruittrack_merged` in step A.0; check it is still so.
4. Load in this order (print the commands; the human may run them): create database → `sql/schema.sql` →
   `sql/person2_tables.sql` → `sql/person2_programs.sql` → `sql/seed_merged.sql`. Error 1419: an administrator sets
   `log_bin_trust_function_creators = ON`.
5. **Check:** `SHOW TABLES` = 11 tables; the trigger, view and procedure exist; backend starts; `/api/health` ok.

### Step C: Person 1's login for everything

1. Adapt her `backend/auth.py` (`fetch_user_by_id`, token helpers), `backend/routers/auth.py` (login, register, me)
   `backend/fastapi_auth.py` (it checks uppercase `"ADMIN"` / `"ACTIVE"`; the new columns are lowercase) and
   `backend/routers/dashboard.py` (does its own token check with `decode_auth_token` / `fetch_user_by_id`) to the new `app_users`: map roles as in section 3 so `/api/auth/me` and the login
   response keep her JSON shape. Register: a current student → `student`, active; alumni → `alumni`, inactive until an
   admin approves. Nobody can register as admin. The student row uses `first_name / middle_name / last_name` (split
   her single name field: first word = first name, last word = last name, the rest = middle name).
2. Port the alumni-approval endpoints her frontend calls (`GET /api/admin/alumni`, `PATCH /api/admin/alumni/{user_id}`)
   from her Flask `app.py` to FastAPI.
3. Create `backend/services/auth.py` with exactly `get_current_user()` (reads `Authorization: Bearer`, uses her token
   check, reads role and `account_status` from the database, inactive = **403** "Your account is awaiting admin approval."
   (changed from 401 on 2 Dec 2026: her login lets a waiting alumnus in, and a 401 would bounce them to the login page)) and `require_role(*roles)` as specified
   in `docs/MERGE_GUIDE.md` 1.2. Returns `{"user_id", "role"}` with role `admin | student | alumni`.
4. Switch my 6 routes from `backend.services.auth_stub` to `backend.services.auth` (guide step 4).
5. `SECRET_KEY` from `.env`, no hard-coded default outside tests.
6. Tests: the conftest override from guide step 5; delete the two stub tests; adjust the two Whisper-process tests;
   new tests for `services/auth.py` (no token, wrong, expired, changed token → 401; inactive → 403; each role against
   each admin endpoint → 403) and for register (cannot become admin, alumni starts inactive).
7. Her `seed_users.py`: works with the new columns and sets real hashes for users 1–3 in `recruittrack_merged`
   (passwords from `.env`, never printed).
8. **Check:** `python -m pytest -q` all pass (or every failure explained); log in via `/docs` as each user.

### Step D: Person 1's routers on the unified schema

1. Update her companies, dashboard, placements, analytics, admin and company_intel routers to the column names and
   enum values of section 3. Keep her response shapes; where her frontend expects an old value (e.g. `SELECTED`,
   `COMPLETED`), translate in the router, or change the frontend if that is clearly simpler, and say which.
2. Company detail: experiences come from **approved** rows only, with the text from MongoDB (reuse my existing
   function for the public list; no names, no `student_id`, the public label as on my Student Experiences page).
3. Topic counts for her charts: reuse `GET /api/assessments/topic-counts` or the same SQL.
4. Her admin "add company / add drive" endpoints: new column names; protected with `require_role("admin")`.
5. Tests for each of her endpoints (at least: answers 200, shape as her frontend expects, no personal data in public ones).
6. **Check:** pytest; every endpoint her `frontend/src/api.js` calls answers without an error on `recruittrack_merged`
   (list any that don't exist).

### Step E: one frontend

1. `package.json`: her dependencies + mine (`react-router`, test packages: `vitest`, `@testing-library/react`, `jsdom`)
   and the `test` script. `vite.config.js`: hers + the `/api` proxy to `http://127.0.0.1:${process.env.API_PORT || 8000}`
   + what my tests need. Drop deployment-only code (`deployCheck`, `__DEPLOYED__`; deployment isn't planned).
   Delete `vite.config.person2.js`.
2. `src/p2/api/client.js`: `authHeaders()` sends `Authorization: Bearer <her token>` (her `getStoredToken()`); on 401
   go to her login page. Her `api.js` uses the proxy (`API_BASE_URL` empty) so everything goes through port 8000.
3. Her `App.jsx`: navigation entries for my pages (Student Experiences, OA & Assessments, Submit Experience for
   student/alumni; Verification Queue, Data Import, Recruitment Intelligence for admin), shown by role. Each page gets
   `login = { role: "admin" | "student" | "alumni", userId }` built from her user. Her "Data Import" opens my Data
   Import page. Remove her old Experiences and Assessments pages from the navigation (files stay). If my pages use
   `react-router` (`Link`, `useNavigate`, `useSearchParams`), wrap the app in a router or replace those uses; say which.
4. Styles: my pages keep their look inside her layout without changing her pages (scope my CSS under a wrapper
   class if it clashes).
5. `src/p2/auth/devLogin.js` is no longer used by any page; my frontend tests use her login state instead.
6. **Check:** `npm test`, `npm run build`, then click through every page as each role.

### Step E2: fixes after the first click-through (added 2 Dec 2026)

1. Admin Panel → Manage Records → Add Placement Drive with an empty Package gave "Request failed (422)": her form sends
   `""` for an empty optional box. `backend/routers/admin.py`: empty optional fields (package, eligibility, drive_date;
   company industry, website, description) become NULL before validation. Her `api.js` shows FastAPI's 422 list
   ("package: Input should be a valid number") instead of "Request failed (422)". Tests in both.
2. Submit Experience: the numeric Drive ID box becomes a dropdown "Company · Role · Year" from her public
   `GET /api/drives-options` (no people in it, so safe for alumni); the value sent is still `drive_id`.
3. Verification Queue: company names in the `companies` table are not flagged as "possible names" (already so; a
   name like "Microsoft" is flagged only while it is not in the table). Test with a real company word.
4. Dashboard greeting: "Welcome, Admin" for the admin account instead of "Welcome, Placement".
5. Person 2's six pages use her design (her classes: page-content, panel, dashboard-filters, filter-select, form-field,
   plain-input, navy primary-button, secondary/success/danger buttons, verify-badge, topic-pill, history-table,
   experience-card, file-dropzone, alert-banner); no in-page big headings (her top bar shows the title);
   `src/p2/styles.css` only adds what she has no class for. Her pages unchanged.
6. `scripts/load_sample_data.py`: her `database/sample_data.sql` (old schema) translated into `recruittrack_merged`
   only (refuses any other database); dry run by default, `--apply` writes; safe to run twice. Experiences through
   Person 2's submit pipeline, the APPROVED ones approved by admin user 1 (trigger → moderation_log). No app_users,
   sources or import_batches from her file.
7. **Check:** `pytest`, `npm test`, `npm run build`, the loader's dry run shown before `--apply`, click-through again.

### Step F: demo and full check

1. `scripts/start_demo.ps1` and `scripts/demo.py`: port 8000, `backend.main:app`, demo users with real hashes,
   the merged databases (`recruittrack_demo` pair stays separate). Update `docs/DEMO_CHECKLIST.md`.
2. Run guide step 9 together, plus Person 1's flow: log in → Dashboard → Companies (+ news) → Placement History →
   Analytics.

### Step G: clean up and hand over

1. Delete `backend/services/auth_stub.py`, `frontend/src/p2/auth/devLogin.js`, `DEBUG_AUTH` from `.env.example`
   (guide step 8: the merge isn't finished while `auth_stub.py` is imported).
2. `README.md`: one "How to run" section for the merged app (root `.env`, `uvicorn backend.main:app --port 8000`,
   `npm run dev`, the SQL load order, the warning about `database/schema.sql`).
3. `CLAUDE.md`: update the current-status section for the merged repo.
4. Human: push `person2-integration` and open a pull request into `person1-fastapi` (or `main`, as agreed with
   Person 1). Person 1 reviews. Nobody pushes to `main` directly.

### Step H: fixes from the full click-through (added 2 Dec 2026)

1. Two tabs: logging in as someone else in a second tab left the first tab showing the old user's menu while its
   requests used the new token. `App.jsx` listens for the `storage` event (and re-checks on focus): token changed ->
   reload the user with `/api/auth/me` and go to the Dashboard; token gone -> login page.
2. Empty Package still gave 422: **not a code bug.** The backend on port 8000 had been started at 18:18 (after Step E,
   without `--reload`) and was still running pre-E2 code; the current code answers 201/NULL. Test with the exact body
   her form sends: `AdminPanel.test.jsx` records it, `backend/tests/data/admin_drive_form_empty_package.json` holds
   it, `test_person1_api.py` posts it. **Restart uvicorn after pulling code** (or use `--reload`).
3. "Example Tech" (company 1 / drive 1) removed from `sql/seed_merged.sql` and from `recruittrack_merged`. The tests
   no longer need it: `conftest.py` makes a throwaway "Pytest Company ..." + drive at start and deletes it at the end.
4. Analytics legend: Selected / Not selected / In progress / Withdrawn (API codes unchanged, translated in the page).
5. Difficulty shown as Easy / Medium / Hard on Person 2's pages (`src/p2/difficulty.js`).
6. Tagger: "DP" tags DSA ("dynamic programming" already did). Redaction experiment output unchanged.
7. Date of the round: empty at start and cleared after every submission (Submit Experience and Recruitment
   Intelligence; the old value carried over), `autocomplete="off"`. The AI suggestions never contain a date.
8. AI suggestion box: no database ids; drive buttons only when the chosen drive is not one of the AI company's drives.
9. Submit Experience and Data Import result boxes use her small labels and pills.
10. Click-through test rows deleted from `recruittrack_merged` (MySQL + MongoDB), after a backup.
11. **Check:** `pytest`, `npm test`, `npm run build`; click-through again after restarting the backend.

### Step I: web search for students (added 2 Dec 2026)

1. New menu item **Company Brief** for every role (admin, student, alumni; an alumnus awaiting approval gets 403), own page
   `frontend/src/p2/pages/CompanyBrief.jsx`. Not a section on Person 1's Companies page: her file stays unchanged.
   The company is picked from a list (`GET /api/intelligence/brief/companies`); the request carries only `company_id`.
2. `POST /api/intelligence/brief` (`backend/services/company_brief.py`): the existing search, then up to 3 of the results
   read and summarised with the existing checks, then ONE combined summary (a last Groq request that sees only our own
   redacted summaries; sentences with a topic/difficulty none of them has, or copied from a page, are dropped), the
   questions of all pages without repeats, the topics (8 labels), and every result listed as a source. Labelled
   "AI summary of public websites — unverified".
3. Shown only, never an experience. MongoDB `company_briefs` = cache per company, 24 hours (TTL index), for everybody.
   MongoDB `brief_usage` = 5 new searches per user per India day, counted in one atomic update (unique (user_id, day)).
   A cached brief costs no search. Groq unreachable/no key/its limit -> not counted. 429 with a clear message at the limit.
4. Admin flow unchanged (`/api/intelligence/search | read | summarise`, store as External post): still admin only.
5. Privacy as before (search sends only the company name; pages redacted before Groq; output redacted again). New: a
   source link is shown only if the address holds no account (`/u/`, `/in/`, `/@name`, ...) and no word our redaction
   takes for a name; otherwise only the website's name is shown.
6. Tests: `backend/tests/test_company_brief.py` (roles, label, cache, expiry, limit, not counted, links, merging, nothing
   personal sent; Groq faked), `CompanyBrief.test.jsx`, `App.test.jsx` (menu for every role).
7. **Check:** `pytest`, `npm test`, `npm run build`; by hand: one real search as a student (uses Groq), the same company
   again (no search used), a 6th new search (message).
