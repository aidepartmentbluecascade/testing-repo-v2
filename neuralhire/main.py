import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .database import connect_db, close_db
from .routers import auth, company, ingest, dashboard, interview, forms, admin, billing


# ── Lifespan (startup / shutdown) ─────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_db()
    # Ensure CV upload directory exists
    from .config import settings
    from .utils.rate_limit import limiter
    os.makedirs(settings.cv_upload_dir, exist_ok=True)
    # Clear stale auth blocks from previous failed attempts (e.g. Mongo was down)
    limiter.clear("auth:")
    yield
    await close_db()


# ── Application ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="NeuralHire API",
    description=(
        "AI-powered emotion-aware automated interview platform for companies.\n\n"
        "**Authentication:** Most endpoints require a JWT Bearer token.\n"
        "The `/api/v1/ingest` endpoint uses an **API key** instead.\n\n"
        "**Getting started:**\n"
        "1. `POST /api/v1/auth/signup` → receive API key via email\n"
        "2. `POST /api/v1/auth/login` → receive JWT\n"
        "3. `POST /api/v1/ingest` → submit a candidate CV"
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # tighten to specific domains in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Static files ──────────────────────────────────────────────────────────────
_STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(_STATIC_DIR):
    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(company.router)
app.include_router(auth.router)
app.include_router(ingest.router)
app.include_router(dashboard.router)
app.include_router(interview.router)
app.include_router(forms.router)
app.include_router(admin.router)
app.include_router(billing.router)


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health", tags=["System"])
async def health():
    """Quick liveness probe."""
    return {"status": "ok", "service": "NeuralHire API", "version": "1.0.0"}
