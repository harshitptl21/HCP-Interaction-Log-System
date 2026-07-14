from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class Sample(BaseModel):
    name: str
    qty: Optional[int] = 1
    lot_number: Optional[str] = None


class FormState(BaseModel):
    """
    Mirrors exactly the fields shown in the left 'Interaction Details' panel.
    This is the single source of truth that both the React form and the
    AI assistant read/write.
    """
    hcp_name: Optional[str] = ""
    interaction_type: Optional[str] = "Meeting"
    interaction_date: Optional[str] = ""     # YYYY-MM-DD
    interaction_time: Optional[str] = ""     # HH:MM
    attendees: List[str] = Field(default_factory=list)
    topics_discussed: Optional[str] = ""
    materials_shared: List[str] = Field(default_factory=list)
    samples_distributed: List[Sample] = Field(default_factory=list)
    sentiment: Optional[str] = "Neutral"     # Positive | Neutral | Negative
    outcomes: Optional[str] = ""
    follow_up_actions: Optional[str] = ""
    ai_suggested_followups: List[str] = Field(default_factory=list)

    # AI-proposed additions to Materials Shared / Samples Distributed.
    # Kept separate from materials_shared/samples_distributed so a
    # suggestion is never silently treated as something the rep already
    # gave out - the rep clicks "Add" on the (editable) form to accept one.
    materials_shared_suggestions: List[str] = Field(default_factory=list)
    samples_distributed_suggestions: List[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    session_id: str
    message: str
    # The current state of the left-hand form, sent up so the agent can
    # apply a MINIMAL, targeted patch (e.g. correcting only hcp_name +
    # sentiment) instead of overwriting the whole form.
    current_form_state: FormState


class ToolTrace(BaseModel):
    tool: str
    input: Dict[str, Any]
    output: Dict[str, Any]


class ChatResponse(BaseModel):
    reply: str
    # Partial patch: only the keys the agent actually changed.
    # Frontend merges this into Redux state instead of replacing it.
    form_patch: Dict[str, Any] = Field(default_factory=dict)
    tool_trace: List[ToolTrace] = Field(default_factory=list)


class LogInteractionRequest(BaseModel):
    session_id: str
    form_state: FormState


class InteractionOut(BaseModel):
    id: str
    hcp_name: Optional[str]
    interaction_type: Optional[str]
    interaction_date: Optional[str]
    interaction_time: Optional[str]
    sentiment: Optional[str]
    status: str

    class Config:
        from_attributes = True
