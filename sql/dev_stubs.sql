-- TEMPORARY stand-ins for Person 1's tables, so Person 2's code can run now.
-- Delete this file's tables (and stop loading it) once Person 1's sql/schema.sql exists.
-- Columns match the full-project schema in docs/recruittrack_schema_and_data.sql (mid-term report).
-- Load with:  mysql -u root -p recruittrack -e "source sql/dev_stubs.sql"

CREATE TABLE IF NOT EXISTS companies (
    company_id      INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(100) NOT NULL UNIQUE,
    industry        VARCHAR(100) NULL,
    company_website VARCHAR(255) NULL,
    description     TEXT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS placement_drives (
    drive_id             INT AUTO_INCREMENT PRIMARY KEY,
    company_id           INT NOT NULL,
    year                 INT NOT NULL,
    drive_date           DATE NULL,
    -- derived attribute (dashed oval in the ER): computed by MySQL from drive_date, never typed in
    recruitment_month    INT GENERATED ALWAYS AS (MONTH(drive_date)) STORED,
    role                 VARCHAR(100) NOT NULL,
    package_lpa          DECIMAL(5,2) NULL,
    eligibility_criteria VARCHAR(255) NULL,
    campus               ENUM('on-campus', 'off-campus', 'virtual') DEFAULT 'on-campus',
    drive_status         ENUM('upcoming', 'ongoing', 'completed') NOT NULL DEFAULT 'upcoming',
    CONSTRAINT chk_drive_year CHECK (year BETWEEN 2000 AND 2100),
    CONSTRAINT chk_drive_package CHECK (package_lpa >= 0),
    CONSTRAINT uq_drive UNIQUE (company_id, year, role),
    CONSTRAINT fk_drive_company FOREIGN KEY (company_id) REFERENCES companies (company_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS students (
    student_id         INT AUTO_INCREMENT PRIMARY KEY,
    first_name         VARCHAR(50) NOT NULL,
    middle_name        VARCHAR(50) NULL,
    last_name          VARCHAR(50) NULL,
    branch             VARCHAR(10) NOT NULL,
    graduation_year    INT NOT NULL,
    public_profile_url VARCHAR(255) NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS applications (
    application_id   INT AUTO_INCREMENT PRIMARY KEY,
    student_id       INT NOT NULL,
    drive_id         INT NOT NULL,
    application_date DATE NOT NULL,
    outcome          VARCHAR(50) NULL,      -- last round reached, e.g. 'Technical Interview'
    final_status     ENUM('selected', 'not_selected', 'withdrawn', 'in_progress') NOT NULL DEFAULT 'in_progress',
    CONSTRAINT uq_application UNIQUE (student_id, drive_id),
    CONSTRAINT fk_app_student FOREIGN KEY (student_id) REFERENCES students (student_id),
    CONSTRAINT fk_app_drive   FOREIGN KEY (drive_id)   REFERENCES placement_drives (drive_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS app_users (
    user_id       INT AUTO_INCREMENT PRIMARY KEY,
    email         VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          ENUM('admin', 'student', 'alumni') NOT NULL,
    student_id    INT NULL,
    CONSTRAINT fk_user_student FOREIGN KEY (student_id) REFERENCES students (student_id)
) ENGINE=InnoDB;

-- Drive 1:N Assessment (no attributes on the relationship), columns as in our ER diagram.
CREATE TABLE IF NOT EXISTS assessments (
    assessment_id    INT AUTO_INCREMENT PRIMARY KEY,
    drive_id         INT NOT NULL,
    round_no         INT NOT NULL,              -- 1, 2, 3 ... order of rounds within the drive
    type             VARCHAR(50) NOT NULL,      -- 'Online Test', 'Technical Interview', 'HR Interview', ...
    duration         INT NULL,                  -- minutes
    difficulty_level ENUM('easy', 'medium', 'hard') NULL,
    platform         VARCHAR(50) NULL,          -- free text: HackerRank, Mettl, AMCAT, In-person ...
    question_count   INT NULL,
    CONSTRAINT uq_assessment_round UNIQUE (drive_id, round_no),   -- one "round 2" per drive
    CONSTRAINT chk_round_no CHECK (round_no >= 1),
    CONSTRAINT chk_duration CHECK (duration > 0),
    CONSTRAINT chk_question_count CHECK (question_count >= 0),
    CONSTRAINT fk_assessment_drive FOREIGN KEY (drive_id) REFERENCES placement_drives (drive_id)
) ENGINE=InnoDB;

-- "topics" is a multivalued attribute of Assessment, split into its own table for 1NF.
-- Same 8 labels as the NLP tagger, so assessment topics and experience topics can be compared.
CREATE TABLE IF NOT EXISTS assessment_topics (
    assessment_id INT NOT NULL,
    topic         VARCHAR(30) NOT NULL,
    PRIMARY KEY (assessment_id, topic),
    CONSTRAINT chk_assessment_topic CHECK (topic IN (
        'DSA', 'DBMS', 'OOP', 'Operating Systems', 'Computer Networks', 'Projects', 'Aptitude', 'HR')),
    CONSTRAINT fk_topic_assessment FOREIGN KEY (assessment_id)
        REFERENCES assessments (assessment_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Seed data with fixed ids, so manual tests can use drive_id = 1 and X-Debug-User: 2.
INSERT IGNORE INTO companies (company_id, name) VALUES (1, 'Example Tech'), (2, 'Sample Systems');
INSERT IGNORE INTO placement_drives (drive_id, company_id, year, role) VALUES
    (1, 1, 2026, 'SDE Intern'),
    (2, 1, 2025, 'SDE Intern'),
    (3, 2, 2026, 'Analyst');
INSERT IGNORE INTO students (student_id, first_name, last_name, branch, graduation_year)
    VALUES (1, 'Test', 'Student', 'ISE', 2026);
-- Placeholder hashes: not real bcrypt hashes, so nobody can log in with these until real auth exists.
INSERT IGNORE INTO app_users (user_id, email, password_hash, role, student_id) VALUES
    (1, 'admin1@recruittrack.test',  '!placeholder-not-a-hash', 'admin',  NULL),
    (2, 'alumni1@recruittrack.test', '!placeholder-not-a-hash', 'alumni', 1);

-- Made-up demo assessments (not real RVCE data).
INSERT IGNORE INTO assessments
    (assessment_id, drive_id, round_no, type, duration, difficulty_level, platform, question_count) VALUES
    (1, 1, 1, 'Online Test',         90, 'medium', 'HackerRank', 3),
    (2, 1, 2, 'Technical Interview', 45, 'hard',   'In-person',  NULL),
    (3, 1, 3, 'HR Interview',        20, 'easy',   'In-person',  NULL),
    (4, 2, 1, 'Online Test',         60, 'easy',   'HackerRank', 2),
    (5, 2, 2, 'Technical Interview', 40, 'medium', 'In-person',  NULL),
    (6, 3, 1, 'Online Test',         75, 'medium', 'AMCAT',      40),
    (7, 3, 2, 'Group Discussion',    30, NULL,     'In-person',  NULL);
INSERT IGNORE INTO assessment_topics (assessment_id, topic) VALUES
    (1, 'DSA'), (1, 'Aptitude'),
    (2, 'DSA'), (2, 'DBMS'), (2, 'Operating Systems'), (2, 'Projects'),
    (3, 'HR'),
    (4, 'DSA'),
    (5, 'OOP'), (5, 'DBMS'),
    (6, 'Aptitude'), (6, 'Computer Networks'),
    (7, 'HR');
