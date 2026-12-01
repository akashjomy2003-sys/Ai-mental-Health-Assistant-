"""
Standardized Emotion Schemas — Shared across all modalities

Every emotion module outputs a ModalityResult.
The fusion engine combines them into a FusionResult.
The orchestrator wraps everything into a TurnResult.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


# ═══════════════════════════════════════════════════════════════════════════════
# EMOTION CONSTANTS
# ═══════════════════════════════════════════════════════════════════════════════

# Canonical 7 Ekman emotion labels — all modalities normalize to these
EKMAN_EMOTIONS = ["anger", "disgust", "fear", "happiness", "sadness", "surprise", "neutral"]

# Valence/Arousal mapping for each Ekman emotion
EMOTION_VA_MAP: dict[str, tuple[float, float]] = {
    "happiness": (+0.8, 0.6),
    "neutral":   ( 0.0, 0.3),
    "surprise":  (+0.2, 0.8),
    "sadness":   (-0.7, 0.3),
    "fear":      (-0.6, 0.8),
    "anger":     (-0.7, 0.9),
    "disgust":   (-0.8, 0.5),
}


def emotion_to_valence_arousal(emotion: str) -> tuple[float, float]:
    """Convert emotion label to (valence, arousal). Defaults to neutral."""
    return EMOTION_VA_MAP.get(emotion.lower(), (0.0, 0.3))


# ═══════════════════════════════════════════════════════════════════════════════
# MODALITY RESULT (output from each emotion module)
# ═══════════════════════════════════════════════════════════════════════════════

class ModalityResult(BaseModel):
    """Standardized output from a single emotion modality."""
    source: Literal["face", "voice", "text"]
    dominant_emotion: str = "neutral"
    emotion_probabilities: dict[str, float] = Field(default_factory=dict)
    valence: float = Field(ge=-1.0, le=1.0, default=0.0)
    arousal: float = Field(ge=0.0, le=1.0, default=0.3)
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    error: str | None = None  # Set if this modality failed
    metadata: dict[str, Any] | None = None  # Explainability hooks (bbox, raw scores, etc.)


# ═══════════════════════════════════════════════════════════════════════════════
# FUSION RESULT (output from fusion engine)
# ═══════════════════════════════════════════════════════════════════════════════

class FusionResult(BaseModel):
    """Combined emotion output from all modalities."""
    valence: float = Field(ge=-1.0, le=1.0)
    arousal: float = Field(ge=0.0, le=1.0)
    dominant_emotion: str
    confidence: float = Field(ge=0.0, le=1.0)
    source_used: str  # Which modality was selected
    safety_override_triggered: bool = False
    disagreement_score: float = 0.0  # Std dev of valence across modalities
    all_modalities: list[ModalityResult]
    metadata: dict[str, Any] | None = None


# ═══════════════════════════════════════════════════════════════════════════════
# TURN RESULT (full orchestrator output)
# ═══════════════════════════════════════════════════════════════════════════════

class TurnResult(BaseModel):
    """Complete output for one conversational turn."""
    turn_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    transcript: str = ""
    fusion: FusionResult
    severity: Literal["MILD", "MODERATE", "SEVERE"] = "MILD"
    latency_ms: float = 0.0
