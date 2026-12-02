USE recruittrack_merged_demo;

-- Demo day, for MySQL Workbench (Auto-Commit ON). Run one block at a time (Ctrl+Enter).
-- Everything that changes data is rolled back, so it can be run again.

-- ============ A. The report's queries (same outputs as the report, if the demo data is fresh) ============

-- Q1
SELECT c.name AS company, d.year, d.role, d.package_lpa, d.recruitment_month, d.drive_status
FROM companies c
JOIN placement_drives d ON d.company_id = c.company_id
WHERE c.name = 'Microsoft'
ORDER BY d.year;

-- Q2
SELECT a.round_no, a.type, a.duration, a.difficulty_level, a.platform,
       GROUP_CONCAT(t.topic ORDER BY t.topic SEPARATOR ', ') AS topics
FROM assessments a
LEFT JOIN assessment_topics t ON t.assessment_id = a.assessment_id
WHERE a.drive_id = 2
GROUP BY a.assessment_id, a.round_no, a.type, a.duration, a.difficulty_level, a.platform
ORDER BY a.round_no;

-- Q3
SELECT t.topic, COUNT(*) AS assessments_covering_topic
FROM assessment_topics t
GROUP BY t.topic
ORDER BY assessments_covering_topic DESC, t.topic;

-- Q4
SELECT c.name AS company, d.year, s.branch,
       COUNT(*) AS applied,
       SUM(a.final_status = 'selected') AS selected
FROM applications a
JOIN students s         ON s.student_id = a.student_id
JOIN placement_drives d ON d.drive_id   = a.drive_id
JOIN companies c        ON c.company_id = d.company_id
GROUP BY c.name, d.year, s.branch
ORDER BY c.name, d.year, s.branch;

-- Q5
SELECT e.experience_id, c.name AS company, d.year, e.round_name,
       CASE WHEN s.student_id IS NULL THEN 'Placement cell / external'
            ELSE CONCAT(s.branch, ' student, ', s.graduation_year, ' batch')
       END AS display_identity,
       src.source_type, src.verification_status
FROM student_experiences e
JOIN placement_drives d ON d.drive_id   = e.drive_id
JOIN companies c        ON c.company_id = d.company_id
JOIN sources src        ON src.source_id = e.source_id
LEFT JOIN students s    ON s.student_id = e.student_id
WHERE e.moderation_status = 'approved'
ORDER BY e.experience_id;

-- Q6
SELECT c.company_id, c.name AS company
FROM companies c
WHERE NOT EXISTS (
  SELECT 1
  FROM student_experiences e
  JOIN placement_drives d ON d.drive_id = e.drive_id
  WHERE d.company_id = c.company_id AND e.moderation_status = 'approved'
)
ORDER BY c.name;

-- Q7
SELECT e.experience_id, c.name AS company, e.round_name, src.source_type,
       src.verification_status, DATEDIFF('2025-11-25', e.experience_date) AS days_waiting
FROM student_experiences e
JOIN sources src        ON src.source_id = e.source_id
JOIN placement_drives d ON d.drive_id    = e.drive_id
JOIN companies c        ON c.company_id  = d.company_id
WHERE e.moderation_status = 'pending'
ORDER BY e.experience_date;

-- ============ B. Audit trigger + approval transaction ============
START TRANSACTION;
UPDATE student_experiences SET moderation_status = 'approved', moderated_by = 1, moderated_at = NOW() WHERE experience_id = 2;
SELECT * FROM moderation_log WHERE experience_id = 2;   -- 1 row, written by the trigger
ROLLBACK;
SELECT * FROM moderation_log WHERE experience_id = 2;   -- 0 rows: status change and audit row go together

-- ============ C. Stored procedure: companies without an approved experience ============
CALL sp_fallback_companies();                           -- Bosch, Goldman Sachs, Infosys
START TRANSACTION;
UPDATE student_experiences SET moderation_status = 'approved', moderated_by = 1 WHERE experience_id = 2;
CALL sp_fallback_companies();                           -- Infosys is gone
ROLLBACK;
CALL sp_fallback_companies();                           -- Infosys is back

-- ============ D. View and derived attribute ============
SELECT company_name, year, round_no, type, topics FROM v_assessment_details ORDER BY company_name, year, round_no;
SELECT drive_id, drive_date, recruitment_month FROM placement_drives;   -- month computed from the date

-- ============ E. Constraints: remove the "-- " and run ONE line; each must fail ============
-- INSERT INTO placement_drives (company_id, year, role) VALUES (1, 2026, 'Software Engineer');   -- 1062: duplicate drive
-- INSERT INTO assessment_topics VALUES (1, 'Cooking');                                           -- 3819: not one of the 8 topics
-- INSERT INTO placement_drives (company_id, year, role) VALUES (1, 1999, 'X');                   -- 3819: year out of range
-- UPDATE placement_drives SET recruitment_month = 3 WHERE drive_id = 1;                          -- 3105: generated column
