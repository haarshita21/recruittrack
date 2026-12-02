# RecruitTrack — Institutional Recruitment Intelligence System

A full-stack DBMS placement intelligence platform built with **React + Vite + Chart.js + Lucide Icons**, **Python + FastAPI**, **MySQL 8.0** and **MongoDB** (`recruittrack_merged` databases).

---

## Demonstration Login Accounts

> Passwords are stored using secure PBKDF2-SHA256 hashes in MySQL (`app_users`) and are never hardcoded into the frontend.

| Role | Email (development, `sql/seed_merged.sql`) | Email (demo, `scripts/demo.py`) | Password |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin1@recruittrack.test` | `admin@recruittrack.test` | `SEED_ADMIN_PASSWORD` in the root `.env` |
| **Alumnus** | `alumni1@recruittrack.test` | `ananya@recruittrack.test`, `divya@recruittrack.test` | `SEED_ALUMNI_PASSWORD` |
| **Current Student** | `student1@recruittrack.test` | `student@recruittrack.test` | `SEED_STUDENT_PASSWORD` |

Passwords are never written in the repository. Development hashes: `python backend\seed_users.py`; demo hashes:
`scripts\start_demo.ps1 -Reset`. The login page's quick-fill buttons fill the email only.

You can also register a new Alumni account directly from the **Register Alumni / Student** tab on the login screen.

---

## Excel Demonstration Files

**Admin Panel → Data Import** opens the merged Data Import page (`/api/imports`): download its Excel template, fill
it in, see a preview with every error, then confirm; the import is all-or-nothing and recorded in `import_batches`.

The two workbooks in [`sample_imports/`](sample_imports/) (`RecruitTrack_Demo_Batch1_MultiSheet.xlsx`,
`RecruitTrack_Demo_Batch2_Combined.xlsx`) belong to Person 1's earlier importer (`backend/routers/imports.py`), which
is kept in the repo but **not included in the merged app**; they do not follow the template and are not imported as they are.

---

## How to run (merged app, Windows PowerShell)

One FastAPI backend (`backend/main.py`, port 8000) with both halves, one React frontend (Vite, port 5173, which
forwards `/api` to 8000), MySQL 8 database `recruittrack_merged` and MongoDB database `recruittrack_merged`.

> **Never run `database/schema.sql`.** It is Person 1's old schema, starts with `DROP TABLE IF EXISTS` on every table
> and has other column names. The schema is `sql/schema.sql`. Person 1's Flask `backend/app.py` stays in the repo
> but is not used.

### 1. Settings: one `.env` in the project root

Copy `.env.example` to `.env` and fill in `MYSQL_URL` (ending in `/recruittrack_merged`), `MONGO_URI`,
`MONGO_DB=recruittrack_merged`, `SECRET_KEY` and the three `SEED_*_PASSWORD`s. `GROQ_API_KEY` and `SERPER_API_KEY`
are optional. Never commit `.env`.

### 2. Databases (once, MySQL 8 and MongoDB running)

From the project root, in this order (`mysql` = the MySQL client, e.g. `C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe`):

```powershell
mysql -u root -p -e "CREATE DATABASE recruittrack_merged CHARACTER SET utf8mb4"
mysql -u root -p recruittrack_merged -e "source sql/schema.sql"
mysql -u root -p recruittrack_merged -e "source sql/person2_tables.sql"
mysql -u root -p recruittrack_merged -e "source sql/person2_programs.sql"
mysql -u root -p recruittrack_merged -e "source sql/seed_merged.sql"
```

Error 1419 on `person2_programs.sql`: an administrator sets `log_bin_trust_function_creators = ON`. Never load
`sql/dev_stubs.sql` or `sql/migrate_*.sql` into `recruittrack_merged`. MongoDB needs no setup: the backend creates
the collection, its indexes and its validator at start.

### 3. Backend

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python backend\seed_users.py                 # real password hashes for users 1-3 (passwords from .env)
python scripts\load_sample_data.py           # optional sample data: dry run, writes nothing
python scripts\load_sample_data.py --apply   # writes it
uvicorn backend.main:app --reload --port 8000
```

Check: `http://localhost:8000/api/health` shows MySQL ok and MongoDB ok; every endpoint is at
`http://localhost:8000/docs`. Tests: `python -m pytest -q`.

### 4. Frontend (second terminal, backend running)

```powershell
cd frontend
npm install
npm run dev      # http://localhost:5173
npm test         # Vitest
npm run build    # production build into frontend/dist
```

Use Chrome or Edge (live speech uses the browser's Web Speech API). Log in with the accounts above.

### Demo day and backups

`scripts\start_demo.ps1 -Reset` builds the separate demo databases `recruittrack_merged_demo` and starts the demo
(see `docs/DEMO_CHECKLIST.md`). `python scripts\backup.py` / `python scripts\restore.py latest --check` back up
and check the merged development data.

---

## Optional: Search API Key

The **Company Explorer → Live Web Intel** feature retrieves recent articles (last 90 days) from live public Google News RSS and Bing News RSS feeds out of the box with no API key required. Optionally, you can add `SERPER_API_KEY=...` to the root `.env` to also include Serper Google News API results.
