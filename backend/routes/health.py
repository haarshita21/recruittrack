from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.config import DEMO
from backend.database.mysql import get_engine
from backend.database.mongo import get_mongo_client

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health():
    status = {}

    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        status["mysql"] = "ok"
    except Exception as exc:
        status["mysql"] = f"down: {type(exc).__name__}"

    try:
        get_mongo_client().admin.command("ping")
        status["mongodb"] = "ok"
    except Exception as exc:
        status["mongodb"] = f"down: {type(exc).__name__}"

    healthy = all(value == "ok" for value in status.values())

    # 503 = "service unavailable", so a host like Render can see the app is unhealthy
    return JSONResponse(
        content={"status": status, "healthy": healthy, "demo": DEMO},  # demo: the website shows a banner
        status_code=200 if healthy else 503,
    )
