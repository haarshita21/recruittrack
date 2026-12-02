-- Person 2's MySQL tables. Load AFTER Person 1's schema (or sql/dev_stubs.sql for now),
-- because student_experiences has foreign keys to placement_drives and students.
-- Load with:  mysql -u root -p recruittrack -e "source sql/person2_tables.sql"

-- Where a piece of information came from, and how far we trust that origin.
-- Credibility of the SOURCE is kept separate from moderation of each EXPERIENCE.
CREATE TABLE IF NOT EXISTS sources (
    source_id           INT AUTO_INCREMENT PRIMARY KEY,
    source_type         ENUM('placement_cell', 'student', 'external') NOT NULL,
    source_url          VARCHAR(500) NULL,
    collection_date     DATE NOT NULL,
    verification_status ENUM('unverified', 'corroborated', 'verified', 'rejected')
                        NOT NULL DEFAULT 'unverified'
) ENGINE=InnoDB;

-- Structured facts about one interview experience. The text itself lives in MongoDB
-- (collection "experiences"), linked by experience_id.
-- moderation_status stays here in MySQL so the approval transaction and the audit trigger work.
CREATE TABLE IF NOT EXISTS student_experiences (
    experience_id     INT AUTO_INCREMENT PRIMARY KEY,
    drive_id          INT NOT NULL,
    student_id        INT NULL,          -- NULL for external items (partial participation)
    source_id         INT NOT NULL,
    round_name        VARCHAR(100) NOT NULL,
    experience_date   DATE NOT NULL,
    moderation_status ENUM('pending', 'approved', 'rejected') NOT NULL DEFAULT 'pending',
    moderated_by      INT NULL,          -- app_users.user_id of the admin who approved/rejected
    moderated_at      DATETIME NULL,
    created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,   -- ours; not in the report schema
    CONSTRAINT fk_exp_drive     FOREIGN KEY (drive_id)     REFERENCES placement_drives (drive_id),
    CONSTRAINT fk_exp_student   FOREIGN KEY (student_id)   REFERENCES students (student_id),
    CONSTRAINT fk_exp_source    FOREIGN KEY (source_id)    REFERENCES sources (source_id),
    CONSTRAINT fk_exp_moderator FOREIGN KEY (moderated_by) REFERENCES app_users (user_id),
    -- report schema: drive first, so it also serves the foreign key on drive_id
    INDEX idx_exp_drive_status (drive_id, moderation_status),
    -- ours: status first, for queries filtering on status alone (admin queue, public list without a drive)
    INDEX idx_exp_status_drive (moderation_status, drive_id)
) ENGINE=InnoDB;

-- Audit trail: one row per moderation_status change, written ONLY by the trigger
-- trg_experience_moderation_log (sql/person2_programs.sql), never by application code.
-- No foreign keys on purpose: an audit log must outlive the rows it describes.
-- ENUM: only the three real statuses can be logged (same as the report schema; ours also makes old_status NOT NULL).
CREATE TABLE IF NOT EXISTS moderation_log (
    log_id        INT AUTO_INCREMENT PRIMARY KEY,
    experience_id INT NOT NULL,
    old_status    ENUM('pending', 'approved', 'rejected') NOT NULL,
    new_status    ENUM('pending', 'approved', 'rejected') NOT NULL,
    changed_by    INT NULL,              -- NULL when changed outside the API (e.g. Workbench)
    changed_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_log_experience (experience_id, changed_at)
) ENGINE=InnoDB;

-- One row per finished Excel import, written in the same transaction as the imported rows.
-- A failed import is rolled back completely, so it leaves no row here. The file itself is not stored.
CREATE TABLE IF NOT EXISTS import_batches (
    batch_id           INT AUTO_INCREMENT PRIMARY KEY,
    imported_by        INT NOT NULL,
    imported_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    file_name          VARCHAR(255) NOT NULL,
    file_sha256        CHAR(64) NOT NULL,    -- fingerprint: which file was it?
    companies_added    INT NOT NULL,
    drives_added       INT NOT NULL,
    students_added     INT NOT NULL,
    assessments_added  INT NOT NULL,
    topics_added       INT NOT NULL,
    applications_added INT NOT NULL,
    duplicates_skipped INT NOT NULL,
    CONSTRAINT fk_batch_user FOREIGN KEY (imported_by) REFERENCES app_users (user_id)
) ENGINE=InnoDB;
