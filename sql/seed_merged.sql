-- Minimum rows the backend tests and a first login need, for the MERGED databases only (INTEGRATION_PLAN.md, step B).
-- Made-up data, not real RVCE records. Load once, after sql/schema.sql, sql/person2_tables.sql, sql/person2_programs.sql.
-- The USE line makes sure it can only ever write into recruittrack_merged, whatever database the client was opened on.
-- Not re-runnable on purpose: a second run stops at the first duplicate id instead of changing anything.
USE recruittrack_merged;

-- No company or drive here (Step H): a made-up "Example Tech" showed up on every page next to the real data. The
-- backend tests make their own throwaway company + drive (backend/tests/conftest.py) and delete it afterwards.
-- Companies and drives come from scripts/load_sample_data.py, the Excel import or the Admin Panel.

INSERT INTO students (student_id, first_name, last_name, branch, graduation_year)
VALUES (1, 'Test', 'Student', 'ISE', 2026);

-- Placeholder hashes: not valid password hashes, so nobody can log in until step C sets real ones
-- (backend/seed_users.py, passwords from .env). Werkzeug's check_password_hash returns False for them.
INSERT INTO app_users (user_id, email, password_hash, role, account_status, student_id) VALUES
    (1, 'admin1@recruittrack.test',   '!placeholder-not-a-hash', 'admin',   'active', NULL),
    (2, 'alumni1@recruittrack.test',  '!placeholder-not-a-hash', 'alumni',  'active', 1),
    (3, 'student1@recruittrack.test', '!placeholder-not-a-hash', 'student', 'active', NULL);
