"""
The 5 tools available to the LangGraph HCP agent.

Every tool receives (and returns) a *form_patch* - a dict containing ONLY the
fields it changed. The graph node merges patches into the shared FormState,
so tools never need to know about fields they don't touch. This is what lets
`edit_interaction` correct just `hcp_name` + `sentiment` while everything
else on the left-hand panel stays exactly as it was.

Tool set:
  1. log_interaction                (required) - create a new log from free text
  2. edit_interaction               (required) - surgically patch specific fields
  3. get_hcp_interaction_history    - pull prior visits for context/personalization
  4. generate_followup_suggestions  - propose concrete next-step tasks
  5. recommend_materials_samples    - suggest approved materials/samples to attach

(An earlier draft had `detect_adverse_event_mention` as #4: an LLM classifying
free-form sales notes as "adverse event or not" is exactly the kind of task
that produces noisy false positives, and getting it wrong in either direction
is genuinely consequential in a pharma context - not something to paper over
with prompt tuning. Real AE detection belongs in a dedicated, validated
pharmacovigilance pipeline, not a best-effort LLM classifier bolted onto a
CRM demo. Removed in favor of a tool that fixes an actual gap: nothing was
populating the "AI Suggested Follow-ups" list shown in the mock.)
"""
import json
import re
from typing import List, Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.llm import get_reasoning_llm
from app.db.models import Interaction

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
def _strip_code_fence(content: str) -> str:
    return re.sub(r"^```(json)?|```$", "", content.strip(), flags=re.MULTILINE).strip()


def _safe_json_loads(content: str, default):
    try:
        return json.loads(_strip_code_fence(content))
    except (json.JSONDecodeError, TypeError):
        return default


EXTRACTION_SYSTEM_PROMPT = """You are a clinical field-rep note parser for a
pharma CRM. Extract structured fields from a free-text description of an HCP
(healthcare professional) interaction.

Return STRICT JSON only, matching this schema (omit keys you cannot infer,
never invent data that is not implied by the text):

{
  "hcp_name": "string",
  "interaction_type": "Meeting|Call|Email|Event",
  "attendees": ["string"],
  "topics_discussed": "string, 1-3 sentences",
  "materials_shared": ["string"],
  "samples_distributed": ["string"],
  "sentiment": "Positive|Neutral|Negative",
  "outcomes": "string",
  "follow_up_actions": "string"
}

Sentiment guidance: infer from tone/wording (e.g. "excited", "impressed" ->
Positive; "declined", "not interested", "pushback" -> Negative; otherwise
Neutral). Only output the JSON object, nothing else."""


def _llm_extract_fields(text: str) -> dict:
    """Call the reasoning LLM to turn free text into structured fields."""
    llm = get_reasoning_llm(temperature=0.0)
    resp = llm.invoke([("system", EXTRACTION_SYSTEM_PROMPT), ("human", text)])
    return _safe_json_loads(resp.content, {})


# ---------------------------------------------------------------------------
# TOOL 1 (required): log_interaction
# ---------------------------------------------------------------------------
class LogInteractionInput(BaseModel):
    free_text: str = Field(..., description=(
        "The rep's free-text / voice-transcribed description of the "
        "interaction, e.g. 'Met Dr. Smith, discussed Product X efficacy, "
        "positive sentiment, shared brochure'."
    ))


@tool("log_interaction", args_schema=LogInteractionInput)
def log_interaction(free_text: str) -> str:
    """Create/populate a NEW interaction log from a free-text description.

    Uses the LLM to perform entity extraction (HCP name, attendees,
    materials, samples) and summarization (topics discussed, outcomes) and
    sentiment classification, then returns a form_patch with every field it
    was able to infer. Use this when the rep is describing an interaction
    from scratch (the form is empty or they're starting a new log).
    """
    fields = _llm_extract_fields(free_text)
    return json.dumps({
        "form_patch": fields,
        "note": "Extracted from free text via LLM entity extraction.",
    })


