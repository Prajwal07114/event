"""
Event Authenticity & Post-Payment Trust System
Entry point for the FastAPI application.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from database import connect_db, close_db
from routes import auth, events, bookings, organizer, admin, reports


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage startup and shutdown events."""
    await connect_db()
    yield
    await close_db()


app = FastAPI(
    title="Event Authenticity & Post-Payment Trust System",
    description="A production-ready backend for managing event authenticity, trust scoring, and post-payment logic.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware - allow all origins for hackathon; restrict in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Register Routers ─────────────────────────────────────────────────────────
app.include_router(auth.router,      prefix="/auth",   tags=["Authentication"])
app.include_router(organizer.router, prefix="",        tags=["Organizer KYC"])
app.include_router(events.router,    prefix="",        tags=["Events"])
app.include_router(bookings.router,  prefix="",        tags=["Bookings"])
app.include_router(reports.router,   prefix="",        tags=["Fraud Reporting"])
app.include_router(admin.router,     prefix="/admin",  tags=["Admin"])


@app.get("/", tags=["Health"])
async def root():
    return {"status": "online", "service": "Event Trust System v1.0"}


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy"}
