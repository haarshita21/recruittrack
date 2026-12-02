"""Give the three seed accounts of sql/seed_merged.sql real password hashes (merged app, INTEGRATION_PLAN.md C.7).

    python backend\\seed_users.py          (from the project root, with the .venv active)

Users 1 = admin, 2 = alumni, 3 = student. The passwords come from the root .env, never from this file:
    SEED_ADMIN_PASSWORD, SEED_ALUMNI_PASSWORD, SEED_STUDENT_PASSWORD
Nothing secret is printed. Only the database recruittrack_merged is accepted; any other is refused.
Re-running it simply sets the hashes again (e.g. after changing a password in .env).

Before the merge this file created Person 1's demo accounts with passwords written in the code (e.g. Admin@123).
That can't stay: the repository is shared, so anyone could read them.
"""
import os
import sys

from auth import hash_password
from database.connection import get_connection  # loads the root .env

ALLOWED_DATABASE = "recruittrack_merged"
MIN_LENGTH = 8

# user_id -> (role it must have, .env variable with its password)
SEED_USERS = {
    1: ("admin", "SEED_ADMIN_PASSWORD"),
    2: ("alumni", "SEED_ALUMNI_PASSWORD"),
    3: ("student", "SEED_STUDENT_PASSWORD"),
}


class Refused(Exception):
    pass


def set_seed_passwords():
    passwords = {}
    for user_id, (_, variable) in SEED_USERS.items():
        value = os.getenv(variable, "")
        if len(value) < MIN_LENGTH:
            raise Refused(f"{variable} is missing in .env or shorter than {MIN_LENGTH} characters.")
        passwords[user_id] = value

    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT DATABASE() AS db")
        database = cur.fetchone()["db"]
        if database != ALLOWED_DATABASE:
            raise Refused(f"connected to '{database}', but only {ALLOWED_DATABASE} may be changed.")

        for user_id, (role, _) in SEED_USERS.items():
            cur.execute("SELECT role FROM app_users WHERE user_id = %s", (user_id,))
            row = cur.fetchone()
            if row is None or row["role"] != role:
                raise Refused(f"user {user_id} must exist with role {role} (load sql/seed_merged.sql first).")
            cur.execute(
                "UPDATE app_users SET password_hash = %s WHERE user_id = %s",
                (hash_password(passwords[user_id]), user_id),
            )
        conn.commit()  # all three or none
        return [(user_id, role) for user_id, (role, _) in SEED_USERS.items()]
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        done = set_seed_passwords()
    except Refused as exc:
        sys.exit(f"Nothing changed: {exc}")
    print("Password hashes set for: " + ", ".join(f"user {uid} ({role})" for uid, role in done))
