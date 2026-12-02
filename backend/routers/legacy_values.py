"""Old names and values Person 1's frontend expects, made from the merged schema (INTEGRATION_PLAN.md step D).

Her pages were written for her old schema (database/schema.sql, not used any more). Instead of changing every page,
her routers translate in SQL, using the fragments below, so her response shapes stay the same:

    merged schema (sql/schema.sql)                     -> what her frontend reads
    placement_drives.package_lpa                       -> package
    drive_status 'upcoming' | 'ongoing' | 'completed'  -> 'UPCOMING' | 'ONGOING' | 'COMPLETED'   (no CANCELLED any more)
    applications.final_status                          -> outcome 'SELECTED' | 'REJECTED' | 'WITHDRAWN' | 'IN_PROGRESS'
    assessments.type, duration                         -> assessment_type, duration_minutes
    difficulty_level 'easy' | 'medium' | 'hard'        -> 'EASY' | 'MEDIUM' | 'HARD'               (no MIXED any more)
    assessment_topics.topic                            -> topic_name
    student_experiences.moderation_status 'approved'   -> (only approved ones are shown; text from MongoDB)

These are fixed SQL text with no user input in them; every value from a request still goes in as a parameter.
"""

# applications: final_status -> her old "outcome" values. not_selected was called REJECTED in her schema.
# (applications.outcome in the merged schema is free text: the last round reached. Her pages never show it.)
OUTCOME = (
    "CASE ap.final_status WHEN 'selected' THEN 'SELECTED' WHEN 'not_selected' THEN 'REJECTED' "
    "WHEN 'withdrawn' THEN 'WITHDRAWN' ELSE 'IN_PROGRESS' END"
)

DRIVE_STATUSES = ("UPCOMING", "ONGOING", "COMPLETED")


def drive_status_filter(value: str) -> str:
    """Her filters send 'COMPLETED'; the column holds 'completed'. CANCELLED no longer exists: it simply matches nothing."""
    return value.strip().lower()
