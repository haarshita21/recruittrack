USE recruittrack;

-- Viva demo: the moderation audit trigger and the approval transaction.
-- Run it in MySQL Workbench top to bottom (lightning-bolt icon) and read each result tab.
-- Needs sql/person2_tables.sql and sql/person2_programs.sql loaded.
-- Self-contained: it creates its own pending demo experience, so it can be re-run any time.
-- Each run leaves one REJECTED demo row (never shown publicly). It has no MongoDB text,
-- because it is made in SQL only; that is fine for a rejected row.

-- 0. The trigger exists
SHOW TRIGGERS LIKE 'student_experiences';

-- 1. Create a fresh pending experience to demo on
INSERT INTO sources (source_type, collection_date) VALUES ('placement_cell', CURDATE());
SET @src = LAST_INSERT_ID();
INSERT INTO student_experiences (drive_id, source_id, round_name, experience_date)
VALUES ((SELECT MIN(drive_id) FROM placement_drives), @src, 'Viva demo', CURDATE());
SET @id = LAST_INSERT_ID();
SELECT @id AS demo_experience_id, moderation_status FROM student_experiences WHERE experience_id = @id;

-- 2. Approval transaction: the status change and its audit row roll back TOGETHER
START TRANSACTION;
UPDATE student_experiences SET moderation_status = 'approved', moderated_by = 1 WHERE experience_id = @id;
SELECT * FROM moderation_log WHERE experience_id = @id;                         -- 1 row (inside the transaction)
ROLLBACK;
SELECT * FROM moderation_log WHERE experience_id = @id;                         -- 0 rows
SELECT moderation_status FROM student_experiences WHERE experience_id = @id;    -- still pending

-- 3. The trigger also logs a change made OUTSIDE the API (permanent: the demo row becomes rejected)
UPDATE student_experiences SET moderation_status = 'rejected' WHERE experience_id = @id;
SELECT * FROM moderation_log WHERE experience_id = @id;                         -- pending -> rejected, changed_by NULL

-- 4. An update that does not change the status is NOT logged
UPDATE student_experiences SET round_name = 'Viva demo (renamed)' WHERE experience_id = @id;
SELECT COUNT(*) AS log_rows_still FROM moderation_log WHERE experience_id = @id;   -- still 1