# ---------------------------------------------------------------------------
# TOOL 2 (required): edit_interaction
# ---------------------------------------------------------------------------
class EditInteractionInput(BaseModel):
    correction_text: str = Field(..., description=(
        "The rep's correction/instruction, e.g. 'Actually the doctor's name "
        "is Jane, not Sam, and the sentiment was negative.'"
    ))
    current_form_state: str = Field(..., description="JSON string of the current form state, for context.")


@tool("edit_interaction", args_schema=EditInteractionInput)
def edit_interaction(correction_text: str, current_form_state: str) -> str:
    """Modify SPECIFIC fields of an already-logged/drafted interaction.

    Given a correction in natural language and the current form state (for
    context, e.g. to know the previous HCP name being corrected), asks the
    LLM to return ONLY the fields that should change - never a full rewrite.
    This guarantees fields the rep did not mention (materials, outcomes,
    follow-ups, etc.) are left untouched.
    """
    llm = get_reasoning_llm(temperature=0.0)
    system = (
        "You are correcting specific fields of an existing CRM interaction "
        "record. You will be given the CURRENT form state as JSON and a "
        "correction instruction in natural language. Return STRICT JSON "
        "containing ONLY the fields that must change as a result of the "
        "instruction - do NOT include unchanged fields, do NOT invent new "
        "information. Valid keys: hcp_name, interaction_type, attendees, "
        "topics_discussed, materials_shared, samples_distributed, "
        "sentiment (Positive|Neutral|Negative), outcomes, follow_up_actions."
    )
    human = f"CURRENT_FORM_STATE:\n{current_form_state}\n\nCORRECTION:\n{correction_text}"
    resp = llm.invoke([("system", system), ("human", human)])
    patch = _safe_json_loads(resp.content, {})
    return json.dumps({
        "form_patch": patch,
        "note": "Targeted correction - only changed fields returned.",
    })


# ---------------------------------------------------------------------------
# TOOL 3: get_hcp_interaction_history
# ---------------------------------------------------------------------------
class GetHistoryInput(BaseModel):
    hcp_name: str = Field(..., description="Full or partial HCP name to fetch prior logged interactions for.")
    limit: int = Field(5, description="Max number of past interactions to return, most recent first.")


def make_get_hcp_interaction_history(db: Session):
    """Factory so the tool can be bound to a request-scoped DB session."""

    @tool("get_hcp_interaction_history", args_schema=GetHistoryInput)
    def get_hcp_interaction_history(hcp_name: str, limit: int = 5) -> str:
        """Fetch this HCP's prior logged interactions for context.

        Returns past topics discussed, sentiment trend, and materials/samples
        already shared, so the agent can personalize the current log instead
        of treating every visit as a blank slate - e.g. avoid re-suggesting a
        brochure already shared last visit, or flag a declining sentiment
        trend. This tool only returns context; it does NOT write a form_patch
        itself (the agent decides what, if anything, to do with the history).
        """
        rows = (
            db.query(Interaction)
            .filter(Interaction.hcp_name.ilike(f"%{hcp_name}%"))
            .order_by(Interaction.created_at.desc())
            .limit(limit)
            .all()
        )
        history = [
            {
                "date": r.interaction_date,
                "interaction_type": r.interaction_type,
                "topics_discussed": r.topics_discussed,
                "materials_shared": r.materials_shared,
                "samples_distributed": r.samples_distributed,
                "sentiment": r.sentiment,
                "outcomes": r.outcomes,
            }
            for r in rows
        ]
        sentiments = [h["sentiment"] for h in history if h["sentiment"]]
        return json.dumps({
            "history": history,
            "visit_count": len(history),
            "sentiment_trend": sentiments,  # most-recent-first; agent can eyeball trend direction
        })

    return get_hcp_interaction_history


# ---------------------------------------------------------------------------
# TOOL 4: generate_followup_suggestions
# ---------------------------------------------------------------------------
class GenerateFollowupsInput(BaseModel):
    interaction_summary: str = Field(..., description=(
        "JSON or free text summary of the interaction so far - topics "
        "discussed, outcomes, sentiment, materials/samples given."
    ))


