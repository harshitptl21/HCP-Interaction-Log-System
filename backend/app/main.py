from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.database import Base, engine
from app.db import models  # noqa: F401  (ensures models are registered on Base)
from app.routers import chat, interactions

settings = get_settings()

app = FastAPI(
    title="AI-First HCP CRM API",
    description="LangGraph + Groq powered backend for the Log HCP Interaction screen.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    # Dev convenience. In production, use Alembic migrations instead.
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok"}


app.include_router(chat.router)
app.include_router(interactions.router)
