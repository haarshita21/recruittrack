-- Person 2's stored programs (views, triggers, procedures). Load AFTER sql/person2_tables.sql
-- (and after the assessments tables in sql/dev_stubs.sql or Person 1's schema).
-- Safe to re-run: each program is dropped and created again.
-- Load with:  mysql -u root -p recruittrack -e "source sql/person2_programs.sql"
-- On Azure MySQL, set the server parameter log_bin_trust_function_creators = ON first.

-- Audit trigger: whenever an experience's moderation_status changes, record old -> new.
-- It fires for EVERY update, whether it came from the API, Workbench, or a script,
-- and it runs inside the same transaction as the UPDATE: both commit or neither does.
DROP TRIGGER IF EXISTS trg_experience_moderation_log;

DELIMITER $$
CREATE TRIGGER trg_experience_moderation_log
AFTER UPDATE ON student_experiences
FOR EACH ROW
BEGIN
    IF OLD.moderation_status <> NEW.moderation_status THEN
        INSERT INTO moderation_log (experience_id, old_status, new_status, changed_by)
        VALUES (NEW.experience_id, OLD.moderation_status, NEW.moderation_status, NEW.moderated_by);
    END IF;
END$$
DELIMITER ;

-- View: one row per assessment, with its drive, company, and topics.
-- Used by every /api/assessments endpoint, so the 3-table join is written once.
-- topics is a comma-separated list made by GROUP_CONCAT (the API splits it back into a list);
-- LEFT JOIN keeps assessments that have no topics recorded.
CREATE OR REPLACE VIEW v_assessment_details AS
SELECT a.assessment_id, a.drive_id, d.company_id, c.name AS company_name, d.year, d.role,
       a.round_no, a.type, a.duration, a.difficulty_level, a.platform, a.question_count,
       GROUP_CONCAT(t.topic ORDER BY t.topic SEPARATOR ',') AS topics
FROM assessments a
JOIN placement_drives d       ON d.drive_id = a.drive_id
JOIN companies c              ON c.company_id = d.company_id
LEFT JOIN assessment_topics t ON t.assessment_id = a.assessment_id
GROUP BY a.assessment_id;

-- Stored procedure: companies with NO approved experience in any of their drives (report Query 6).
-- These are the companies that need a fallback (Step 11: external intelligence), because students
-- have nothing verified to read about them yet. Pending or rejected experiences don't count.
-- NOT EXISTS is a correlated subquery: for each company, look for at least one approved experience.
-- Workbench:  CALL sp_fallback_companies();
DROP PROCEDURE IF EXISTS sp_fallback_companies;

DELIMITER $$
CREATE PROCEDURE sp_fallback_companies()
READS SQL DATA
BEGIN
    SELECT c.company_id, c.name AS company
    FROM companies c
    WHERE NOT EXISTS (
        SELECT 1
        FROM student_experiences e
        JOIN placement_drives d ON d.drive_id = e.drive_id
        WHERE d.company_id = c.company_id AND e.moderation_status = 'approved'
    )
    ORDER BY c.name;
END$$
DELIMITER ;
