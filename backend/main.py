
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers.companies import router as companies_router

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


@app.get("/")
def home():
    return {
        "status": "online",
        "service": "RecruitTrack API"
    }


@app.get("/api/health")
def health():
    return {"status": "ok"}
