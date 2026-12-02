# Demo-day checklist

The demo runs the **merged app** (Person 1's shell + Person 2's pages, `backend.main:app` on port 8000) on its own
databases, `recruittrack_merged_demo` in MySQL and MongoDB, built from the merged schema (`sql/schema.sql` +
`sql/person2_tables.sql` + `sql/person2_programs.sql`) and filled with the **mid-term report's sample data**.
`recruittrack_merged` (development + Person 1's sample data) and the old `recruittrack_demo` are never touched.
Company names are real, everything about them is **invented**: every page, the login page included, shows
"Demo data: synthetic, for illustration only". Say it out loud too.

## Demo accounts (real login, Person 1's)

| Email | Role | Password (from the root `.env`) |
|---|---|---|
| `admin@recruittrack.test` | admin | `SEED_ADMIN_PASSWORD` |
| `ananya@recruittrack.test` | alumni (ISE 2026, the report's student 1) | `SEED_ALUMNI_PASSWORD` |
| `divya@recruittrack.test` | alumni (the report's student 5) | `SEED_ALUMNI_PASSWORD` |
| `student@recruittrack.test` | student (added for the demo; the report has none) | `SEED_STUDENT_PASSWORD` |

`-Reset` sets real hashes for these passwords (the report's `password_hash` values are fake). After changing a password
in `.env`, run `-Reset` again. The quick-fill chips on the login page are Person 1's old accounts: they don't exist in
this database, so type the email instead.

## The day before

- [ ] `git status` is clean, on `main`.
- [ ] `python -m pytest -q` and, in `frontend`, `npm test`.
- [ ] Back up the development data, check it, and copy the three new files in `backups\` to a USB stick:

```powershell
.venv\Scripts\python.exe scripts\backup.py
.venv\Scripts\python.exe scripts\restore.py latest --check
```

- [ ] Run the demo once completely on this laptop, on the charger.
- [ ] Transcribe one recording while online (downloads the Whisper model if it's missing).
- [ ] Groq key works and **Zero Data Retention** is on (console.groq.com, Data Controls).
- [ ] Have screenshots or a short screen recording as a fallback.

## 15 minutes before

- [ ] Plug in the charger, disable sleep, turn on "Do not disturb", set the browser zoom for the projector.
- [ ] Close your development servers (uvicorn and `npm run dev`): the demo needs ports 8000 and 5173.
- [ ] Workbench: **Query > Auto-Commit Transactions ON** (`SELECT @@autocommit;` = 1) and no open transaction.
- [ ] From the project root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_demo.ps1 -Reset
```

- [ ] The check says **READY**, "Q1-Q10 give exactly the report's outputs" and "Demo accounts can log in".
- [ ] The yellow banner is visible on the login page. Log in as each demo account once.
- [ ] Test the microphone once, then run the command above again with `-Reset` (close the two DEMO windows first).

| Problem | What still works | What to do |
|---|---|---|
| `[WARN]` Groq or no internet | Everything except AI suggestions and live speech | Say it needs internet; use **Record a clip** (offline) |
| `[FAIL]` MySQL or MongoDB | Nothing | Start the service (`services.msc`), run again |
| "Port 8000 is already in use" | – | Close the other server window |
| Microphone blocked | Typing | Allow it at the lock icon in the address bar |
| Reset hangs or fails | – | Close Workbench tabs with open transactions, run again |
| "REFUSED: SEED_..._PASSWORD is missing" | – | Put the three `SEED_*_PASSWORD` values (8+ characters) in `.env` |
| Login says "Invalid email or password" | – | Type the email from the table above; `-Reset` after changing `.env` |

## The demo (about 15 minutes)

Person 1's part (log in as **admin**):

1. **Dashboard** – the numbers come from MySQL.
2. **Companies** – Microsoft: drives, approved experiences (text from MongoDB, "ISE student, 2026 batch"), and the news
   feed (needs internet).
3. **Placement History** and **Analytics**.

Person 2's part:

4. **OA & Assessments** – filter Microsoft, 2026: three rounds. Topics: MySQL bars next to MongoDB bars.
5. **Student Experiences** – two approved posts, anonymous. Filter DBMS: one.
6. Log out, log in as **student** → there is no Submit Experience page (the backend answers 403 too).
7. Log in as **alumni** (ananya) → **Submit Experience** – Record a clip: "Rahul Sharma asked me about SQL joins. Call me
   on 98765 43210." → edit, ✨ Suggest structure (only redacted text goes to Groq), choose the Microsoft 2026 drive,
   submit → name and number are gone ("[NAME REDACTED] asked me about SQL joins"). *If Groq is down:* submit without it.
   An alumnus has no Verification Queue (403 if called directly).
8. Log in as **admin** → **Verification Queue** – oldest first (compare with Q7), approve the new post → its history row
   (written by the trigger) names the admin (user 1).
9. **Student Experiences** – the approved post appears as "ISE student, 2026 batch".
10. **Data Import** – the template with one new company → preview → confirm → the company appears on **Companies**.
11. **Workbench** – `sql/demo_day.sql`: Q1–Q7, trigger + rollback, stored procedure, constraints. `CALL
    sp_fallback_companies();` lists the same companies as **Recruitment Intelligence**.

**Order matters:** steps 7, 8 and 10 change the data, so Q5, Q6, Q7, Q8, Q9 and Q10 may then differ from the report.
Show the queries **before** step 7, or run `-Reset` in between (close the two DEMO windows first).
`python scripts\demo.py queries` prints Q1–Q10 and says which still match.

MongoDB queries (Compass or mongosh, database `recruittrack_merged_demo`), from the report:

```js
db.experiences.find({ topics: "DBMS" }, { _id: 0, experience_id: 1, input_mode: 1, topics: 1 })            // Q8
db.experiences.aggregate([{ $match: { experience_id: { $in: [1, 3] } } }, { $unwind: "$topics" },
  { $group: { _id: "$topics", experiences: { $sum: 1 } } }, { $sort: { experiences: -1, _id: 1 } }])        // Q9
db.experiences.aggregate([{ $group: { _id: "$input_mode", count: { $sum: 1 } } }, { $sort: { _id: 1 } }])   // Q10
```

## Say it before they ask

- The data is synthetic; numbers about Microsoft, Infosys, Goldman Sachs and Bosch are invented.
- Login is Person 1's token login; role and account status are read from MySQL on every request.
- Two databases, no distributed transaction: MySQL is the source of truth; a failed Mongo write rolls MySQL back.
- Redaction is automatic **plus** human review; unlisted names can slip through, that's why the queue flags them.
- Recorded audio stays on the laptop. **Live speech doesn't** (Google/Microsoft). AI suggestions send redacted text to Groq.
- The AI can be wrong; the student reviews and a moderator approves.
- Admins can't edit or undo in the website; the audit log shows who decided what.
- Not built: deployment. Web search only suggests; an admin checks every external post.

## Afterwards

- [ ] Close the two DEMO windows. Your development data was never touched.
- [ ] If development data is ever lost: close uvicorn, then `.venv\Scripts\python.exe scripts\restore.py latest`
      (replaces the current data and asks first). The backup scripts never touch the demo databases; their data
      comes back with `start_demo.ps1 -Reset`.
