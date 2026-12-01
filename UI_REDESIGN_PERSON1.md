# RecruitTrack — Person 1 Royal Academic redesign

This is an incremental refinement of the existing Person 1 project. The original Flask, MySQL schema, authentication, Excel importer and Person 2 integration modules are preserved.

## Design
- Royal Academic: navy sidebar, warm gold active navigation, white cards and subtle ice-blue background.
- Soft Academic influences: muted sage success states, light blue surfaces, generous spacing.
- Campus photograph in the dashboard hero uses the project's existing `/images/enter.jpg` asset.
- Quick navigation tiles provide direct access to Companies, Placement History, Analytics and (for administrators) Excel Import.
- Accessible navigation labels, current-page semantics, visible focus outlines and responsive shortcut layout.
- Statistics and charts remain backed by the existing Flask/MySQL API; no fake figures are inserted.

## Run on Windows
From the project root: create and activate a Python venv, install `backend/requirements.txt`, configure `backend/.env` with your MySQL credentials, then run `python backend\app.py`. In a second terminal run `cd frontend`, `npm ci`, `npm run dev`. The database and import configuration are unchanged.

## Testing notes
Frontend build is validated when Node dependencies are available. Full API and database integration must be tested with your local MySQL instance and `.env`.
