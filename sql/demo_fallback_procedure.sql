USE recruittrack;

-- Viva demo: stored procedure sp_fallback_companies (report Query 6).
-- Run in MySQL Workbench with Auto-Commit ON, top to bottom; read each result tab.
-- Uses drive 3 = Sample Systems (the company with no approved experience in our seed data).
-- If the data changes, pick a drive of a company that CALL sp_fallback_companies() lists.
-- Everything in step 3 is rolled back, so the demo can be re-run.

-- 1. Who needs a fallback right now?
CALL sp_fallback_companies();            -- 2 | Sample Systems

-- 2. Show the definition (useful in the viva)
SHOW CREATE PROCEDURE sp_fallback_companies;

-- 3. Live demo inside a transaction (undone at the end):
--    a pending experience does NOT remove Sample Systems; an approved one does.
START TRANSACTION;
INSERT INTO sources (source_type, collection_date) VALUES ('placement_cell', CURDATE());
INSERT INTO student_experiences (drive_id, source_id, round_name, experience_date, moderation_status)
VALUES (3, LAST_INSERT_ID(), 'Viva demo', '2025-08-19', 'pending');
CALL sp_fallback_companies();            -- still: Sample Systems
UPDATE student_experiences SET moderation_status = 'approved' WHERE experience_id = LAST_INSERT_ID();
CALL sp_fallback_companies();            -- empty: every company now has an approved experience
ROLLBACK;
CALL sp_fallback_companies();            -- back to: Sample Systems
