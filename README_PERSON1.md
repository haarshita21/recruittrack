# RecruitTrack — Person 1 Focused Edition

This edition focuses the user-facing application on **Person 1's original ownership**: MySQL database, Flask APIs, React dashboard, Company Explorer, Placement History, and Analytics. The administrator Excel import remains available as a necessary integration point to demonstrate live data updates.

## Main navigation
- Dashboard — MySQL-backed KPI cards and statistical diagrams
- Companies — company explorer and source-linked company intelligence
- Placement History — searchable recruitment records, filters and package summaries
- Analytics — database-driven charts and recruitment insights
- Data Import (admin only) — upload Excel to populate MySQL

Person 2's separate Assessments and Student Experiences pages are no longer in the navigation. Their existing source code and backend APIs remain in the project for later integration, rather than being destructively deleted.

## How to run on Windows
1. Install MySQL 8, Node.js, and Python; create the database using the existing `database/schema.sql` **only on a fresh database** (the script may drop tables).
2. In `backend`, create a `.env` file containing `DB_HOST=localhost`, `DB_PORT=3306`, `DB_NAME=recruittrack`, `DB_USER=<your user>`, and `DB_PASSWORD=<your password>`.
3. From the project root, create a venv: `py -m venv .venv`, activate it with `.\.venv\Scripts\Activate.ps1`, then run `pip install -r backend\requirements.txt`.
4. Start Flask from the project root with `python backend\app.py`.
5. In a second PowerShell window: `cd frontend`, `npm ci`, then `npm run dev`.
6. Open the Vite URL and sign in using accounts provisioned in your local database. The project includes `backend/seed_users.py`; review its configuration before using it.
7. As administrator, use **Data Import** to upload one of the provided `sample_imports` workbooks. Refresh Data re-fetches the current MySQL statistics and records.

## Scope and safety
- No sample records are embedded in the React dashboard. Numeric charts come from the Flask/MySQL endpoints.
- `backend/.env` and database backups have deliberately been **excluded** from this shared ZIP. Supply your own local secrets.
- Do not run `database/sample_data.sql` if you want an empty initial recruitment database.
- Existing database data is not modified by this source-code package.
- This edition has **not been verified against your local MySQL service**. Test imports, logins, and all charts locally before presenting.

## Person 1 demonstration
Log in → Dashboard empty/live values → Admin Data Import → Upload Excel → Refresh Data → Dashboard and Analytics charts → Company Explorer → Placement History.
