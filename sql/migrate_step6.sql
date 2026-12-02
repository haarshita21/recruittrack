-- ONE-TIME migration for a database created before Step 6 (run it once, then never again).
-- A fresh install does not need this: sql/person2_tables.sql already has these columns.
-- Load with:  mysql -u root -p recruittrack -e "source sql/migrate_step6.sql"

ALTER TABLE student_experiences
    ADD COLUMN moderated_by INT NULL AFTER moderation_status,
    ADD COLUMN moderated_at TIMESTAMP NULL AFTER moderated_by,
    ADD CONSTRAINT fk_exp_moderator FOREIGN KEY (moderated_by) REFERENCES app_users (user_id);
