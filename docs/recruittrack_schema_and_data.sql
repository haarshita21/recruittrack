CREATE DATABASE IF NOT EXISTS recruittrack;
USE recruittrack;

CREATE TABLE companies (
  company_id      INT AUTO_INCREMENT PRIMARY KEY,
  name            VARCHAR(100) NOT NULL UNIQUE,
  industry        VARCHAR(100),
  company_website VARCHAR(255),
  description     TEXT
);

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
);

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
);

CREATE TABLE assessment_topics (
  assessment_id INT NOT NULL,
  topic         VARCHAR(30) NOT NULL CHECK (topic IN ('DSA','DBMS','OOP','Operating Systems',
                'Computer Networks','Projects','Aptitude','HR')),
  PRIMARY KEY (assessment_id, topic),
  FOREIGN KEY (assessment_id) REFERENCES assessments(assessment_id) ON DELETE CASCADE
);

CREATE TABLE students (
  student_id         INT AUTO_INCREMENT PRIMARY KEY,
  first_name         VARCHAR(50) NOT NULL,
  middle_name        VARCHAR(50),
  last_name          VARCHAR(50),
  branch             VARCHAR(10) NOT NULL,
  graduation_year    INT NOT NULL,
  public_profile_url VARCHAR(255)
);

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
);

CREATE TABLE app_users (
  user_id       INT AUTO_INCREMENT PRIMARY KEY,
  email         VARCHAR(120) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role          ENUM('admin','student','alumni') NOT NULL,
  student_id    INT NULL,
  FOREIGN KEY (student_id) REFERENCES students(student_id)
);

CREATE TABLE sources (
  source_id           INT AUTO_INCREMENT PRIMARY KEY,
  source_type         ENUM('placement_cell','student','external') NOT NULL,
  source_url          VARCHAR(500),
  collection_date     DATE NOT NULL,
  verification_status ENUM('unverified','corroborated','verified','rejected') NOT NULL DEFAULT 'unverified'
);

CREATE TABLE student_experiences (
  experience_id     INT AUTO_INCREMENT PRIMARY KEY,
  drive_id          INT NOT NULL,
  student_id        INT NULL,
  source_id         INT NOT NULL,
  round_name        VARCHAR(100) NOT NULL,
  experience_date   DATE NOT NULL,
  moderation_status ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
  moderated_by      INT NULL,
  moderated_at      DATETIME NULL,
  FOREIGN KEY (drive_id)     REFERENCES placement_drives(drive_id),
  FOREIGN KEY (student_id)   REFERENCES students(student_id),
  FOREIGN KEY (source_id)    REFERENCES sources(source_id),
  FOREIGN KEY (moderated_by) REFERENCES app_users(user_id),
  INDEX idx_exp_drive_status (drive_id, moderation_status)
);

