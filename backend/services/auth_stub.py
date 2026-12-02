"""
TEMPORARY login stand-in until Person 1's real auth exists.

The caller says who they are with two headers:
    X-Debug-Role: admin | student | alumni
    X-Debug-User: <app_users.user_id>
It only works when the environment variable DEBUG_AUTH=1. Otherwise every protected
endpoint returns 401, so a deployed server can never be fooled by these headers.

When real auth lands, routes change only their import line; require_role keeps the
same name and returns the same {"user_id", "role"} dict.
"""
import os

from fastapi import Header, HTTPException

VALID_ROLES = {"admin", "student", "alumni"}


def require_role(*allowed_roles):
    """Build a FastAPI dependency that lets through only the given roles."""

    def dependency(
        x_debug_role: str | None = Header(default=None),
        x_debug_user: int | None = Header(default=None),
    ):
        # read at request time (not import time) so tests can switch it on and off
        # Render sets RENDER itself: there the debug login is refused even if DEBUG_AUTH was set by mistake
        if os.getenv("DEBUG_AUTH") != "1" or os.getenv("RENDER"):
            raise HTTPException(status_code=401, detail="Login is not available yet.")
        if x_debug_role not in VALID_ROLES or x_debug_user is None:
            raise HTTPException(status_code=401, detail="Not logged in.")
        if x_debug_role not in allowed_roles:
            raise HTTPException(status_code=403, detail="Your role cannot do this.")
        return {"user_id": x_debug_user, "role": x_debug_role}

    return dependency
