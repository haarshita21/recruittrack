import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import ConnectionFailure
from sqlalchemy.exc import OperationalError

from backend.config import CORS_ORIGINS
from backend.database.mongo import ensure_indexes
from backend.services.body_limit import BodyLimitMiddleware
from backend.routes.health import router as health_router
from backend.routes.experiences import router as experiences_router
from backend.routes.sources import router as sources_router
from backend.routes.assessments import router as assessments_router
from backend.routes.transcribe import router as transcribe_router
from backend.routes.structure import router as structure_router
from backend.routes.imports import router as imports_router
from backend.routes.intelligence import router as intelligence_router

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


app.include_router(health_router)
app.include_router(experiences_router)
app.include_router(sources_router)
app.include_router(assessments_router)
app.include_router(transcribe_router)
app.include_router(structure_router)
app.include_router(imports_router)
app.include_router(intelligence_router)
