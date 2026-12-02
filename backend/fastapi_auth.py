"""Person 1's admin check for her FastAPI routers (routers/admin.py).

Merged app: it is now the same check as everywhere else, backend/services/auth.py (Bearer token, role and
account_status read from the database). Before, this file had its own copy that compared the old uppercase values
("ADMIN", "ACTIVE"), which no longer exist in app_users. One shared check means one place to get right, and the
tests' login override (backend/tests/conftest.py) covers her endpoints too.

Not logged in: 401. Inactive (alumnus awaiting approval) or not an admin: 403. Returns {"user_id", "role"}.
"""
from backend.services.auth import require_role

require_admin = require_role("admin")