@tool("generate_followup_suggestions", args_schema=GenerateFollowupsInput)
def generate_followup_suggestions(interaction_summary: str) -> str:
    """Propose 2-4 concrete next-step follow-up actions for the rep.

    Reads the interaction context (topics, outcomes, sentiment) and drafts
    short, actionable follow-up tasks for the rep's list, e.g. 'Schedule
    follow-up meeting in 2 weeks', 'Send OncoBoost Phase III PDF', 'Add Dr.
    Sharma to advisory board invite list'. Returned as
    `ai_suggested_followups` - an ADDITIVE list the rep reviews on the form,
    never as `follow_up_actions` (which is the rep's own free-text field).
    """
    llm = get_reasoning_llm(temperature=0.4)
    system = (
        "You are a pharma sales-ops assistant. Given a summary of an HCP "
        "interaction, propose 2-4 short, concrete follow-up action items "
        "for the rep's CRM task list. Return STRICT JSON only: "
        '{"ai_suggested_followups": ["...", "..."]}. Keep each item under '
        "12 words, imperative mood, no numbering, and grounded only in what "
        "the summary actually says - never invent commitments the rep "
        "didn't make."
    )
    resp = llm.invoke([("system", system), ("human", interaction_summary)])
    result = _safe_json_loads(resp.content, {"ai_suggested_followups": []})
    followups = result.get("ai_suggested_followups", []) or []

    return json.dumps({
        "form_patch": {"ai_suggested_followups": followups},
        "note": "Suggestions only - the rep decides which, if any, to act on.",
    })


# ---------------------------------------------------------------------------
# TOOL 5: recommend_materials_samples
# ---------------------------------------------------------------------------
# Illustrative catalog. In production this would be a DB table / DAM
# (digital asset management) integration keyed by product + specialty.
MATERIAL_CATALOG = {
    "oncology": ["OncoBoost Phase III Efficacy Brochure", "OncoBoost Dosing Card"],
    "cardiology": ["CardioPrime Clinical Summary", "CardioPrime Patient Leaflet"],
    "default": ["Product Overview Brochure"],
}
SAMPLE_CATALOG = {
    "oncology": ["OncoBoost 50mg Sample Pack"],
    "cardiology": ["CardioPrime 10mg Sample Pack"],
    "default": ["Standard Sample Pack"],
}


class RecommendMaterialsInput(BaseModel):
    topics_discussed: str = Field(..., description="Summary of what was discussed in the interaction.")
    hcp_specialty: str = Field("", description="The HCP's specialty/therapeutic area, if known. Empty string if unknown.")
    already_shared: List[str] = Field(default_factory=list, description="Materials/samples already recorded on the form, so suggestions don't repeat them.")


@tool("recommend_materials_samples", args_schema=RecommendMaterialsInput)
def recommend_materials_samples(topics_discussed: str, hcp_specialty: str = "", already_shared: Optional[List[str]] = None) -> str:
    """Suggest relevant marketing materials and samples to attach to the log.

    Matches the topics discussed (and the HCP's specialty, if known) against
    the approved materials/samples catalog. Returns suggestions as
    `materials_shared_suggestions` / `samples_distributed_suggestions` -
    NOT as `materials_shared` / `samples_distributed` directly - because the
    rep reviews and adds each suggestion from the (now editable) form panel
    rather than having items silently appended for them.
    """
    already_shared = already_shared or []
    key = (hcp_specialty or "").lower()
    key = key if key in MATERIAL_CATALOG else "default"
    if key == "default":
        text = topics_discussed.lower()
        for cat_key in MATERIAL_CATALOG:
            if cat_key != "default" and cat_key in text:
                key = cat_key
                break

    material_suggestions = [m for m in MATERIAL_CATALOG[key] if m not in already_shared]
    sample_suggestions = [s for s in SAMPLE_CATALOG[key] if s not in already_shared]

    return json.dumps({
        "form_patch": {
            "materials_shared_suggestions": material_suggestions,
            "samples_distributed_suggestions": sample_suggestions,
        }
    })
