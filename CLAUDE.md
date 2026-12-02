# RecruitTrack — guide for Claude Code

DBMS lab mini project (RVCE, ISE, course CD252IA), done by a team of two.
**I am Person 2.** My teammate (Person 1) builds the core MySQL schema, companies/drives/
applications, dashboard, analytics and the real login. I build experiences, NLP, MongoDB,
sources/verification, assessments, Excel import, voice input, and external intelligence.

One line: a searchable knowledge base of RVCE placement history (company drives, OA/assessment
patterns, outcomes) plus anonymized, moderator-verified interview experiences (typed or voice),
auto-tagged by NLP.

## Current status (2 Dec 2026, merged repo) — read this first
- **This folder is the MERGED repo:** Person 1's GitHub repo `haarshita21/recruittrack`, branch `person2-integration`
  (from `origin/person1-fastapi`). Plan and rules: `INTEGRATION_PLAN.md` (it wins over this file and over
  `docs/MERGE_GUIDE.md`). There, **the human runs every git command** (no commit/push/merge/rebase/reset by Claude).
  My pre-merge project stays as an archive in `C:\Users\mbara\Desktop\projects\recruittrack` (own history, `main` = `05411ad`).
- **Integration steps A–F committed** (latest `67cb1dd` "Step F"), **Step G** (clean-up + hand-over) done, waiting for
  the human's commit. Result: one FastAPI app `backend/main.py` (port 8000) with both halves; one schema
  `sql/schema.sql` (report schema + `app_users.account_status`) + `person2_tables.sql` + `person2_programs.sql` +
  `seed_merged.sql`; databases `recruittrack_merged` (MySQL + MongoDB), demo `recruittrack_merged_demo`; Person 1's
  token login (`Authorization: Bearer`) for everything via `backend/services/auth.py` (`get_current_user`, `require_role`);
  one React app (Person 1's shell, my pages in `frontend/src/p2/`, Vite proxy `/api` → 8000).
  `auth_stub.py`, `devLogin.js` and `DEBUG_AUTH` are deleted; only the tests use X-Debug headers (override in conftest).
- **Never run `database/schema.sql`** (Person 1's old schema, DROP TABLE on every table). Never load `dev_stubs.sql` or
  `migrate_*.sql` into the merged databases. Never touch `recruittrack` / `recruittrack_demo` from this folder.
- **Tests (Step G):** 933 backend passed (2 Whisper tests skipped, opt-in), 180 frontend passed, build ok.
- **Step H (fixes from the click-through, INTEGRATION_PLAN.md) done, waiting for the human's commit:** 939 backend
  passed, 187 frontend passed, build ok. "Example Tech" is gone from the dev data; tests make their own throwaway
  drive (`conftest.py`). The backend on :8000 must be restarted to run current code (it had been running pre-E2 code).
- **Step I (company brief: web search for students, INTEGRATION_PLAN.md) built, waiting for the human's check + commit:**
  `services/company_brief.py`, `POST /api/intelligence/brief`, `GET /api/intelligence/brief/companies`, page "Company Brief"
  (every role). Cache 24 h (Mongo `company_briefs`, TTL) and 5 new searches/user/day (Mongo `brief_usage`). Not yet called for real.
- **Still pending:**
  - *Hand-over (human):* push `person2-integration`, open a pull request into `person1-fastapi` (or `main`, as agreed);
    Person 1 reviews. Nobody pushes to `main` directly.
  - *Pre-demo checks:* try "Suggest structure (AI)" once for real; go through `docs/DEMO_CHECKLIST.md`; Workbench
    auto-commit ON; change the MySQL password and `MYSQL_URL`; new backup (`scripts\backup.py`) copied to a USB stick.
  - *Excel import test:* import one file saved by real Excel (so far only openpyxl-written files were tested).
    Person 1's `sample_imports/*.xlsx` are for her importer (not in the app) and don't fit my template.
  - *Old docs:* `docs/DEPLOYMENT.md` and the "Status (as of 25 Nov 2026)" section below describe the pre-merge setup
    (dev_stubs, header login, `recruittrack` databases).
  - *Report (mine):* rewrite `docs/FINAL_REPORT_SECTIONS.md` in my own words and fill the [ADD] places (incl. B.6: were the
    facts in the web-search summaries correct? Not recorded yet).

## How to work with me
- Explain every change in plain words. I must defend all of it in a viva, so tell me *why*,
  not only *what*.
- Be honest. If something would be questioned in the viva, or contradicts the synopsis/SRS, say so.
- Run the tests after changing code. When I paste an error, fix that exact error first.
- Claude may commit locally after each step, once all tests pass and I've confirmed the manual check.
  Never push. Never commit `.env`.
- Small steps. Finish and verify one step before starting the next.
- I'm on Windows with PowerShell. Give commands in PowerShell syntax (for example `Invoke-RestMethod`, not curl).

## Running things (always from the project root)
```
.venv\Scripts\activate
uvicorn backend.main:app --reload --port 8000  # merged app (INTEGRATION_PLAN.md): http://localhost:8000
python -m pytest -q                            # runs backend/tests (pytest.ini sets pythonpath)
```
Frontend (second terminal, backend must be running):
```
cd frontend
npm install        # once
npm run dev        # http://localhost:5173 (Vite proxies /api to :8000 from step E on)
npm test           # Vitest (API client tests)
npm run build      # production build into frontend/dist
```
Backup of the development data (MySQL `recruittrack_merged` + MongoDB `experiences`; never the demo database):
```
python scripts\backup.py                  # writes backups\recruittrack_merged_<date>_<time>_* (git-ignored)
python scripts\backup.py --list
python scripts\restore.py latest --check  # can it be restored? changes nothing
python scripts\restore.py latest          # REPLACES the current data; close uvicorn first; asks for confirmation
```
Claude: never run a restore without --check unless I ask for it in that message.
Health check: `GET http://localhost:8000/api/health` should show mysql ok and mongodb ok.
Interactive API docs (try every endpoint in the browser): http://localhost:8000/docs
Root `.env` holds `MYSQL_URL` (mysql+pymysql://.../recruittrack_merged), `MONGO_URI`, `MONGO_DB=recruittrack_merged`,
`SECRET_KEY`, `SEED_*_PASSWORD`. Never print or commit it. Full setup (SQL load order): `README.md` "How to run".

## Git
- Merged repo: remote `origin` = Person 1's GitHub repo; branch `person2-integration`. In this folder the human runs
  every git command and makes every commit (INTEGRATION_PLAN.md). Never commit `.env`.
- Hand-over: the human pushes `person2-integration` and opens a pull request; nobody pushes to `main` directly.

## Stack (actually used in code)
FastAPI + uvicorn (Pydantic request models, CORSMiddleware), SQLAlchemy Core with `text()` and PyMySQL
for MySQL, PyMongo for MongoDB, spaCy 3.8.18 + en_core_web_sm 3.8.0, pytest + httpx (FastAPI TestClient).
faster-whisper (local speech-to-text; decodes audio with PyAV, which bundles FFmpeg's libraries, so no separate
FFmpeg install). Pinned `av<19`: av 19 removed an argument faster-whisper 1.2.1 still uses.
openpyxl + defusedxml (Excel import). React + Vite (frontend).
Decided 25 Nov 2026: **switch from Flask to FastAPI** (matches the SRS) and **use Whisper (faster-whisper)
for speech-to-text**. Person 1 must agree to FastAPI, because we share one backend.
Rejected on purpose (don't add): Kafka, Redis (unless we really cache), PostgreSQL JSONB as "NoSQL",
HTML scraping libraries.

## Code conventions
- Imports use the `backend.` prefix (`from backend.database.mysql import get_engine`).
- Each feature is a FastAPI `APIRouter` in `backend/routes/`, registered with one `app.include_router(...)`
  line in `backend/main.py` (merged app; `backend/app.py` is Person 1's unused Flask app).
- Request bodies are Pydantic models. Use plain `def` endpoints (not `async def`), because SQLAlchemy and
  PyMongo here are synchronous. Return errors with `HTTPException(status_code, detail)`.
- **Always use parameterized SQL** (`text("... WHERE id = :id")`, params dict). Never build SQL with f-strings.
- Role checks use a dependency named exactly `require_role(...)`, used as
  `user = Depends(require_role("admin"))`, from `backend/services/auth.py` (Person 1's Bearer token; role and
  account_status read from `app_users`; inactive alumni → 403). The header stub `auth_stub.py` was deleted in Step G.
- Experience text is stored **only after redaction** (`tag_experience()` → `cleaned_text`).
  Public output shows "ISE student, 2026 batch", never a name.

## File ownership (avoid merge conflicts)
- Mine: `routes/experiences.py, assessments.py, sources.py, intelligence.py, imports.py`, `backend/nlp/`,
  `backend/services/` (except real auth), `sql/person2_tables.sql`, my frontend pages
  (OA & Assessments, Student Experiences, Recruitment Intelligence, admin Data Import / Verification Queue).
- Person 1: `sql/schema.sql`, companies/drives/applications/students/dashboard/analytics routes, auth.
- **Don't edit Person 1's schema.sql.** If my code needs a column changed, write it down for me to ask them.
- `sql/dev_stubs.sql` is a temporary stand-in for Person 1's tables. Stop using it once their schema exists.

## Data model
ER: Company 1:N Placement_Drive; Drive 1:N Assessment; Drive 1:N Application; Student 1:N Application;
Drive 1:N Student_Experience; Student 1:N Student_Experience (partial, student_id NULL for external items);
Source 1:N Student_Experience.

MySQL tables: companies, placement_drives (UNIQUE(company_id, year, role)), students (first/middle/last name,
branch, graduation_year, public_profile_url), applications, assessments, assessment_topics (multivalued → own
table, 1NF), sources, student_experiences, app_users (role: admin | student | alumni), import_batches,
later testimonial_submissions and a moderation log.

**Reference schema:** `docs/recruittrack_schema_and_data.sql` (full-project schema + sample data from the mid-term
report; report queries Q1-Q7 in `docs/recruittrack_report_queries.sql`). Our SQL files were aligned to it on
25 Nov 2026 (`sql/migrate_align.sql` for existing DBs). Deliberate differences, keep them:
`student_experiences.created_at` (ours, report lacks it); both indexes `(drive_id, moderation_status)` [report] and
`(moderation_status, drive_id)` [ours]; `moderation_log.old_status` is NOT NULL in ours (report allows NULL;
the trigger always writes an old status). Both use ENUM for the statuses. `app_users` uses `email` + `password_hash` (no username).
`experience_date` is NOT NULL, so the API requires it. `applications` uses `outcome` (last round reached) +
`final_status`, as in the report.

Assessment tables (from our ER diagram; Drive 1:N Assessment, no attributes on the relationship). Currently
stubs in `sql/dev_stubs.sql`:
- `assessments(assessment_id INT PK AUTO_INCREMENT, drive_id INT NOT NULL FK -> placement_drives(drive_id),
  round_no INT NOT NULL CHECK (round_no >= 1), UNIQUE (drive_id, round_no) [added 25 Nov 2026; not drawn in the
  ER diagram, explained in the viva], type VARCHAR(50) NOT NULL ('Online Test', 'Technical Interview', 'HR Interview', 'Group Discussion', ...),
  duration INT NULL (minutes), difficulty_level ENUM('easy','medium','hard') NULL,
  platform VARCHAR(50) NULL (free text: HackerRank, Mettl, AMCAT, In-person, ...),
  question_count INT NULL CHECK (question_count >= 0))`
- `assessment_topics(assessment_id INT FK -> assessments ON DELETE CASCADE, topic VARCHAR(30)
  CHECK (topic IN the 8 frozen NLP labels), PRIMARY KEY (assessment_id, topic))`: "topics" is a multivalued
  attribute split out for 1NF. Same labels as the NLP tagger, so assessment and experience topics can be
  compared in one topic-counts endpoint.
- View `v_assessment_details` (in `sql/person2_programs.sql`): assessments + drive + company + topics
  (GROUP_CONCAT), used by all /api/assessments endpoints.

My tables:
- `sources(source_id, source_type ENUM(placement_cell, student, external), source_url, collection_date,
  verification_status ENUM(unverified, corroborated, verified, rejected))`
  **Decided 25 Nov 2026: each student submission creates its own source row (kept on purpose).**
  Viva answer: a Source records where information came from. Each student submission is its own
  provenance, so for student posts it is 1:1. But one placement-cell document or one external post can
  back many experiences: that is the 1:N in the ER diagram. Source credibility (verification_status) is
  judged separately from approving each post (moderation_status).
- `student_experiences(experience_id, drive_id NOT NULL, student_id NULL, source_id NOT NULL, round_name,
  experience_date, moderation_status ENUM(pending, approved, rejected), moderated_by NULL, moderated_at NULL,
  created_at)`.
- `moderation_log(log_id, experience_id, old_status, new_status, changed_by NULL, changed_at)`: written only by
  the trigger `trg_experience_moderation_log`; no foreign keys so the audit outlives the rows.
  `moderation_status` lives in **MySQL**, not Mongo, so the audit trigger and approval transaction work.

MongoDB `experiences` collection, linked by the MySQL `experience_id` (unique index):
`{experience_id, input_mode: text|audio|live, text (cleaned only), topics, topic_counts, question_types, created_at}`
Validated by the report's `$jsonSchema` (section 2.2), `EXPERIENCES_VALIDATOR` in `database/mongo.py`, installed by
`ensure_indexes()` (collMod if the collection exists, create_collection otherwise): required experience_id (number),
input_mode (enum), text (string), topics (array of the 8 labels); question_types must be an array.

Frozen NLP labels. Topics: DSA, DBMS, OOP, Operating Systems, Computer Networks, Projects, Aptitude, HR.
Question types: Coding, Conceptual, Project-based, Behavioural, Aptitude.

### Submit flow (key viva point: keeping two databases consistent)
1. validate input and run `tag_experience`
2. open a MySQL transaction and insert into `sources` and `student_experiences` (not committed)
3. insert the Mongo document using the new `experience_id`
4. commit MySQL
If step 3 or 4 fails: roll back MySQL and delete the Mongo document.

## Status (as of 25 Nov 2026)
Done:
- Setup: venv, requirements (FastAPI, uvicorn, httpx; Flask removed), `.env`, `.env.example`, `config.py`
  (incl. `CORS_ORIGINS`), `database/mysql.py` (`get_engine`), `database/mongo.py` (`get_mongo_client`,
  `get_mongo_db`, `get_experiences_collection`, `ensure_indexes`), `/api/health` (ok for both).
- **FastAPI conversion:** `app.py` (FastAPI + CORSMiddleware limited to `CORS_ORIGINS`, lifespan calls
  `ensure_indexes()` in a try/except), all routes are APIRouters.
- `backend/nlp/tagger.py`: word-boundary matching, redacts email/URL/phone/USN/PERSON names (algorithm-name
  allowlist), lazy spaCy load, 10,000-char cap. Phone regex also accepts "98765 43210" / "+91 98765 43210".
- **Step 5 (experiences API) built:** `sql/dev_stubs.sql` (companies.name, drives, students, app_users with
  `student_id`; seed: drive 1, user 1 = admin, user 2 = alumni linked to student 1 ISE 2026),
  `sql/person2_tables.sql` (sources, student_experiences, index (moderation_status, drive_id)),
  `services/auth_stub.py` (`require_role`, works only when `DEBUG_AUTH=1`; never set it on Render),
  `routes/experiences.py` (POST 201 alumni/admin with the 4-step two-database flow; public GET approved only,
  filters drive_id/topic/limit; PATCH /{id}/status admin, pending only, 404/409), `docs/api_contracts.md` updated.
  Both SQL files are loaded in the local MySQL. Mongo collection is `experiences` (unique index on experience_id,
  index on topics). Demo experience #1 (approved) is in both DBs.
- Step 5 manual check done 25 Nov 2026 (submit/list/approve/409, and the wrong-Mongo-port rollback: 503,
  row counts unchanged, AUTO_INCREMENT skipped one id).
- **Step 6 built, manual check done 25 Nov 2026 (API flow + Workbench trigger/transaction), committed on
  `p2/step6`.** Viva demo script: `sql/demo_trigger_transaction.sql` (self-contained, re-runnable in Workbench).
  `student_experiences.moderated_by/moderated_at` (FK to app_users), `moderation_log` table (no FKs on purpose),
  `sql/migrate_step6.sql` (one-time ALTER for DBs made before Step 6; already run locally),
  `sql/person2_programs.sql` (trigger `trg_experience_moderation_log`, AFTER UPDATE, logs status changes with
  NEW.moderated_by). PATCH /status is the approval transaction (UPDATE + trigger's log row commit together;
  unknown admin id → 401). New: GET /api/experiences/pending (admin, oldest first), GET /api/experiences/{id}/history
  (admin), `routes/sources.py` (GET /api/sources with experience/approved counts; PATCH /{id}/verification, any
  change allowed, does not touch moderation). Public GET items now include `source_verification`.
  SQL load order: dev_stubs → person2_tables → person2_programs.
- **Step 7 built, manual check done 25 Nov 2026, committed on `p2/step7`:** stub `assessments` (incl. `round_no`)
  + `assessment_topics` with made-up demo seed (companies 1-2, drives 1-3, assessments 1-7) in `sql/dev_stubs.sql`;
  `sql/migrate_step7.sql` (one-time: adds round_no and backfills it with ROW_NUMBER() per drive; already run locally);
  view `v_assessment_details`; `routes/assessments.py`, public GETs with optional company_id/year filters:
  /patterns (rounds per drive, ordered by round_no), /topic-counts (MySQL assessment topics vs MongoDB approved-experience topics via
  an aggregation pipeline), /platforms, /difficulty (AVG ignores NULL). `docs/api_contracts.md` updated.
- **Step 9 (voice, part 1: audio upload) built (branch `p2/step9`, not committed yet: waiting for my manual
  check):** `services/stt.py` with `transcribe(audio_bytes, content_type="audio/webm") -> str`, switched by
  `STT_BACKEND=local|groq` (read per call). local = faster-whisper (`WHISPER_MODEL`, default base, CPU int8,
  lazy-loaded once; audio passed as io.BytesIO). groq = httpx POST to Groq's OpenAI-compatible
  /audio/transcriptions (`GROQ_API_KEY`, `GROQ_STT_MODEL` default whisper-large-v3); built, never called in tests.
  `routes/transcribe.py`: POST /api/transcribe (alumni/admin), audio as the RAW body (multipart would spool >1 MB
  to a temp file on disk), 415/413/400/502/503 mapped; returns {transcript, input_mode: "audio"}. The user
  reviews it, then submits via POST /api/experiences with input_mode "audio" (same redaction + 2-DB flow).
  Errors: only a PyAV decode error counts as "bad audio" (400); other exceptions are server bugs (500).
  Accuracy: both backends get `language="en"` and a domain vocabulary prompt (`VOCAB_PROMPT`: RVCE, HackerRank,
  Mettl, AMCAT, OA, HR round + the tagger's TOPIC keywords, deduplicated) as `initial_prompt` / Groq `prompt`.
  Whisper keeps only ~223 prompt tokens (it drops the START); the prompt is 205. After changing keywords, run
  `$env:RUN_WHISPER = "1"; python -m pytest -q` (checks the real token count). Prompts can make Whisper echo
  prompt words on unclear audio; vad_filter reduces this. **Accuracy upgrade: set `WHISPER_MODEL=small`**
  (more accurate, slower, ~480 MB download; `base` is the default).
  First voice check (25 Nov 2026) heard "SQL joins" as "esquival joints" and stored an unredacted first name and
  a "98-765-43210" phone number; that test row (#683) was deleted. Phone regex fixed: 10 digits starting 6-9,
  at most one space/hyphen/dot between any digits, optional +91 or 0.
  Committed 1a236a2, merged into main.
- **Step 10 (frontend skeleton + Submit Experience page), committed, merged into main:** `frontend/` written by
  hand (no `npm create vite`): React 19, React Router 8 (`BrowserRouter`/`Routes` from "react-router"), Vite 8,
  Vitest. `src/api/client.js` = the only place that calls the backend (VITE_API_URL, dev-login headers, readable
  errors incl. 422 lists, status 0 = backend down). `src/auth/devLogin.js` = DEV ONLY X-Debug-Role/User switcher
  (replace with real login). Hooks: `useRecorder` (MediaRecorder -> Blob -> /api/transcribe as raw body),
  `useSpeechRecognition` (Web Speech API, en-IN, interim text; hidden button if unsupported).
  `pages/SubmitExperience.jsx`: drive id (number field until a drives endpoint exists), round, date, one text
  box that is also the transcript review box; input_mode = last voice method used (audio/live), else text;
  clearing the box resets to text. Manual check 25 Nov 2026: backend connected, a TYPED submission was stored
  (input_mode text), 401 shown when not logged in. 1 Dec 2026: website RECORDING tested (#960 stored as audio).
  LIVE speech tested 1 Dec 2026 (#1075 stored as live; Network tab: no transcribe request, payload input_mode live).
  Frontend voice submission (recorded + live) is therefore manually tested. An earlier row (#1039) was stored as
  audio and reported as live speech: not reproducible, cause unknown (most likely a recording on that page first).
  Fixed on `p2/live-label`: words not yet final when Stop was pressed were lost (`useSpeechRecognition.js`).
  All voice test rows were deleted. Not done:
  Vercel SPA rewrite (vercel.json) for deep links.
- **Step 10b (admin Verification Queue page): manual check done 1 Dec 2026, committed on `p2/step10b`, merged into
  main.** Reject + 409 checked on #1146 and Approve on #33 (clicked instead of #1147, which had the same text; one
  audit row each, confirmed in MySQL). #33 is therefore approved. `/admin/queue` (`pages/VerificationQueue.jsx`, `components/QueueItem.jsx`, `components/HighlightedText.jsx`).
  No backend change: uses GET /pending, PATCH /{id}/status, GET /{id}/history. Pending items normally have an empty
  history (the trigger logs changes only), so a decided item stays on screen with its new audit row until refresh.
  Role message is for usability; the backend's 401/403 is the real protection. Limits: an admin can't edit the text
  (a leaked name means Reject), and a decision can't be undone through the website.
- **Step 11b (web search): manual check done 1 Dec 2026 (#3324, #3663 + real Groq calls, rows deleted; 5 of 5 pages summarised; whether
  every fact was right is NOT recorded), committed on `p2/step11b`, merged into main. The 9c protection has no real call yet:** `services/web_search.py`,
  POST /api/intelligence/search | read | summarise, `/admin/intelligence`, `src/copied.js`, `scripts/check_web_search.py` (real call).
  groq/compound was shut down 21 Sep 2026, so `browser_search` (`GROQ_SEARCH_MODEL`, default gpt-oss-120b: limits count per model)
  + strict JSON without tools (gpt-oss-20b). URLs only from `executed_tools[].search_results.results`; the model answers with
  numbers; read() only with our HMAC token. Real search 1 Dec 2026: works with the free key, 5 of 5 relevant, EMPTY content. The
  page reads 1 result automatically (a 2nd, other website, if that fails) and pre-fills an empty form. External posts store only a
  summary (<= 1000 characters, 10 questions of 200; AI summary refused if 10 words in a row are copied; pasted post never submitted).
  Diagnosis 1 Dec 2026 (real run): pages ARE read; the summary step failed: 400 json_validate_failed = the model stops after the list of
  questions (strict mode doesn't prevent it) -> `failed_generation` is checked field by field, defaults, one retry at 0.4, list last
  (`typical_questions`); 422 = our checks (reason in the log). Doubtful sentences are dropped, not the whole summary. /api/structure (9c)
  has the same protection (`failed_generation` in structure.py; only `cleaned_text` is indispensable).
  Topics: model AND tagger must find them on the PAGE, ticked by the admin, stored with the tagger's (`save_experience(topics=)`).
  `possible_names` ignores `nlp/data/common_words.txt` (no names in it, tested) and problem titles (`is_title`).
  Limit: an admin can type copied text into the summary.
- **Documents (committed on `p2/final-docs`, merged into main; I rewrite the report sections in my own words):** `docs/MERGE_GUIDE.md` (rehearsed in a copy with
  the report schema and a stand-in token login; website login not rehearsed), `docs/FINAL_REPORT_SECTIONS.md`, `docs/VIVA_QA.md`,
  `scripts/redaction_experiment.py` (numbers in the report; never change its sentences to improve them). Fixed on the way:
  `sql/demo_trigger_transaction.sql` lacked `experience_date` and failed with error 1364 (since the alignment).
- **Step 11 (Recruitment Intelligence, minimal): manual check done 1 Dec 2026 (#2916 + real Groq call, rows deleted), committed on `p2/step11`, merged into main:**
  `routes/intelligence.py` (companies from `sp_fallback_companies`; store one external post), page `/admin/intelligence`
  (`pages/RecruitmentIntelligence.jsx`), `src/sources.js` ("External, unverified"). No scraping, the URL is never opened.
  Reuses `save_experience()` (taken out of `create_experience`), /api/structure for AI suggestions (the admin reviews them
  BEFORE submitting, because the queue can't edit) and the Verification Queue. Source external/unverified, student_id NULL. The same
  URL keeps ONE source row (Source 1:N in the ER) and its credibility; a source marked rejected is refused. The URL is
  shown to admins only (it can identify the author). Once one post is approved, the company leaves the list: the
  procedure counts approved external posts too. `experience_date` = date of the round, or of the post if unknown. Not
  recorded: which admin added a post. Topic chart counts external posts and says how many.
  New redaction: links without https:// and u/reddit_names. Programming languages (`LANGUAGES` in tagger.py: Java, Python, Ruby, Kotlin,
  Swift, Go, Rust, Scala, Perl) are never redacted, also in "Core Java" / "Java Spring Boot" (spaCy took them for people); any
  other word next to them ("Ruby Rao") makes it a name again. A person called just "Ruby" is not redacted but always flagged.
- **Step 8 (Excel import) built against the report schema; manual check done 1 Dec 2026 (batch 95, rows deleted), committed on
  `p2/step8`, merged into main. NOT checked: a file saved by real Excel (the test files were written by openpyxl):**
  `services/import_file.py` (template + reading + one cell), `services/import_rules.py` (rules between rows, INSERTs),
  `routes/imports.py` (template / preview / confirm, admin only), table `import_batches` (in `person2_tables.sql`; NOT in the
  report schema), page `/admin/import` (`pages/DataImport.jsx`, `components/ImportSheet.jsx`). openpyxl only, no pandas
  (pandas guesses types: "NA" -> missing, ints -> floats); defusedxml against XML entity tricks. Raw body, so no
  python-multipart. Preview runs in a READ ONLY transaction. Confirm re-checks everything (token = fingerprint of file +
  preview result), one import at a time (GET_LOCK), one transaction, all or nothing. Stored rows are never changed.
  Students have no unique key in the schema (no USN): recognised by name + branch + year, told apart by
  public_profile_url; unclear -> error. Limits: a namesake already stored without a URL is taken for the same person
  (the preview shows it); no undo on the website and no link from imported rows to their batch; text is NOT redacted
  (admin data, real student names); loads whole tables to check, fine for a few thousand rows.
  Existing databases need `import_batches`: re-run `sql/person2_tables.sql` (done locally); demo database: `-Reset`.
- **Backup/restore (manual check done 1 Dec 2026: empty input refused, no backup or data change, confirmed in both databases; "no" and Ctrl+C covered by tests; committed on `p2/backup`, merged into main):** `scripts/backup.py`, `scripts/restore.py`.
  mysqldump (trigger, view, procedure included) + one JSON line per document (PyMongo, mongoexport-style: mongoexport
  isn't installed) + counts and checksums. Restore compares checksums, test-loads into a scratch database, backs up the
  current data (`_before_restore`), shows what would change per table, needs `REPLACE MY DATA` typed exactly, ignores
  Ctrl+C only while data is being replaced, refuses while a backend runs. Not one atomic step
  across both databases; if it stops half-way, restore the `_before_restore` backup. A restore puts
  AUTO_INCREMENT counters back (the one exception to "used ids are never reused"). First real restore 1 Dec 2026, by
  accident (the project name was typed); verified identical. Backups are on the same disk:
  copy them to a USB stick.
- **Demo day (manual check done 1 Dec 2026, including offline; committed on `p2/demo`, merged into main):** `scripts/start_demo.ps1 [-Reset]`,
  `scripts/demo.py` (reset/check/queries/serve/warm), `scripts/demo_data.py`, `sql/demo_day.sql`, `docs/DEMO_CHECKLIST.md`.
  Separate databases `recruittrack_demo` (MySQL + MongoDB) with the report's sample data, so Q1-Q10 equal the report
  (tested against the .docx). Reset refuses every other name and other computers. `/api/health` says `demo`; the website
  then shows "Demo data: synthetic, for illustration only" on every page. Half-demo configurations refuse to start.
  Groq/internet problems only warn. Demo server: STT_BACKEND=local, Whisper offline (HF_HUB_OFFLINE).
- **Step 10d (OA & Assessments page): manual check done 1 Dec 2026, committed on `p2/step10d`, merged into main:** public
  `/assessments` (`pages/Assessments.jsx`, `components/TopicChart.jsx`), company/year filters in the URL, all four
  Step 7 endpoints; no backend change. Topic bars: one scale, every number as text, colour-blind-checked pair.
- **Step 9c (AI suggestions, teammate's idea): manual check done 1 Dec 2026, committed on `p2/step9c`, merged into main:**
  `services/structure.py`, `routes/structure.py` (POST /api/structure), button on the Submit page. Redact -> replace
  remaining name-like words with [W1]-placeholders -> Groq `openai/gpt-oss-20b` (strict JSON schema; `GROQ_LLM_MODEL`;
  llama-3.3-70b was shut down for free users 16 Aug 2026) -> strict check -> put words back -> redact again. Stores and
  logs nothing. Company must be in our table, else "unknown"; the student picks the drive. `questions` + `difficulty`
  are optional fields in MongoDB only (no MySQL column; the report's validator allows extra fields).
  Free limits (checked 1 Dec 2026): 30 requests/min, 1,000/day, 8,000 tokens/min. Tests never call Groq (conftest blocks
  it). Real call + website checked 1 Dec 2026 (#1955). Markers such as [NAME REDACTED] are never redacted or hidden
  again (`outside_markers` in tagger.py), and the model drops contact-detail sentences. Turn on Zero Data Retention.
- **Deployment preparation (OPTIONAL, not planned; committed on `p2/deploy-prep`, merged into main):** `docs/DEPLOYMENT.md`
  (steps, env vars, measured memory), `render.yaml`, `frontend/vercel.json`, `requirements-prod.txt` (pinned, no
  faster-whisper/av; `requirements.txt` = prod + local extras). `MYSQL_TLS=1` = verified TLS for Azure. Vercel builds
  stop without a valid `VITE_API_URL`. Memory protection, because 512 MB was exceeded under load:
  `services/body_limit.py` (25 MB audio / 1 MB other, counted while reading; 2 recordings at once, else 503) and one
  spaCy text at a time (lock in tagger.py). MySQL/Mongo unreachable -> 503 instead of 500 (app.py).
  The debug login is refused on Render and not built into the Vercel site. Measured on Linux, 512 MB enforced: 82 MB start, 191 MB with spaCy, 305 MB worst tested. Nothing deployed yet.
- **Step 10c (Student Experiences page): manual check done 1 Dec 2026, committed on `p2/step10c`, merged into main:**
  public `/experiences` (`pages/StudentExperiences.jsx`, `src/topics.js`), filters kept in the URL. Backend: optional
  `company_id` on GET /api/experiences; GET /api/experiences/companies (only companies with approved posts; the exact
  opposite of `sp_fallback_companies`, tested). Not under /api/companies, so it can't clash with Person 1.
  Limits: newest 100 only, no paging; company names in the dropdown come from Person 1's `companies` table.
- **Queue confirmation (manual check done 1 Dec 2026, committed, merged into main):** item number in
  each card heading; Approve/Reject ask inside the card first (Cancel first and focused, so a double click can't
  confirm). Reason: #33 was approved instead of #1147 (same text) on 1 Dec 2026.
- **Round-name redaction fix (committed on `p2/step10b`, merged into main):** spaCy turned "Queue test" and "Telephonic
  Screening" into "[NAME REDACTED]". `redact_round_name()` uses regexes + titles ("Mr. Sharma") + the first-name list,
  no spaCy. Limit: lone surnames and unlisted names in a round name are kept; the moderator checks. A round name over
  100 characters after redaction is 422.
- **Voice-test fixes (committed on `p2/voice-fixes`, merged into main; manual check 1 Dec 2026: role check and date
  picker confirmed by me, API 422 output seen; live speech tested later, see Step 10):** future
  `experience_date` -> 422 (Pydantic validator, "today" = India time because Render runs on UTC; not a MySQL CHECK,
  which can't use CURDATE()) and refused in the form; `possible_names` no longer uses spaCy's stop-word list,
  reports hyphenated words whole ("Front-up") and always flags "Will"/"Sunny"; Record/Live buttons disabled without
  an alumni/admin role ("Choose a role in the top bar first"), stopping always allowed. New frontend page tests
  (`SubmitExperience.test.jsx`, jsdom + Testing Library, fake mic/speech/backend).
- **Step 9a (names) + 9b (live speech docs): manual check done 25 Nov 2026, committed 2302209, merged into main:**
  see "Names" under Not done yet. 9b: no backend change; `input_mode: "live"` documented in api_contracts.md,
  with the privacy fact that Chrome/Edge send live-speech audio to Google/Microsoft, not to us.
- **Step 8a (committed 959c7c2 + demo 708342a, merged into main):** stored procedure
  `sp_fallback_companies()` in `sql/person2_programs.sql` = report Query 6 (companies with no approved experience
  in any drive; NOT EXISTS correlated subquery). Workbench: `CALL sp_fallback_companies();`.
  Tests in `test_procedures.py` (incl. "same result as Q6 read from docs/recruittrack_report_queries.sql").
- **Schema alignment (committed f11e8fe, merged into main):** `sql/dev_stubs.sql`
  and `sql/person2_tables.sql` match the report schema (see Data model), `applications` stub added,
  `sql/migrate_align.sql` run locally (existing experiences got `experience_date = DATE(created_at)`; users got
  `<username>@recruittrack.test` and a placeholder hash). POST /api/experiences now requires `experience_date`.
  `applications` uses `outcome` (renamed locally from an earlier stage_reached; table was empty). MongoDB
  `$jsonSchema` validator from the report installed via `ensure_indexes()`.
- Tests: `test_tagger.py` (4) + `test_tagger_extra.py` (8) + `test_experiences_api.py` (10) +
  `test_moderation_api.py` (11) + `test_sources_api.py` (5) + `test_assessments_api.py` (10) +
  `test_mongo_validator.py` (7) + `test_procedures.py` (5) + `test_transcribe_api.py` (13 + 2 opt-in);
  `test_tagger_extra.py` now 15 + `test_names.py` (47) + 1 queue test + 3 date tests + 2 round-name API tests + `test_public_list_api.py` (7) + `test_deploy.py` (7) +
  `test_protection.py` (8) +
  `test_structure.py` (85), `test_names.py` now 195 + `test_demo.py` (21) + `test_backup.py` (32) + `test_imports_api.py` (106) + `test_intelligence_api.py` (50) + `test_web_search.py` (223) = 821 passing, 2 skipped
  (frontend: 175 passing). The skipped ones load real Whisper:
  run with `$env:RUN_WHISPER = "1"`.
  Shared fixtures in `tests/conftest.py`. The API tests use the real local DBs, clean up after themselves
  (incl. moderation_log), and skip if the DBs/tables/trigger/view are missing. The assessments tests build
  their own throwaway company, so they don't depend on seed data.

Not done yet:
- Known trigger limit: a status change made outside the API without setting moderated_by logs whatever id is
  already on the row (NULL for a pending row). Through the API this can't happen.
- Workbench: make sure Query > Auto-Commit Transactions is ON (`SELECT @@autocommit;` = 1) before a demo,
  or changes are not saved and an open transaction can block the API.
- The automated rollback test only covers "Mongo insert fails"; "MySQL commit fails after Mongo was written" is
  not covered by a test.
- Deployment: `ensure_indexes()` runs `collMod`/`create_collection`, which a plain readWrite MongoDB user may not
  be allowed to do. On Atlas, give the app's user dbAdmin on `recruittrack` (or install the validator once by
  hand), and check the startup log for "Could not create MongoDB indexes".
- Git: local repo, no remote. `main` has Steps 5-7, 8a, 9, 10, schema alignment, voice-test, live-speech and round-name fixes, 10b, queue confirmation, 10c, 10d, deployment preparation, 9c, demo day, backup/restore (Step 8,
  Excel import, Step 11 and 11b: merged too). Start each new step on its own branch.
- Names (Step 9a): spaCy alone missed lone first names ("Priya asked"). Now two layers: (1) redaction =
  spaCy PERSON first (full names as one piece), then `backend/nlp/data/first_names.txt` (~375 Indian + common
  English first names; whole words, any case); (2) human review = `possible_names` in the moderation queue.
  Known limits: names not in the list and not flagged can still slip through (the admin is the last check);
  ambiguous words are deliberately NOT in the list (Ram/RAM, Dev, Deep, Harsh, Sunny, ...) and are usually redacted
  by spaCy or flagged, but May/June/April as names are NOT flagged (months); "Adam" is on the
  course-content allowlist (Adam optimizer), so a person named Adam is never redacted or flagged.
  Fixed on the way: spaCy labelled "RVCE" and "Mettl" as PERSON and redacted them; `DOMAIN_TERMS` (tagger.py,
  also the Whisper prompt's extra vocabulary) are now never redacted.
- Voice, accuracy not verified yet: tests only prove the pipeline (silence -> "", garbage -> 400). Real speech
  accuracy is checked by hand. The Groq path has never been called for real; verify it (and Groq's current
  model name and free limits) before deploying.
  Still ask Person 1 about a shared repo.
- ER diagram (`docs/er_diagram.jpeg`) not updated on purpose. Tables have three extra columns, explained in the
  viva: drive_date (recruitment_month is derived from it), moderation_status, source_type. round_no and
  experience_text-in-MongoDB are also explained, not drawn.
- Optional cleanup: an empty, unused Mongo collection `student_experiences` exists (safe to drop in Compass).

## To ask Person 1
- My code depends on these columns of their tables (names must match, or tell me and I change my code):
  - `companies(company_id, name)`
  - `placement_drives(drive_id, company_id, year, role)`
  - `students(student_id, branch, graduation_year)`
  - `assessments(assessment_id, drive_id, round_no, type, duration, difficulty_level ENUM('easy','medium','hard'),
    platform, question_count CHECK >= 0)` (exact names and types as in the Data model section).
    `round_no INT NOT NULL`, UNIQUE (drive_id, round_no), CHECK (round_no >= 1): already in the report schema;
    not drawn in the ER diagram (explained in the viva). Existing DBs: `sql/migrate_step7.sql`.
  - `assessment_topics(assessment_id, topic)`, PK (assessment_id, topic), ON DELETE CASCADE, and
    CHECK (topic IN the 8 NLP labels). The CHECK matters: my topic-counts endpoint compares these with
    experience topics.
  - My view `v_assessment_details` reads `assessments`, `assessment_topics`, `placement_drives`, `companies`.
  - `app_users(user_id, email, password_hash, role ENUM('admin','student','alumni'), student_id NULL → students)`
    (as in the report schema). `student_id` is how a login maps to "ISE student, 2026 batch".
  - The report schema (`docs/recruittrack_schema_and_data.sql`) is what our stubs now match: confirm it is
    their schema.sql too.
- **Excel import (Step 8) writes to their tables.** It needs exactly these columns, as in the report schema:
  - `companies(name VARCHAR(100) NOT NULL UNIQUE, industry VARCHAR(100), company_website VARCHAR(255), description TEXT)`
  - `placement_drives(company_id, year INT CHECK 2000-2100, role VARCHAR(100), drive_date DATE, package_lpa DECIMAL(5,2)
    CHECK >= 0, eligibility_criteria VARCHAR(255), campus ENUM('on-campus','off-campus','virtual') DEFAULT 'on-campus',
    drive_status ENUM('upcoming','ongoing','completed') DEFAULT 'upcoming')`, UNIQUE (company_id, year, role);
    `recruitment_month` GENERATED (never inserted)
  - `students(first_name VARCHAR(50) NOT NULL, middle_name VARCHAR(50), last_name VARCHAR(50), branch VARCHAR(10) NOT NULL,
    graduation_year INT NOT NULL, public_profile_url VARCHAR(255))`
  - `assessments`: as above, plus `type VARCHAR(50) NOT NULL`, `duration CHECK > 0`, `platform VARCHAR(50)`; `assessment_topics`: as above
  - `applications(student_id, drive_id, application_date DATE NOT NULL, outcome VARCHAR(50), final_status
    ENUM('selected','not_selected','withdrawn','in_progress') DEFAULT 'in_progress')`, UNIQUE (student_id, drive_id)
  - all ids INT AUTO_INCREMENT; any NEW column that is NOT NULL without a default breaks the import; text columns use
    MySQL 8's default collation utf8mb4_0900_ai_ci (names compared without case and accents)
  - **Please add a unique student identifier (e.g. `usn VARCHAR(15) UNIQUE`)?** Without one, two students with the same
    name, branch and year can't be told apart reliably.
  - `graduation_year` 2000-2100 and http(s)-only URLs are my rules; the schema has no CHECK for them. Add them?
- `import_batches` (shared table, not in the report schema) is in my `sql/person2_tables.sql`, with a foreign key
  `imported_by` to their `app_users(user_id)`. Agree whether it stays mine, and add it to the report/ER explanation.
- All tables InnoDB (foreign keys + transactions).
- `student_experiences.moderated_by` has a foreign key to their `app_users(user_id)`.
- The moderation log (listed as a shared table) is currently `moderation_log` in my `sql/person2_tables.sql`,
  filled only by my trigger. Agree whether it stays mine or moves to their schema.
- Do they also write FastAPI routers (not Flask)?
- Is "moderator" (SRS) the same as `admin`? Right now only admin can approve/reject.
- Shared repo and branch names.
- Who owns the assessments DDL (their schema.sql or my file)? Right now it is a stub in `sql/dev_stubs.sql`.

## Roadmap after Step 5
- Step 5 check: verify by hand: run the PowerShell flow (submit → list empty → approve → list shows it redacted), check
  Workbench and Compass, then test the rollback by pointing MONGO_URI at a wrong port.
- Sync with Person 1: their schema.sql column names, real auth, and the shared tables (app_users, import_batches,
  testimonial_submissions, moderation log).
- Step 6: sources and verification queue (admin queue, approve/reject, audit log via a trigger, source credibility
  kept separate from claim review).
- Step 7: assessments read endpoints (patterns by company/year, topic counts, platform, difficulty).
- Step 8 (built against the report schema on 1 Dec 2026, Person 1 still has to confirm it): Excel import (fixed template → validation → preview → confirm in one transaction with rollback,
  recorded in import_batches; column mapping last).
- Step 9: voice (audio upload → faster-whisper → review/edit → same submit endpoint; delete audio after; then live
  speech via the browser Web Speech API).
- Step 10: React pages. 10 = skeleton + Submit Experience (done), 10b = admin Verification Queue,
  10c = Student Experiences, 10d = OA & Assessments. (The Verification Queue is NOT Step 11.)
- Step 11 (minimal version built 1 Dec 2026): external intelligence fallback for companies with no approved
  experiences, stored as unverified and moderated.
DB programming to show (with Person 1): views, stored procedures (company history; companies with no
approved experiences), a moderation trigger, transactions, indexes, and the UNIQUE constraint blocking a duplicate drive.

## Deployment: OPTIONAL, NOT PLANNED (changed 1 Dec 2026: the demo runs locally)
The 25 Nov 2026 decision "must be fully deployed" no longer applies. Everything below and `docs/DEPLOYMENT.md` is kept
as an optional path. `STT_BACKEND=local` stays the default: **recorded audio stays on the laptop** (faster-whisper).
Live speech is different: Chrome/Edge send it to Google/Microsoft. Check that the rubric/SRS doesn't require deployment.
Develop locally, deploy to the cloud. Planned free setup (re-check limits before deploying, free tiers change often):
- Frontend (React build): Vercel or Netlify, static hosting.
- Backend (FastAPI): Render free web service (512 MB RAM, sleeps after 15 min idle, about 1 min to wake).
  Open the site a few minutes before any demo.
- MongoDB: MongoDB Atlas M0 (free, 512 MB).
- MySQL: Azure Database for MySQL Flexible Server (B1MS) through Azure for Students. Set the server parameter
  `log_bin_trust_function_creators = ON` so triggers and procedures can be created.
  **Don't use TiDB Cloud** (no triggers or stored procedures, which the rubric needs). Aiven's free MySQL is retired.
- Speech-to-text: free hosts don't have enough RAM to run Whisper locally, so the transcription service must be
  switchable with an env var: `STT_BACKEND=local` (faster-whisper, for development) or `STT_BACKEND=groq`
  (Groq's hosted whisper-large-v3, free tier, for the deployed site). Same function signature either way:
  `transcribe(audio_bytes) -> str`. The privacy section must say deployed audio goes to Groq for transcription,
  is not stored by us, and is redacted after transcription.
- Rules that make deployment work: all config comes from environment variables (no hard-coded URLs or passwords);
  CORS allows the deployed frontend URL; no files saved to local disk (Render's disk is wiped on restart);
  the microphone only works on HTTPS, which Vercel and Render provide.

## Known inconsistencies to resolve (don't silently pick one)
- SRS says **SpeechRecognition**: change it to "Whisper (faster-whisper, run locally)" and the browser Web Speech API for live speech.
- Confirm with Person 1 that they also write **FastAPI** routers (not Flask).
- SRS/synopsis say **moderator** role, the code plan uses **admin / student / alumni**. Decide whether "moderator" = admin.
- SRS title still says "Institutional Recruitment Intelligence System". "Intelligence" is risky in the viva unless we
  can point to a feature that justifies it.
