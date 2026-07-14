from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import ChatMessage
from app.models.schemas import ChatRequest, ChatResponse
from app.agent.graph import run_agent_turn

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat_turn(req: ChatRequest, db: Session = Depends(get_db)):
    """
    Single turn of the AI Assistant conversation.

    Sends the rep's message + the CURRENT left-panel form state into the
    LangGraph agent. The agent decides which tool(s) to call and returns a
    minimal form_patch which the frontend merges into Redux - untouched
    fields are never overwritten.
    """
    # persist the rep's message
    db.add(ChatMessage(session_id=req.session_id, role="user", content=req.message))
    db.commit()

    result = run_agent_turn(
        db=db,
        message=req.message,
        form_state=req.current_form_state.model_dump(),
    )

    db.add(ChatMessage(session_id=req.session_id, role="assistant", content=result["reply"]))
    db.commit()

    return ChatResponse(reply=result["reply"], form_patch=result["form_patch"], tool_trace=[])