CREATE TABLE moderation_log (
  log_id        INT AUTO_INCREMENT PRIMARY KEY,
  experience_id INT NOT NULL,
  old_status    ENUM('pending','approved','rejected'),
  new_status    ENUM('pending','approved','rejected') NOT NULL,
  changed_by    INT NULL,
  changed_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
USE recruittrack;

INSERT INTO companies (name, industry, company_website, description) VALUES
('Microsoft', 'Software', 'https://www.microsoft.com', 'Product-based software company'),
('Infosys', 'IT Services', 'https://www.infosys.com', 'IT services and consulting'),
('Goldman Sachs', 'Finance', 'https://www.goldmansachs.com', 'Investment banking and financial services'),
('Bosch', 'Automotive / Embedded', 'https://www.bosch.in', 'Engineering and technology company');

INSERT INTO placement_drives (company_id, year, drive_date, role, package_lpa, eligibility_criteria, campus, drive_status) VALUES
(1, 2025, '2024-08-12', 'Software Engineer',   45.00, 'CGPA >= 8.0; CSE, ISE, ECE',     'on-campus', 'completed'),
(1, 2026, '2025-08-18', 'Software Engineer',   48.00, 'CGPA >= 8.0; CSE, ISE, ECE',     'on-campus', 'completed'),
(2, 2026, '2025-09-02', 'Systems Engineer',     6.50, 'CGPA >= 6.0; all branches',      'virtual',   'completed'),
(3, 2026, '2025-08-25', 'Analyst',             28.00, 'CGPA >= 7.5; CSE, ISE, ECE, EEE', 'on-campus', 'completed'),
(4, 2026, '2025-10-07', 'Embedded Engineer',   12.00, 'CGPA >= 7.0; ECE, EEE, ISE',     'on-campus', 'completed');

INSERT INTO assessments (drive_id, round_no, type, duration, difficulty_level, platform, question_count) VALUES
(1, 1, 'Online Test',         90, 'hard',   'HackerRank', 3),
(1, 2, 'Technical Interview', 60, 'hard',   'In-person',  NULL),
(2, 1, 'Online Test',         90, 'hard',   'HackerRank', 3),
(2, 2, 'Technical Interview', 60, 'medium', 'In-person',  NULL),
(2, 3, 'HR Interview',        30, 'easy',   'In-person',  NULL),
(3, 1, 'Online Test',        100, 'medium', 'AMCAT',      65),
(3, 2, 'HR Interview',        20, 'easy',   'Virtual',    NULL),
(4, 1, 'Online Test',         75, 'medium', 'HackerRank', 20),
(4, 2, 'Technical Interview', 45, 'medium', 'In-person',  NULL);

INSERT INTO assessment_topics (assessment_id, topic) VALUES
(1,'DSA'), (2,'DSA'), (2,'OOP'), (3,'DSA'), (4,'DSA'), (4,'DBMS'), (4,'Projects'),
(5,'HR'), (6,'Aptitude'), (6,'DSA'), (7,'HR'), (8,'Aptitude'), (8,'DSA'),
(9,'DBMS'), (9,'Operating Systems');

INSERT INTO students (first_name, middle_name, last_name, branch, graduation_year) VALUES
('Ananya', NULL, 'Rao',     'ISE', 2026),
('Karthik', 'S', 'Iyer',    'CSE', 2026),
('Meghana', NULL, 'Kulkarni','ECE', 2026),
('Rohan',  NULL, 'Shetty',  'ISE', 2026),
('Divya',  NULL, 'Nair',    'CSE', 2025);

INSERT INTO applications (student_id, drive_id, application_date, outcome, final_status) VALUES
(1, 2, '2025-08-10', 'HR Interview',        'selected'),
(2, 2, '2025-08-10', 'Technical Interview', 'not_selected'),
(4, 2, '2025-08-11', 'Online Test',         'not_selected'),
(1, 3, '2025-08-28', 'HR Interview',        'withdrawn'),
(3, 3, '2025-08-28', 'HR Interview',        'selected'),
(4, 3, '2025-08-29', 'HR Interview',        'selected'),
(2, 4, '2025-08-20', 'HR Interview',        'selected'),
(5, 1, '2024-08-05', 'Technical Interview', 'selected');

INSERT INTO app_users (email, password_hash, role, student_id) VALUES
('admin@recruittrack.test',  '$2b$12$examplehashadmin',  'admin',  NULL),
('ananya@recruittrack.test', '$2b$12$examplehashalumni', 'alumni', 1),
('divya@recruittrack.test',  '$2b$12$examplehashalumni2','alumni', 5);

INSERT INTO sources (source_type, source_url, collection_date, verification_status) VALUES
('student',        NULL, '2025-08-20', 'verified'),
('student',        NULL, '2025-09-05', 'unverified'),
('placement_cell', NULL, '2025-09-01', 'verified'),
('external', 'https://www.reddit.com/r/developersIndia/example-post', '2025-11-10', 'unverified');

INSERT INTO student_experiences (drive_id, student_id, source_id, round_name, experience_date, moderation_status, moderated_by, moderated_at) VALUES
(2, 1,    1, 'Technical Interview', '2025-08-19', 'approved', 1, '2025-08-22 10:15:00'),
(3, 1,    2, 'Online Test',         '2025-09-03', 'pending',  NULL, NULL),
(2, NULL, 3, 'Online Test',         '2025-08-18', 'approved', 1, '2025-09-02 09:00:00'),
(5, NULL, 4, 'Technical Interview', '2025-10-08', 'pending',  NULL, NULL);