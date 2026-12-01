
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers.companies import router as companies_router
from routers.dashboard import router as dashboard_router
from routers.placements import router as placements_router
from routers.analytics import router as analytics_router
from routers.imports import router as imports_router
from routers.auth import router as auth_router
from routers.admin import router as admin_router
from routers.assessments import router as assessments_router
from routers.company_intel import router as company_intel_router

app = FastAPI(
    title="RecruitTrack API",
    version="3.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(companies_router)
app.include_router(dashboard_router)
app.include_router(placements_router)
app.include_router(analytics_router)
app.include_router(imports_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(assessments_router)
app.include_router(company_intel_router)
@app.get("/")
def home():
    return {
        "status": "online",
        "service": "RecruitTrack API"
    }


@app.get("/api/health")
def health():
    return {"status": "ok"}
