"""
Thin wrapper around Groq's OpenAI-compatible chat completion API via
LangChain's ChatGroq integration. Two models are configured:

  - PRIMARY (llama-3.1-8b-instant): fast/cheap, used for the main agent loop
    - intent routing, tool-calling, field extraction on every turn.
    (Originally gemma2-9b-it, per the brief; Groq decommissioned that model
    in Aug 2025 and recommends llama-3.1-8b-instant as the direct, same
    speed/price-tier replacement - see console.groq.com/docs/deprecations.
    Swap GROQ_MODEL_PRIMARY back if/when gemma2-9b-it (or a Gemma 3
    equivalent) becomes available again.)
  - FALLBACK (llama-3.3-70b-versatile): used when a task benefits from
    deeper reasoning (e.g. summarizing a long voice-note transcript, or
    writing richer AI-suggested follow-ups from full interaction context).

Docs: https://console.groq.com/docs/models
"""
from langchain_groq import ChatGroq

from app.config import get_settings

settings = get_settings()


def get_primary_llm(temperature: float = 0.0):
    """llama-3.1-8b-instant - low temperature since this drives structured tool calls."""
    return ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL_PRIMARY,
        temperature=temperature,
    )


def get_reasoning_llm(temperature: float = 0.3):
    """llama-3.3-70b-versatile - used for richer generation tasks."""
    return ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL_FALLBACK,
        temperature=temperature,
    )
