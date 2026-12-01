"""
Database — SQLite with SQLAlchemy ORM

Tables:
  - users: Authentication + role (patient/clinician)
  - sessions: One per "Finish & Get Assessment" click
  - session_analyses: One per video analysis within a session
"""

import os
import logging
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, Text, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

logger = logging.getLogger(__name__)

# ═══ Database Setup ══════════════════════════════════════════════════════

DB_PATH = os.path.join(os.path.dirname(__file__), "miro.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, echo=False, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ═══ Models ══════════════════════════════════════════════════════════════

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(120), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(20), nullable=False, default="patient")  # "patient" or "clinician"
    full_name = Column(String(100), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    start_time = Column(DateTime, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    final_severity = Column(String(20), nullable=True)  # MILD / MODERATE / SEVERE
    dominant_emotion = Column(String(30), nullable=True)
    avg_valence = Column(Float, nullable=True)
    avg_confidence = Column(Float, nullable=True)
    turn_count = Column(Integer, default=0)
    routing_reason = Column(Text, nullable=True)
    chat_transcript = Column(Text, nullable=True)

    # Relationships
    user = relationship("User", back_populates="sessions")
    analyses = relationship("SessionAnalysis", back_populates="session", cascade="all, delete-orphan")


class SessionAnalysis(Base):
    __tablename__ = "session_analyses"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id"), nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)

    # Per-modality results
    face_emotion = Column(String(30), nullable=True)
    face_confidence = Column(Float, nullable=True)
    voice_emotion = Column(String(30), nullable=True)
    voice_confidence = Column(Float, nullable=True)
    text_emotion = Column(String(30), nullable=True)
    text_confidence = Column(Float, nullable=True)

    # Fused result
    fused_emotion = Column(String(30), nullable=True)
    fused_confidence = Column(Float, nullable=True)
    valence = Column(Float, nullable=True)
    arousal = Column(Float, nullable=True)
    severity = Column(String(20), nullable=True)

    # Transcript
    transcript = Column(Text, nullable=True)

    # Relationship
    session = relationship("Session", back_populates="analyses")


# ═══ Init ════════════════════════════════════════════════════════════════

def init_db():
    """Create all tables if they don't exist."""
    Base.metadata.create_all(bind=engine)
    logger.info(f"Database initialized at {DB_PATH}")


def get_db():
    """Get a database session (for FastAPI dependency injection)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
