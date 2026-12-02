# RecruitTrack — Institutional Recruitment Intelligence System

A full-stack DBMS placement intelligence platform built with **React + Vite + Chart.js + Lucide Icons**, **Python + Flask**, and **MySQL 8.0** (`recruittrack` database).

---

## Demonstration Login Accounts

> Passwords are stored using secure PBKDF2-SHA256 hashes in MySQL (`app_users`) and are never hardcoded into the frontend.

| Role | Email | Password | Capabilities |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin@recruittrack.rvce.edu.in` | `Admin@123` | Upload Excel files, manage companies/drives, approve alumni accounts, approve/reject testimonies |
| **Current Student** | `aditya.cs22@rvce.edu.in` | `Student@123` | View dashboard, companies, placement history, assessments, analytics, and **approved** testimonies (read-only) |
| **Approved Alumnus** | `rahul.cs21@rvce.edu.in` | `Alumni@123` | View all information and submit **voice-transcribed or typed testimonies** |
| **Pending Alumnus** *(optional approval demo)* | `ananya.cs21@rvce.edu.in` | `Alumni@123` | Starts `INACTIVE` (pending admin approval); testimony submission unlocks after Admin approves in Admin Panel |

You can also register a new Alumni account directly from the **Register Alumni / Student** tab on the login screen.

---

## Excel Demonstration Files

Two ready-to-import demonstration workbooks are located in [`sample_imports/`](sample_imports/):

1. `RecruitTrack_Demo_Batch1_MultiSheet.xlsx` — Relational multi-sheet workbook (`companies`, `placement_drives`, `assessments`, `students`, `applications`, `student_experiences`).
2. `RecruitTrack_Demo_Batch2_Combined.xlsx` — Combined single-sheet placement report (including overlapping records to verify duplicate skipping).

You can also download both files directly from **Admin Panel → Excel Import** or upload your own `.xlsx` workbooks with matching or aliased column headers.

---

## Windows PowerShell Startup Instructions

### 1. Backend (FastAPI + MySQL + MongoDB)

> Merged app (branch `person2-integration`; full instructions follow in step G of `INTEGRATION_PLAN.md`).
> **Never run `database/schema.sql`**: it is the old schema and starts with `DROP TABLE` on every table.

Ensure MySQL 8.0 and MongoDB are running. One `.env` in the **project root** (copy `.env.example`): `MYSQL_URL`,
`MONGO_URI`, `MONGO_DB`, `SECRET_KEY`. From the project root:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn backend.main:app --port 8000
```

The API starts at `http://127.0.0.1:8000` (interactive docs: `http://127.0.0.1:8000/docs`). Person 1's Flask
`backend/app.py` is kept in the repo but no longer used.

### 2. Frontend (React + Vite)

Open a **second** PowerShell terminal:

```powershell
cd C:\Users\haars\Desktop\dbms\RecruitTrack\frontend
npm install
npm run dev
```

Open the URL printed by Vite (typically `http://localhost:5173`) in Google Chrome or Microsoft Edge (recommended for browser Web Speech API voice recognition).

---

## Optional: Search API Key

The **Company Explorer → Live Web Intel** feature retrieves recent articles (last 90 days) from live public Google News RSS and Bing News RSS feeds out of the box with no API key required. Optionally, you can add `SERPER_API_KEY=...` to the root `.env` to also include Serper Google News API results.
