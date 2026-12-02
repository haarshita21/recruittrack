# RecruitTrack API Contracts

Base URL (local): `http://localhost:8000`. Interactive docs: `/docs`.
Errors always look like `{"detail": "..."}` (422 errors give a list showing which field is wrong).

## Roles and login

Person 1's token login: `POST /api/auth/login` returns a signed token; protected endpoints read
`Authorization: Bearer <token>` (`backend/services/auth.py`: `get_current_user`, `require_role(...)`). Role and
`account_status` are read from `app_users` on every request. Roles: `admin` | `student` | `alumni`.

401 = no, wrong or expired token. 403 = logged in but the role is not allowed, or an alumni account still awaiting
admin approval. (The old `X-Debug-Role` / `X-Debug-User` development headers were removed; only the backend tests
use them, through an override in `backend/tests/conftest.py`.)

## 1. Student Experiences

Storage: MySQL `student_experiences` + `sources` (facts, `moderation_status`) and MongoDB
`experiences` (cleaned text + NLP tags), linked by the integer `experience_id`.

### POST /api/experiences

Submit an interview experience. Roles: **alumni, admin**. New experiences start as `pending`.

Request:
```json
{
  "drive_id": 1,
  "round_name": "Technical 1",
  "experience_text": "I was asked about dynamic programming and SQL joins.",
  "experience_date": "2026-08-14",
  "input_mode": "text"
}
```
- `drive_id` integer > 0, must exist (required)
- `round_name` 1–100 chars, also after redaction (required). Emails, phones, URLs, USNs, titled names
  ("Mr. Sharma") and listed first names are redacted; spaCy isn't used here, because it mistook ordinary
  round names ("Queue test") for people
- `experience_text` 1–10,000 chars (required, redacted before storing)
- `experience_date` `YYYY-MM-DD` (required: the day of the interview/test; NOT NULL in the schema;
  a date after today, in Indian time, is refused with 422)
- `input_mode` `text` | `audio` | `live` (optional, default `text`)

Response **201**:
```json
{
  "experience_id": 12,
  "moderation_status": "pending",
  "round_name": "Technical 1",
  "text": "I was asked about dynamic programming and SQL joins.",
  "topics": ["DSA", "DBMS"],
  "question_types": []
}
```
Errors: 400 drive does not exist / text rejected by NLP; 401; 403; 422 bad body;
503 a database failed (both databases were rolled back, nothing stored).

### GET /api/experiences

Public (no login). Returns **approved** experiences only, newest first.

Query parameters (all optional): `company_id` (integer, all its drives), `drive_id` (integer), `topic` (one of the topic labels below),
`limit` (1–100, default 50).

Response **200**:
```json
{
  "count": 1,
  "items": [
    {
      "experience_id": 12,
      "drive_id": 1,
      "company_name": "Example Tech",
      "year": 2026,
      "role": "SDE Intern",
      "round_name": "Technical 1",
      "experience_date": "2026-08-14",
      "contributor": "ISE student, 2026 batch",
      "source_verification": "unverified",
      "input_mode": "text",
      "text": "I was asked about dynamic programming and SQL joins.",
      "topics": ["DSA", "DBMS"],
      "question_types": [],
      "created_at": "2026-11-25T19:49:15"
    }
  ]
}
```
`contributor` is never a name: `"<branch> student, <year> batch"`, or `"Placement cell"`,
`"External source"`, `"Anonymous student"`. `source_verification` is the credibility of the source
(`unverified` | `corroborated` | `verified` | `rejected`), separate from approval.
Errors: 422 bad `topic`/`company_id`/`drive_id`/`limit`.

### GET /api/experiences/companies

Public. Only companies that have at least one approved experience, sorted by name (for the filter dropdown;
the opposite of `sp_fallback_companies`). Named so it can't clash with Person 1's `/api/companies`.

Response **200**: `{"count": 1, "items": [{"company_id": 1, "company_name": "Example Tech", "approved_count": 4}]}`

### GET /api/experiences/pending

The moderation queue. Role: **admin**. Pending experiences, **oldest first**. Query: `limit` (1–100, default 50).

