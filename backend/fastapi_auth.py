
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# Merged app: one .env in the project root (one folder up from this file).
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Reuse existing token verification and MySQL user lookup.
from auth import decode_auth_token, fetch_user_by_id

bearer_scheme = HTTPBearer(auto_error=False)


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Please log in."
        )

    user_id = decode_auth_token(credentials.credentials)

    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Session expired or invalid token."
        )

    user = fetch_user_by_id(user_id)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User account no longer exists."
        )

    if user["role"] != "ADMIN" or user["account_status"] != "ACTIVE":
        raise HTTPException(
            status_code=403,
            detail="Administrator privileges required."
        )

    return user
