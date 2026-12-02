-- ONE-TIME migration for a database created before round_no existed (run it once, then never again).
-- A fresh install does not need this: sql/dev_stubs.sql already has round_no.
-- Load with:  mysql -u root -p recruittrack -e "source sql/migrate_step7.sql"

-- 1. Add the column as NULL first (existing rows have no value yet).
ALTER TABLE assessments ADD COLUMN round_no INT NULL AFTER drive_id;

-- 2. Backfill: number each drive's existing assessments 1, 2, 3 ... in entry order.
--    ROW_NUMBER() OVER (PARTITION BY drive_id ...) restarts the count for every drive.
UPDATE assessments a
JOIN (
    SELECT assessment_id,
           ROW_NUMBER() OVER (PARTITION BY drive_id ORDER BY assessment_id) AS rn
    FROM assessments
) numbered ON numbered.assessment_id = a.assessment_id
SET a.round_no = numbered.rn;

-- 3. Now every row has a value: make it required and add the rules.
ALTER TABLE assessments
    MODIFY round_no INT NOT NULL,
    ADD CONSTRAINT uq_assessment_round UNIQUE (drive_id, round_no),
    ADD CONSTRAINT chk_round_no CHECK (round_no >= 1);