Response **200**: same item shape as the public list, plus `source_id` and `source_url`, so the admin can judge the post by its source
(`source_type`: `placement_cell` | `student` | `external`), and
`possible_names`: capitalised words in the (already redacted) text that look like names but were not
redacted, e.g. `["Zubin"]`. The admin checks them before approving; nothing is changed automatically.
Company names from the `companies` table, ordinary English words (`nlp/data/common_words.txt`) and problem titles
among the questions ("Number of Paths with Sum") are not flagged.
Errors: 401; 403.

### PATCH /api/experiences/{experience_id}/status

Approve or reject. Role: **admin**. Only a `pending` experience can change.

Request:
```json
{ "status": "approved" }
```
Allowed values: `approved`, `rejected`.

Response **200**: `{"experience_id": 12, "moderation_status": "approved"}`

Errors: 401 (also when the admin's user id does not exist); 403; 404 no such experience;
409 already approved/rejected; 422 bad status.

Runs as one transaction: the UPDATE records `moderated_by`/`moderated_at`, and the MySQL trigger
`trg_experience_moderation_log` writes the audit row in the same transaction.

### GET /api/experiences/{experience_id}/history

The audit trail for one experience, written by the trigger. Role: **admin**.

Response **200**:
```json
{
  "experience_id": 12,
  "moderation_status": "approved",
  "history": [
    {"old_status": "pending", "new_status": "approved", "changed_by": 1, "changed_at": "2026-11-25T21:10:02"}
  ]
}
```
`changed_by` is `null` when the status was changed outside the API (e.g. directly in SQL).
Experiences moderated before the trigger existed have an empty history. Errors: 401; 403; 404.

## 1b. Sources

Where information came from. Credibility of a source is kept separate from approval of a post.

### GET /api/sources

Role: **admin**. Query (all optional): `verification_status`, `source_type`, `limit` (1–100, default 50).
Newest first.

Response **200**:
```json
{
  "count": 1,
  "items": [
    {
      "source_id": 33,
      "source_type": "student",
      "source_url": null,
      "collection_date": "2026-11-25",
      "verification_status": "unverified",
      "experience_count": 1,
      "approved_count": 0
    }
  ]
}
```
Errors: 401; 403; 422 bad filter value.

### PATCH /api/sources/{source_id}/verification

Role: **admin**. Any change is allowed (credibility can be re-assessed). Does **not** change the
moderation status of the source's experiences.

Request: `{"verification_status": "verified"}`. Allowed: `unverified`, `corroborated`, `verified`, `rejected`.

Response **200**: `{"source_id": 33, "verification_status": "verified"}`

Errors: 401; 403; 404 no such source; 422 bad value.

## 1c. Assessments (OA and interview patterns)

Public, read-only (aggregate placement history, no personal data). All four endpoints take the same
optional filters: `company_id` (integer > 0) and `year` (2000–2100). Leaving one out means "all".
Every response echoes them as `"filters": {"company_id": 1, "year": 2026}`.
Errors: 422 bad filter. An unknown company gives an empty result, not 404.

### GET /api/assessments/patterns

Each drive with its assessments (rounds). Drives sorted by company name, newest year first; rounds sorted
by `round_no` (1, 2, 3 ..., unique within a drive).

```json
{
  "filters": {"company_id": 1, "year": 2026},
  "count": 1,
  "drives": [
    {
      "drive_id": 1, "company_id": 1, "company_name": "Example Tech", "year": 2026, "role": "SDE Intern",
      "assessments": [
        {"assessment_id": 1, "round_no": 1, "type": "Online Test", "duration": 90, "difficulty_level": "medium",
         "platform": "HackerRank", "question_count": 3, "topics": ["Aptitude", "DSA"]}
      ]
    }
  ]
}
```
`duration` is minutes. `difficulty_level` is `easy` | `medium` | `hard` | `null`. Any field except
`assessment_id`, `round_no`, `type` and `topics` may be `null` (not recorded).

### GET /api/assessments/topic-counts

All 8 topic labels, always in the same order, with how many **assessments** cover each (MySQL) and how many
**approved experiences** mention each (MongoDB, for the same drives). Pending/rejected experiences are not counted.

```json
{
  "filters": {"company_id": 1, "year": null},
  "approved_experiences": 3,
  "topics": [
    {"topic": "DSA", "assessment_count": 3, "experience_count": 2},
    {"topic": "DBMS", "assessment_count": 2, "experience_count": 2}
  ]
}
```

### GET /api/assessments/platforms

```json
{
  "filters": {"company_id": null, "year": null},
  "platforms": [
    {"platform": "In-person", "assessment_count": 4, "drive_count": 3},
    {"platform": null, "assessment_count": 1, "drive_count": 1}
  ]
}
```
Most used first. `platform: null` = not recorded (kept so totals add up).

### GET /api/assessments/difficulty

Always four entries: `easy`, `medium`, `hard`, then `null` (not recorded). Averages skip assessments where
that value is missing, and are `null` when nothing was recorded.

```json
{
  "filters": {"company_id": null, "year": null},
  "levels": [
    {"difficulty_level": "easy", "assessment_count": 2, "avg_duration": 40.0, "avg_question_count": 2.0},
    {"difficulty_level": "medium", "assessment_count": 3, "avg_duration": 68.3, "avg_question_count": 21.5},
    {"difficulty_level": "hard", "assessment_count": 1, "avg_duration": 45.0, "avg_question_count": null},
    {"difficulty_level": null, "assessment_count": 1, "avg_duration": 30.0, "avg_question_count": null}
  ]
}
```

## 1d. Voice input

### POST /api/transcribe

Turn a recorded clip into text for the user to **review and edit**. Roles: **alumni, admin**. Nothing is stored.

Request: the audio file itself as the **raw body** (not a multipart form), with its type in `Content-Type`:
`audio/webm` (browser MediaRecorder), `audio/ogg`, `audio/wav`, `audio/mpeg`, `audio/mp4`, `audio/m4a`.
Codec parameters are fine (`audio/webm;codecs=opus`). Max 25 MB.

```js
// browser: blob from MediaRecorder
fetch("/api/transcribe", { method: "POST", headers: { "Content-Type": blob.type, ...auth }, body: blob })
```

Response **200**: `{"transcript": "They asked me to explain SQL joins.", "input_mode": "audio"}`

Then submit the (edited) transcript with the normal endpoint, so it gets the same redaction and NLP tagging:
`POST /api/experiences` with `"experience_text": <edited transcript>, "input_mode": "audio"`.

Errors: 400 audio can't be read / no speech detected; 401; 403; 413 too large (also without login); 415 not an audio type;
422 empty body (or a JSON body); 502 hosted transcription service failed; 503 transcription not configured, or two recordings
are already being transcribed.

## 1e. AI suggestions (Step 9c)

### POST /api/structure

Suggestions for the Submit page. Roles: **alumni, admin**. Stores nothing. Request: `{"text": "..."}` (1–10,000 chars).

Response **200**:
```json
{"cleaned_text": "They asked about SQL joins.", "company": "Example Tech", "round_name": "Technical 1",
 "questions": ["Explain SQL joins"], "difficulty": "medium",
 "drives": [{"drive_id": 1, "year": 2026, "role": "SDE Intern"}]}
```
`company` is one of our company names or `unknown`; `difficulty` is `easy|medium|hard|unknown`; `round_name` may be `""`.
Errors: 401; 403; 422; 502 the AI's answer was refused; 503 no key, Groq unreachable or rate limit. The form works without it.

`POST /api/experiences` also accepts optional `questions` (max 20, 1–300 chars each) and `difficulty`
(`easy|medium|hard|null`). They are redacted like the text, stored in MongoDB, and returned by the lists.

### Live speech (no backend endpoint)

Live dictation uses the browser's **Web Speech API** (`SpeechRecognition` / `webkitSpeechRecognition`):
the text appears while the user speaks. There is no backend endpoint for it. When the user has reviewed
and edited the text, it is submitted with the normal endpoint and `"input_mode": "live"`:

`POST /api/experiences` with `"experience_text": <edited live transcript>, "input_mode": "live"`

It gets the same redaction, NLP tagging and two-database submit as typed text.
Browser support: Chrome and Edge (desktop and Android); not Firefox. Microphone access needs HTTPS
(or localhost). The frontend hides the live button when the API is missing.

`input_mode` values: `text` (typed), `audio` (recorded clip → /api/transcribe), `live` (Web Speech API).

## 1f. Excel import (Step 8)

Roles: **admin** only. The file is the RAW request body, `Content-Type:
application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`. Limits: 1 MB (20 MB unpacked), 1000 rows per sheet.
The file is never saved; only its name and SHA-256 are kept in `import_batches`.

### GET /api/imports/template

The empty `.xlsx`: Instructions, companies, placement_drives, students, assessments (with `topics`, separated by `;`),
applications. Columns are the MySQL columns, except that parents are named (`company_name`, `year`, `role`,
`student_ref`) instead of ids. `student_ref` is a label used only inside the file.

### POST /api/imports/preview

Writes nothing (`START TRANSACTION READ ONLY`). Response **200**:
```json
{"token": "...", "can_confirm": false,
 "summary": {"companies": {"new": 1, "duplicate": 0, "error": 1}, "...": {}},
 "sheets": {"companies": {"columns": ["name", "..."], "rows": [
   {"row": 3, "status": "error", "values": {"name": "X"}, "notes": [],
    "errors": [{"column": "company_website", "message": "company_website must be a web address ..."}]}]}}}
```
`status`: `new` | `duplicate` (already stored, or repeated in the file with equal values: skipped, never changed) | `error`.
`column` is `null` when the error is about the whole row. Errors: 400 unusable file (missing sheet or column, too many
rows, damaged, ...); 401; 403; 413; 415.

### POST /api/imports/confirm?token=...&filename=...

The same file again and the preview's token. Checked again, then inserted in one transaction together with the
`import_batches` row. Response **201**:
```json
{"batch_id": 5, "added": {"companies": 1, "placement_drives": 2, "students": 2, "assessments": 2, "applications": 2,
 "assessment_topics": 2}, "duplicates_skipped": 0}
```
Errors (nothing is imported): 400, 401, 403, 413, 415 as above; 409 file or database changed since the preview, another
import is running, or MySQL refused a row (rolled back); 422 rows with errors or nothing new; 503 no `import_batches` table.

## 1g. Recruitment Intelligence (Step 11)

Roles: **admin** only. The server never opens the URL: only a summary and the link are stored, never the post.

### GET /api/intelligence/companies

Companies from `sp_fallback_companies` (no approved experience), with their drives:
`{"count": 1, "items": [{"company_id": 2, "company_name": "Sample Systems", "drives": [{"drive_id": 3, "year": 2026, "role": "Analyst"}]}]}`

### POST /api/intelligence/search

Body: `{"company_id": 2}` (must be in the list above). Groq's built-in `browser_search`; stores nothing.
Sent: the company's stored name + "campus placement online assessment interview experience".
Response **200**: `{"found": 7, "results": [{"url": "https://...", "title": "...", "certain": true, "token": "..."}]}`, at most 5.
Every `url` comes from the search tool's executed results, never from the model's text; results not about this company's campus
hiring are dropped, unclear ones come last (`certain: false`).

### POST /api/intelligence/read

Body: `{"company_id": 2, "url": "...", "token": "..."}`, a result of the search (the token is our signature for this company and
address; new after every server start). The search tool opens this page; its text is redacted, summarised and forgotten.
Response **200**: `{"summary": "...", "round_name": "...", "topics": ["DBMS"], "questions": ["..."], "difficulty": "medium", "other_company": false}`
Errors: 409 not a current search result; 422 "Couldn't read this page; open the link and paste the relevant part."

### POST /api/intelligence/summarise

Body: `{"company_id": 2, "text": "..."}` (a post pasted by the admin). Response as above; 422 = no usable summary.

All three: 401; 403; 409 company not in the list any more; 422; 502 answer refused; 503 no key, no access, limit or offline.

### POST /api/intelligence

Body: as POST /api/experiences (`input_mode` only `text`; `experience_text` at most 1000 characters, `questions` at most 10 of 200; optional `topics`, labels from section 2, stored in addition to the tagger's) plus `source_url` (http/https, at most 500 characters, no user name
or password; `#fragment` and `utm_*` are removed). Stored like any experience (redacted, two databases, `pending`), with
`student_id` NULL and a source of type `external`, `unverified`. The same URL keeps one source row and its credibility.
Response **201**: as POST /api/experiences plus `source_url`, `source_verification`.
Errors: 400 no such drive; 401; 403; 409 the company has approved experiences meanwhile, the post was already added for this
drive and round, or the source was marked as not trusted; 422; 503 (nothing stored).

Public items contain `source_type`, never `source_url`; the queue also has `source_url`. `topic-counts` has
`external_experiences`, the part of `approved_experiences` that comes from public websites.

### GET /api/intelligence/brief/companies (Step I: admin, student, alumni)

Response **200**: `{"items": [{"company_id": 2, "company_name": "Infosys", "ready": true}], "searches_left": 4, "daily_limit": 5}`.
`ready` = a brief younger than 24 hours exists (opens without a search). Errors: 401; 403 (other role, alumnus awaiting approval).

### POST /api/intelligence/brief (Step I: admin, student, alumni)

Body: `{"company_id": 2}` (from the list; no text query). Shown only, never stored as an experience.
Response **200**: `{"company_id", "company_name", "label": "AI summary of public websites — unverified", "summary": "..." ("" if
nothing usable), "questions": [...] (merged, no repeats, at most 15), "topics": [section 2 labels], "sources": [{"site",
"title", "url" (null if the address holds a user name), "used" (summarised or only found)}], "pages_read", "searched_at" (ISO,
UTC), "cached", "searches_left", "daily_limit"}`.
Cache per company 24 hours, for everybody (MongoDB `company_briefs`, TTL index). 5 new searches per user per India day (MongoDB
`brief_usage`); a cached brief costs none. Errors: 401; 403; 404 unknown company; 422; 429 daily limit reached; 502 answer
refused (counted); 503 no key, offline or Groq's limit (not counted).

## 2. NLP Topic Labels

- DSA
- DBMS
- OOP
- Operating Systems
- Computer Networks
- Projects
- Aptitude
- HR

## 3. Question Types

- Coding
- Conceptual
- Project-based
- Behavioural
- Aptitude

## 4. Privacy

- Emails, URLs, phone numbers, USNs and person names are redacted before anything is stored.
- Public output uses anonymized labels, e.g. "ISE student, 2026 batch".
- `student_id` is never returned by public endpoints.
- Voice: audio is kept in memory only and is never saved to disk or stored in a database. Locally it is
  transcribed on our own machine (faster-whisper). On the deployed site, audio is sent to Groq (hosted
  whisper-large-v3) for transcription; we do not store it. Groq may log it for up to 30 days for troubleshooting or
  abuse checks unless Zero Data Retention is switched on (see docs/DEPLOYMENT.md). The transcript is shown to the speaker for review
  and is redacted (names, emails, phones, USNs, URLs) when submitted, exactly like typed text.
- Live speech: the browser's Web Speech API does the recognition. In Chrome and Edge the microphone audio
  is sent to the browser maker's speech service (Google / Microsoft), not to us; we only receive the text
  the user chooses to submit. The page tells the user this before they start.
- AI suggestions: optional. The text is redacted FIRST; every remaining name-like word is replaced by a placeholder that
  only our backend can turn back; only that text goes to Groq (USA), never audio. The answer is checked strictly and
  redacted again before it is stored. Groq may log requests for up to 30 days unless Zero Data Retention is switched
  on (console.groq.com, Data Controls): **switch it on**. Limit: a lowercase or unrecognised name can still get through.
- Web search: only the company name and fixed words go to Groq (USA) and its search provider Exa. The search tool
  reads pages; their text is redacted before the AI summarises it, and the summary again. Only the summary and the link are stored,
  and only if the admin submits them.
- External posts: only the redacted text and the URL are stored, never the pasted original. The URL can identify the author,
  so only admins see it. Also redacted: links without https:// and Reddit user names (u/...). Limit: other handles (@name)
  are not redacted, because Java annotations look the same; the moderator checks.
- In the local demo (`STT_BACKEND=local`) recorded audio stays on the laptop. Live speech doesn't (see above).
- Names: redacted by spaCy (full names) and a list of ~375 first names (lone names, whole words, any case).
  Names that slip through are flagged to the moderator (`possible_names`) before approval.
  Programming languages (Java, Python, Ruby, ...) are never redacted; "Ruby" is always flagged, because it is also a first name.
