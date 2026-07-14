import uuid
from datetime import datetime

from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, JSON, Enum as SAEnum
)
from sqlalchemy.orm import relationship

from app.db.database import Base


def gen_uuid() -> str:
    return str(uuid.uuid4())


class HCP(Base):
    """A Healthcare Professional (doctor) the field rep interacts with."""
    __tablename__ = "hcps"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    name = Column(String(255), nullable=False, index=True)
    specialty = Column(String(255), nullable=True)
    institution = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    interactions = relationship("Interaction", back_populates="hcp")


class Interaction(Base):
    """A single logged HCP interaction (meeting, call, email, event...)."""
    __tablename__ = "interactions"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    hcp_id = Column(String(36), ForeignKey("hcps.id"), nullable=True)
    hcp_name = Column(String(255), nullable=True)  # denormalized for quick display/free text

    interaction_type = Column(String(50), default="Meeting")  # Meeting, Call, Email, Event
    interaction_date = Column(String(20), nullable=True)   # YYYY-MM-DD
    interaction_time = Column(String(10), nullable=True)   # HH:MM

    attendees = Column(JSON, default=list)          # list[str]
    topics_discussed = Column(Text, nullable=True)
    materials_shared = Column(JSON, default=list)    # list[str] - rep-editable on the form
    samples_distributed = Column(JSON, default=list)  # list[{name, qty, lot}] - rep-editable on the form

    sentiment = Column(SAEnum("Positive", "Neutral", "Negative", name="sentiment_enum"),
                        default="Neutral")

    outcomes = Column(Text, nullable=True)
    follow_up_actions = Column(Text, nullable=True)
    ai_suggested_followups = Column(JSON, default=list)  # list[str]

    status = Column(String(20), default="draft")  # draft | logged
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    hcp = relationship("HCP", back_populates="interactions")


class ChatMessage(Base):
    """Persisted chat turn between rep and the AI assistant, per session."""
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=gen_uuid)
    session_id = Column(String(64), index=True, nullable=False)
    role = Column(String(20), nullable=False)  # user | assistant | tool
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
