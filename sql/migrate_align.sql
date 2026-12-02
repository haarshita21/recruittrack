-- ONE-TIME migration: brings a database made from the older stub files in line with the
-- report schema (docs/recruittrack_schema_and_data.sql). Run once, AFTER migrate_step6/step7.
-- A fresh install does not need this: sql/dev_stubs.sql and sql/person2_tables.sql already match.
-- Load with:  mysql -u root -p recruittrack -e "source sql/migrate_align.sql"

-- companies: report size for name + three descriptive columns
ALTER TABLE companies
    MODIFY name VARCHAR(100) NOT NULL,
    ADD COLUMN industry        VARCHAR(100) NULL,
    ADD COLUMN company_website VARCHAR(255) NULL,
    ADD COLUMN description     TEXT NULL;

-- placement_drives: INT year with a range check, plus the drive details
ALTER TABLE placement_drives
    MODIFY year INT NOT NULL,
    ADD COLUMN drive_date           DATE NULL AFTER year,
    ADD COLUMN package_lpa          DECIMAL(5,2) NULL AFTER role,
    ADD COLUMN eligibility_criteria VARCHAR(255) NULL AFTER package_lpa,
    ADD COLUMN campus               ENUM('on-campus', 'off-campus', 'virtual') DEFAULT 'on-campus' AFTER eligibility_criteria,
    ADD COLUMN drive_status         ENUM('upcoming', 'ongoing', 'completed') NOT NULL DEFAULT 'upcoming' AFTER campus,
    ADD CONSTRAINT chk_drive_year    CHECK (year BETWEEN 2000 AND 2100),
    ADD CONSTRAINT chk_drive_package CHECK (package_lpa >= 0);

-- derived attribute: MySQL computes it from drive_date (separate step, after drive_date exists)
ALTER TABLE placement_drives
    ADD COLUMN recruitment_month INT GENERATED ALWAYS AS (MONTH(drive_date)) STORED AFTER drive_date;

ALTER TABLE assessments ADD CONSTRAINT chk_duration CHECK (duration > 0);

ALTER TABLE students MODIFY graduation_year INT NOT NULL;

CREATE TABLE IF NOT EXISTS applications (
    application_id   INT AUTO_INCREMENT PRIMARY KEY,
    student_id       INT NOT NULL,
    drive_id         INT NOT NULL,
    application_date DATE NOT NULL,
    outcome          VARCHAR(50) NULL,
    final_status     ENUM('selected', 'not_selected', 'withdrawn', 'in_progress') NOT NULL DEFAULT 'in_progress',
    CONSTRAINT uq_application UNIQUE (student_id, drive_id),
    CONSTRAINT fk_app_student FOREIGN KEY (student_id) REFERENCES students (student_id),
    CONSTRAINT fk_app_drive   FOREIGN KEY (drive_id)   REFERENCES placement_drives (drive_id)
) ENGINE=InnoDB;

-- app_users: username -> email + password_hash.
-- Existing users get <username>@recruittrack.test and a placeholder that is NOT a valid hash,
-- so nobody can log in with it; real auth will set real hashes.
ALTER TABLE app_users
    ADD COLUMN email         VARCHAR(120) NULL AFTER user_id,
    ADD COLUMN password_hash VARCHAR(255) NULL AFTER email;
UPDATE app_users
    SET email = CONCAT(username, '@recruittrack.test'), password_hash = '!placeholder-not-a-hash';
ALTER TABLE app_users
    MODIFY email VARCHAR(120) NOT NULL,
    MODIFY password_hash VARCHAR(255) NOT NULL,
    ADD UNIQUE KEY email (email),
    DROP COLUMN username;

-- student_experiences: experience_date becomes required.
-- ASSUMPTION: rows submitted without a date get the date they were submitted on.
UPDATE student_experiences SET experience_date = DATE(created_at) WHERE experience_date IS NULL;
ALTER TABLE student_experiences
    MODIFY experience_date DATE NOT NULL,
    MODIFY moderated_at DATETIME NULL,
    ADD INDEX idx_exp_drive_status (drive_id, moderation_status);
