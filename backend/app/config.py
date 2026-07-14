"""
Centralized app configuration.
All secrets/config are read from environment variables so the same code
can run locally, in Docker, or in CI without edits.

Explicitly loads backend/.env (rather than relying on python-dotenv's
default cwd-based discovery, or on the shell already exporting these vars)
so `GROQ_API_KEY` etc. are picked up no matter which directory you launch
uvicorn from.
"""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# backend/.env  (this file lives at backend/app/config.py, so .env is one
# directory up from this file's parent)
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=False)


class Settings:
    # --- Groq / LLM ---
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    # Fast, cheap model used for the interactive agent loop (tool routing,
    # extraction, field-patch generation). Swappable via env var.
    # NOTE: gemma2-9b-it was decommissioned by Groq (Aug 2025); they
    # recommend llama-3.1-8b-instant as the direct replacement (same
    # speed/price tier). See https://console.groq.com/docs/deprecations
    GROQ_MODEL_PRIMARY: str = os.getenv("GROQ_MODEL_PRIMARY", "llama-3.1-8b-instant")
    # Larger model kept available for tasks that need deeper reasoning /
    # longer context (e.g. summarizing a long voice-note transcript, or
    # generating richer follow-up recommendations from HCP history).
    GROQ_MODEL_FALLBACK: str = os.getenv(
        "GROQ_MODEL_FALLBACK", "llama-3.3-70b-versatile"
    )
    GROQ_BASE_URL: str = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")

    # --- Database ---
    # Works with either MySQL or Postgres depending on the URL scheme, e.g.
    #   postgresql+psycopg2://user:pass@localhost:5432/hcp_crm
    #   mysql+pymysql://user:pass@localhost:3306/hcp_crm
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "sqlite:///./hcp_crm_dev.db"  # dev-friendly default
    )

    # --- App ---
    CORS_ORIGINS: list[str] = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
    ENV: str = os.getenv("ENV", "development")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.GROQ_API_KEY:
        raise RuntimeError(
            f"GROQ_API_KEY is not set. Expected it in {_ENV_PATH} "
            "(copy backend/.env.example to backend/.env and fill it in), "
            "or export it as a shell environment variable."
        )
    return settings
