from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Interaction, HCP
from app.models.schemas import LogInteractionRequest, InteractionOut

router = APIRouter(prefix="/api/interactions", tags=["interactions"])


@router.post("", response_model=InteractionOut)
def log_interaction_final(req: LogInteractionRequest, db: Session = Depends(get_db)):
    """
    Called when the rep hits the 'Log' button - persists whatever is
    currently in the (AI- and/or manually-) filled form as a final record.
    """
    fs = req.form_state

    hcp = db.query(HCP).filter(HCP.name == fs.hcp_name).first()
    if fs.hcp_name and not hcp:
        hcp = HCP(name=fs.hcp_name)
        db.add(hcp)
        db.flush()

    interaction = Interaction(
        hcp_id=hcp.id if hcp else None,
        hcp_name=fs.hcp_name,
        interaction_type=fs.interaction_type,
        interaction_date=fs.interaction_date,
        interaction_time=fs.interaction_time,
        attendees=fs.attendees,
        topics_discussed=fs.topics_discussed,
        materials_shared=fs.materials_shared,
        samples_distributed=[s.model_dump() for s in fs.samples_distributed],
        sentiment=fs.sentiment,
        outcomes=fs.outcomes,
        follow_up_actions=fs.follow_up_actions,
        ai_suggested_followups=fs.ai_suggested_followups,
        status="logged",
    )
    db.add(interaction)
    db.commit()
    db.refresh(interaction)
    return interaction


@router.get("", response_model=List[InteractionOut])
def list_interactions(db: Session = Depends(get_db)):
    return db.query(Interaction).order_by(Interaction.created_at.desc()).limit(100).all()


@router.get("/{interaction_id}", response_model=InteractionOut)
def get_interaction(interaction_id: str, db: Session = Depends(get_db)):
    obj = db.query(Interaction).filter(Interaction.id == interaction_id).first()
    if not obj:
        raise HTTPException(404, "Interaction not found")
    return obj
