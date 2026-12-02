-- RecruitTrack merged schema: the 7 core tables of the mid-term report (docs/recruittrack_schema_and_data.sql),
-- without data, plus app_users.account_status for Person 1's login (alumni wait for an admin's approval).
--
-- THIS FILE REPLACES database/schema.sql. That file is Person 1's OLD schema: it starts with DROP TABLE IF EXISTS
-- on every table and has other column names. NEVER RUN database/schema.sql.
--
-- Load order on an EMPTY database (INTEGRATION_PLAN.md, step B):
--   sql/schema.sql -> sql/person2_tables.sql -> sql/person2_programs.sql -> sql/seed_merged.sql
-- No DROP and no IF NOT EXISTS on purpose: on a database that already has these tables this file stops with
-- "table already exists" instead of changing anything.
-- sources, student_experiences, moderation_log and import_batches are NOT here: they are in sql/person2_tables.sql
-- (if the report's versions existed first, Person 2's would be skipped and student_experiences would lack created_at).

CREATE TABLE companies (
  company_id      INT AUTO_INCREMENT PRIMARY KEY,
  name            VARCHAR(100) NOT NULL UNIQUE,
  industry        VARCHAR(100),
  company_website VARCHAR(255),
  description     TEXT
) ENGINE=InnoDB;

CREATE TABLE placement_drives (
  drive_id             INT AUTO_INCREMENT PRIMARY KEY,
  company_id           INT NOT NULL,
  year                 INT NOT NULL CHECK (year BETWEEN 2000 AND 2100),
  drive_date           DATE,
  recruitment_month    INT GENERATED ALWAYS AS (MONTH(drive_date)) STORED,
  role                 VARCHAR(100) NOT NULL,
  package_lpa          DECIMAL(5,2) CHECK (package_lpa >= 0),
  eligibility_criteria VARCHAR(255),
  campus               ENUM('on-campus','off-campus','virtual') DEFAULT 'on-campus',
  drive_status         ENUM('upcoming','ongoing','completed') NOT NULL DEFAULT 'upcoming',
  UNIQUE (company_id, year, role),
  FOREIGN KEY (company_id) REFERENCES companies(company_id)
) ENGINE=InnoDB;

CREATE TABLE assessments (
  assessment_id    INT AUTO_INCREMENT PRIMARY KEY,
  drive_id         INT NOT NULL,
  round_no         INT NOT NULL CHECK (round_no >= 1),
  type             VARCHAR(50) NOT NULL,
  duration         INT CHECK (duration > 0),
  difficulty_level ENUM('easy','medium','hard'),
  platform         VARCHAR(50),
  question_count   INT CHECK (question_count >= 0),
  UNIQUE (drive_id, round_no),
  FOREIGN KEY (drive_id) REFERENCES placement_drives(drive_id)
) ENGINE=InnoDB;

CREATE TABLE assessment_topics (
  assessment_id INT NOT NULL,
  topic         VARCHAR(30) NOT NULL CHECK (topic IN ('DSA','DBMS','OOP','Operating Systems',
                'Computer Networks','Projects','Aptitude','HR')),
  PRIMARY KEY (assessment_id, topic),
  FOREIGN KEY (assessment_id) REFERENCES assessments(assessment_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE students (
  student_id         INT AUTO_INCREMENT PRIMARY KEY,
  first_name         VARCHAR(50) NOT NULL,
  middle_name        VARCHAR(50),
  last_name          VARCHAR(50),
  branch             VARCHAR(10) NOT NULL,
  graduation_year    INT NOT NULL,
  public_profile_url VARCHAR(255)
) ENGINE=InnoDB;

CREATE TABLE applications (
  application_id   INT AUTO_INCREMENT PRIMARY KEY,
  student_id       INT NOT NULL,
  drive_id         INT NOT NULL,
  application_date DATE NOT NULL,
  outcome          VARCHAR(50),
  final_status     ENUM('selected','not_selected','withdrawn','in_progress') NOT NULL DEFAULT 'in_progress',
  UNIQUE (student_id, drive_id),
  FOREIGN KEY (student_id) REFERENCES students(student_id),
  FOREIGN KEY (drive_id)   REFERENCES placement_drives(drive_id)
) ENGINE=InnoDB;

CREATE TABLE app_users (
  user_id        INT AUTO_INCREMENT PRIMARY KEY,
  email          VARCHAR(120) NOT NULL UNIQUE,
  password_hash  VARCHAR(255) NOT NULL,
  role           ENUM('admin','student','alumni') NOT NULL,
  -- Merged app only (not in the report schema): Person 1's login refuses inactive accounts.
  -- A registered alumnus starts inactive until an admin approves (step C). Has a DEFAULT, so other inserts still work.
  account_status ENUM('active','inactive') NOT NULL DEFAULT 'active',
  student_id     INT NULL,
  FOREIGN KEY (student_id) REFERENCES students(student_id)
) ENGINE=InnoDB;
