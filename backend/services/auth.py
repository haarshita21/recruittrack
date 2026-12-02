"""The real login check for every protected endpoint (replaces the temporary auth_stub.py).

Contract (docs/MERGE_GUIDE.md 1.2): get_current_user() returns {"user_id": int, "role": "admin" | "student" | "alumni"}
or answers 401; require_role(*roles) builds on it and answers 403 for any other role.

The token is Person 1's (POST /api/auth/login, itsdangerous, signed with SECRET_KEY, valid 24 hours), sent as
"Authorization: Bearer <token>". The token only says WHO it is. Role and account status are read from the database
on every request, so a role change or a deactivated account counts at once, not only after the token expires.
"""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text

from auth import decode_auth_token  # Person 1's token check (backend/auth.py; path set in backend/__init__.py)
from backend.database.mysql import get_engine

# auto_error=False: we answer 401 ourselves (FastAPI's own would be 403). Also adds the "Authorize" button to /docs.
bearer = HTTPBearer(auto_error=False, description="The token from POST /api/auth/login")

NOT_LOGGED_IN = {"WWW-Authenticate": "Bearer"}  # standard header on a 401 for Bearer tokens


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    """Who is calling. Not logged in, bad or expired token, deleted account: 401. Inactive account: 403."""
    if credentials is None:
        raise HTTPException(401, "Not logged in.", headers=NOT_LOGGED_IN)
    user_id = decode_auth_token(credentials.credentials)  # None: wrong signature, changed, expired or garbage
    if not user_id:
        raise HTTPException(401, "Session expired or invalid token. Please log in again.", headers=NOT_LOGGED_IN)
    with get_engine().connect() as conn:
        row = conn.execute(
            text("SELECT role, account_status FROM app_users WHERE user_id = :id"), {"id": user_id}
        ).first()
    if row is None:
        raise HTTPException(401, "This account no longer exists.", headers=NOT_LOGGED_IN)
    if row.account_status != "active":
        # Logged in (Person 1's login lets an alumnus who waits for approval in), but not allowed yet: 403, not 401.
        # A 401 would make the website send them back to the login page again and again (decided 2 Dec 2026).
        raise HTTPException(403, "Your account is awaiting admin approval.")
    return {"user_id": int(user_id), "role": row.role}


def require_role(*allowed_roles):
    """Dependency for an endpoint: lets through only the given roles. Use: user = Depends(require_role("admin"))."""

    def dependency(user: dict = Depends(get_current_user)):
        if user["role"] not in allowed_roles:
            raise HTTPException(403, "Your role cannot do this.")
        return user

    return dependency
