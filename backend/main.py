"""The one FastAPI app of the merged project. Start from the project root:

    uvicorn backend.main:app --port 8000

Person 2's routers use the `backend.` prefix (project root on the path). Person 1's routers import with the
backend folder on the path (`from routers.x`, `from auth import`, `from database.connection import`), as her
Flask app did. Both styles work because of the sys.path line below.
"""
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Backend folder at the END of the path: Person 1's imports work, and generic names in backend/
# (config, database, tests, ...) can't shadow installed packages.
BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    sys.path.append(BACKEND_DIR)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import ConnectionFailure
from sqlalchemy.exc import OperationalError

from backend.config import CORS_ORIGINS
from backend.database.mongo import ensure_indexes
from backend.services.body_limit import BodyLimitMiddleware

# Person 2
from backend.routes.health import router as health_router
from backend.routes.experiences import router as experiences_router
from backend.routes.sources import router as sources_router
from backend.routes.assessments import router as assessments_router
from backend.routes.transcribe import router as transcribe_router
from backend.routes.structure import router as structure_router
from backend.routes.imports import router as imports_router
from backend.routes.intelligence import router as intelligence_router

# Person 1. Not included on purpose (INTEGRATION_PLAN.md, section 1): routers/assessments.py and
# routers/imports.py (Person 2's versions are used), and her "/" and "/api/health" (Person 2's health checks both DBs).
from routers.auth import router as p1_auth_router
from routers.admin import router as p1_admin_router
from routers.companies import router as p1_companies_router
from routers.dashboard import router as p1_dashboard_router
from routers.placements import router as p1_placements_router
from routers.analytics import router as p1_analytics_router
from routers.company_intel import router as p1_company_intel_router

log = logging.getLogger("recruittrack")


@asynccontextmanager
async def lifespan(app):
    # Runs once when the server starts. If MongoDB is down we still start,
    # so /api/health can report the problem instead of the whole app crashing.
    try:
        ensure_indexes()
    except Exception as exc:
        log.warning("Could not create MongoDB indexes: %s", type(exc).__name__)
    yield


app = FastAPI(title="RecruitTrack API", lifespan=lifespan)

# The middleware added LAST is the outermost: CORS must wrap the size limit, so its 413 has CORS headers.
# No allow_credentials: the login is a Bearer token in a header, not a cookie.
app.add_middleware(BodyLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MySQL error numbers that mean "can't reach or log in to the server", e.g. Azure MySQL is stopped
MYSQL_DOWN = {1040, 1045, 2002, 2003, 2006, 2013}


@app.exception_handler(OperationalError)
def mysql_error(request, exc):
    if exc.orig.args and exc.orig.args[0] in MYSQL_DOWN:
        return database_down(request, exc)
    raise exc  # anything else is a bug: stays a 500


@app.exception_handler(ConnectionFailure)
def database_down(request, exc):
    log.warning("Database not available: %s", type(exc).__name__)
    return JSONResponse({"detail": "The database is not available right now. Try again later."}, 503)


# Person 2
app.include_router(health_router)
app.include_router(experiences_router)
app.include_router(sources_router)
app.include_router(assessments_router)
app.include_router(transcribe_router)
app.include_router(structure_router)
app.include_router(imports_router)
app.include_router(intelligence_router)

# Person 1
app.include_router(p1_auth_router)
app.include_router(p1_admin_router)
app.include_router(p1_companies_router)
app.include_router(p1_dashboard_router)
app.include_router(p1_placements_router)
app.include_router(p1_analytics_router)
app.include_router(p1_company_intel_router)
