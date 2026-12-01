"""Ensure demonstration accounts have secure password hashes in app_users."""
from auth import hash_password
from database.connection import get_connection

DEMO_USERS = [
    {
        "email": "admin@recruittrack.rvce.edu.in",
        "password": "Admin@123",
        "role": "ADMIN",
        "student_type": "CURRENT",
        "account_status": "ACTIVE",
        "student": None,
    },
    {
        "email": "aditya.cs22@rvce.edu.in",
        "password": "Student@123",
        "role": "STUDENT",
        "student_type": "CURRENT",
        "account_status": "ACTIVE",
        "student": {
            "name": "Aditya Sharma",
            "branch": "Computer Science and Engineering",
            "graduation_year": 2026,
            "public_profile_url": "https://linkedin.com/in/aditya-rvce",
        },
    },
    {
        "email": "rahul.cs21@rvce.edu.in",
        "password": "Alumni@123",
        "role": "STUDENT",
        "student_type": "ALUMNI",
        "account_status": "ACTIVE",
        "student": {
            "name": "Rahul Verma",
            "branch": "Computer Science and Engineering",
            "graduation_year": 2025,
            "public_profile_url": "https://linkedin.com/in/rahul-rvce",
        },
    },
    {
        "email": "ananya.cs21@rvce.edu.in",
        "password": "Alumni@123",
        "role": "STUDENT",
        "student_type": "ALUMNI",
        "account_status": "INACTIVE",
        "student": {
            "name": "Ananya Kulkarni",
            "branch": "Computer Science and Engineering",
            "graduation_year": 2025,
            "public_profile_url": "https://linkedin.com/in/ananya-rvce",
        },
    },
]


def ensure_demo_users(force_reset_passwords: bool = False):
    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(dictionary=True)

        for entry in DEMO_USERS:
            cur.execute("SELECT * FROM app_users WHERE email = %s", (entry["email"],))
            existing = cur.fetchone()
            pw_hash = hash_password(entry["password"])

            if existing:
                needs_hash = force_reset_passwords or (
                    not existing["password_hash"]
                    or "placeholder" in existing["password_hash"]
                    or not (
                        existing["password_hash"].startswith("pbkdf2:")
                        or existing["password_hash"].startswith("scrypt:")
                    )
                )
                if needs_hash:
                    cur.execute(
                        "UPDATE app_users SET password_hash = %s WHERE user_id = %s",
                        (pw_hash, existing["user_id"]),
                    )
                continue

            student_id = None
            if entry["student"]:
                st = entry["student"]
                cur.execute(
                    """
                    SELECT student_id FROM students
                    WHERE name = %s AND branch = %s AND graduation_year = %s
                    LIMIT 1
                    """,
                    (st["name"], st["branch"], st["graduation_year"]),
                )
                st_row = cur.fetchone()
                if st_row:
                    student_id = st_row["student_id"]
                else:
                    cur.execute(
                        """
                        INSERT INTO students (name, branch, graduation_year, public_profile_url)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (st["name"], st["branch"], st["graduation_year"], st["public_profile_url"]),
                    )
                    student_id = cur.lastrowid

            cur.execute(
                """
                INSERT INTO app_users (student_id, email, password_hash, role, student_type, account_status)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    student_id,
                    entry["email"],
                    pw_hash,
                    entry["role"],
                    entry["student_type"],
                    entry["account_status"],
                ),
            )

        conn.commit()
    finally:
        if cur is not None:
            cur.close()
        if conn is not None and conn.is_connected():
            conn.close()


if __name__ == "__main__":
    ensure_demo_users(force_reset_passwords=True)
    print("Demo users initialized with secure password hashes.")
