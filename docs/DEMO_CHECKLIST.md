# Demo-day checklist

The demo uses its own databases (`recruittrack_demo` in MySQL and MongoDB) with the **mid-term report's sample data**.
Company names are real, everything about them is **invented**: every page shows
"Demo data: synthetic, for illustration only". Say it out loud too.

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
- [ ] Close your development servers (uvicorn and `npm run dev`): the demo needs ports 5000 and 5173.
- [ ] Workbench: **Query > Auto-Commit Transactions ON** (`SELECT @@autocommit;` = 1) and no open transaction.
- [ ] From the project root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start_demo.ps1 -Reset
```

- [ ] The check says **READY**, and "Q1-Q10 give exactly the report's outputs".
- [ ] The yellow banner is visible. Home says "connected".
- [ ] Test the microphone once, then run the command above again with `-Reset` (close the two DEMO windows first).

| Problem | What still works | What to do |
|---|---|---|
| `[WARN]` Groq or no internet | Everything except AI suggestions and live speech | Say it needs internet; use **Record a clip** (offline) |
| `[FAIL]` MySQL or MongoDB | Nothing | Start the service (`services.msc`), run again |
| "Port 5000 is already in use" | – | Close the other server window |
| Microphone blocked | Typing | Allow it at the lock icon in the address bar |
| Reset hangs or fails | – | Close Workbench tabs with open transactions, run again |

## The demo (about 10 minutes)

1. **Home** – one sentence: placement history in MySQL, experience text in MongoDB.
2. **OA & assessments** – filter Microsoft, 2026: three rounds. Topics: MySQL bars next to MongoDB bars.
3. **Student experiences** – two approved posts, anonymous. Filter DBMS: one.
4. **Submit experience** as **Alumni** – Record a clip: "Rahul Sharma asked me about SQL joins. Call me on 98765 43210."
   → edit, ✨ Suggest structure (only redacted text goes to Groq), choose drive 2, submit → name and number are gone.
   *If Groq is down:* submit without it.
5. **Verification queue** as **Admin** – oldest first (compare with Q7), approve one → its history (written by the trigger).
6. **Student experiences** – the approved post appears.
7. **Not logged in** → `/admin/queue` is refused (the backend answers 401/403).
8. **Workbench** – `sql/demo_day.sql`: Q1–Q7, trigger + rollback, stored procedure, constraints.

**Order matters:** steps 4 and 5 change the data, so Q5, Q6, Q7, Q8, Q9 and Q10 may then differ from the report.
Show the queries **before** step 4, or run `-Reset` in between (close the two DEMO windows first).
`python scripts\demo.py queries` prints Q1–Q10 and says which still match.

MongoDB queries (Compass or mongosh, database `recruittrack_demo`), from the report:

```js
db.experiences.find({ topics: "DBMS" }, { _id: 0, experience_id: 1, input_mode: 1, topics: 1 })            // Q8
db.experiences.aggregate([{ $match: { experience_id: { $in: [1, 3] } } }, { $unwind: "$topics" },
  { $group: { _id: "$topics", experiences: { $sum: 1 } } }, { $sort: { experiences: -1, _id: 1 } }])        // Q9
db.experiences.aggregate([{ $group: { _id: "$input_mode", count: { $sum: 1 } } }, { $sort: { _id: 1 } }])   // Q10
```

## Say it before they ask

- The data is synthetic; numbers about Microsoft, Infosys, Goldman Sachs and Bosch are invented.
- The dev-login dropdown stands in for Person 1's real login. Anyone at this laptop can be admin.
- Two databases, no distributed transaction: MySQL is the source of truth; a failed Mongo write rolls MySQL back.
- Redaction is automatic **plus** human review; unlisted names can slip through, that's why the queue flags them.
- Recorded audio stays on the laptop. **Live speech doesn't** (Google/Microsoft). AI suggestions send redacted text to Groq.
- The AI can be wrong; the student reviews and a moderator approves.
- Admins can't edit or undo in the website; the audit log shows who decided what.
- Not built: deployment, real login (Person 1). Web search only suggests; an admin checks every external post.

## Afterwards

- [ ] Close the two DEMO windows. Your development data was never touched.
- [ ] If development data is ever lost: close uvicorn, then `.venv\Scripts\python.exe scripts\restore.py latest`
      (replaces the current data and asks first). The backup scripts never touch `recruittrack_demo`; its data comes
      back with `start_demo.ps1 -Reset`.
