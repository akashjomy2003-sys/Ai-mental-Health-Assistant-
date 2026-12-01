"""
MHSRS Backend - Simplified Single-File FastAPI Application

All routes inline. No unused dependencies.
Endpoints:
  GET  /           - Root info
  GET  /health     - Health check
  POST /api/llm/chat    - LLM psychologist chat
  GET  /api/llm/status  - LLM service status
  POST /api/voice/stt   - Speech-to-text (Whisper)
  POST /api/voice/tts   - Text-to-speech (edge-tts, streaming)
  GET  /api/voice/status - Voice service status
  POST /api/multimodal/turn - Multimodal emotion analysis turn
"""

import re
import sys
import time
import logging
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# Add project root to path for multimodal imports
_project_root = str(Path(__file__).resolve().parent.parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ─── Setup ────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("mhsrs")

app = FastAPI(
    title="MHSRS API",
    description="Mental Health Severity Routing System — Simplified",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Database + Auth ──────────────────────────────────────────────────────
from database import init_db, get_db, User, Session as DBSession, SessionAnalysis
from auth import router as auth_router, get_current_user, require_clinician
from sqlalchemy.orm import Session as SASession

init_db()
app.include_router(auth_router)


# ═══ Session Reset ════════════════════════════════════════════════════════

@app.post("/api/session/reset")
async def reset_session(user_id: str = "default_user"):
    """Reset emotional history and fusion EMA for a new session.
    
    Clears:
      - Fusion engine's EMA temporal smoothing buffer
      - Trend bridge's per-user emotional history
    
    This prevents previous session data from contaminating routing
    decisions in a new session.
    """
    try:
        from multimodal.fusion.fusion_engine import fusion_engine
        from multimodal.integration.trend_bridge import trend_bridge

        fusion_engine.reset()
        trend_bridge._history.clear_user(user_id)

        logger.info(f"Session reset for user={user_id}")
        return {"success": True, "message": f"Session reset for {user_id}"}
    except Exception as e:
        logger.error(f"Session reset error: {e}")
        return {"success": False, "error": str(e)}


# ═══ Session Storage Endpoints ═══════════════════════════════════════════

class AnalysisData(BaseModel):
    face_emotion: Optional[str] = None
    face_confidence: Optional[float] = None
    voice_emotion: Optional[str] = None
    voice_confidence: Optional[float] = None
    text_emotion: Optional[str] = None
    text_confidence: Optional[float] = None
    fused_emotion: Optional[str] = None
    fused_confidence: Optional[float] = None
    valence: Optional[float] = None
    arousal: Optional[float] = None
    severity: Optional[str] = None
    transcript: Optional[str] = None

class SaveSessionRequest(BaseModel):
    final_severity: str
    dominant_emotion: str
    avg_valence: float
    avg_confidence: float
    turn_count: int
    routing_reason: str = ""
    chat_transcript: str = ""
    analyses: List[AnalysisData]


@app.post("/api/sessions")
async def save_session(
    req: SaveSessionRequest,
    user: User = Depends(get_current_user),
    db: SASession = Depends(get_db),
):
    """Save a completed session with all analyses."""
    from datetime import datetime

    session = DBSession(
        user_id=user.id,
        end_time=datetime.utcnow(),
        final_severity=req.final_severity,
        dominant_emotion=req.dominant_emotion,
        avg_valence=req.avg_valence,
        avg_confidence=req.avg_confidence,
        turn_count=req.turn_count,
        routing_reason=req.routing_reason,
        chat_transcript=req.chat_transcript,
    )
    db.add(session)
    db.flush()  # Get session.id

    for a in req.analyses:
        analysis = SessionAnalysis(
            session_id=session.id,
            face_emotion=a.face_emotion,
            face_confidence=a.face_confidence,
            voice_emotion=a.voice_emotion,
            voice_confidence=a.voice_confidence,
            text_emotion=a.text_emotion,
            text_confidence=a.text_confidence,
            fused_emotion=a.fused_emotion,
            fused_confidence=a.fused_confidence,
            valence=a.valence,
            arousal=a.arousal,
            severity=a.severity,
            transcript=a.transcript,
        )
        db.add(analysis)

    db.commit()
    logger.info(f"Session saved: user={user.username} severity={req.final_severity} analyses={len(req.analyses)}")

    return {"success": True, "session_id": session.id}


@app.get("/api/sessions")
async def list_sessions(
    user: User = Depends(get_current_user),
    db: SASession = Depends(get_db),
):
    """List current user's sessions."""
    sessions = db.query(DBSession).filter(DBSession.user_id == user.id).order_by(DBSession.end_time.desc()).all()
    return [
        {
            "id": s.id,
            "end_time": s.end_time.isoformat() if s.end_time else None,
            "final_severity": s.final_severity,
            "dominant_emotion": s.dominant_emotion,
            "avg_valence": s.avg_valence,
            "avg_confidence": s.avg_confidence,
            "turn_count": s.turn_count,
            "routing_reason": s.routing_reason,
            "analysis_count": len(s.analyses),
        }
        for s in sessions
    ]


@app.get("/api/sessions/{session_id}")
async def get_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: SASession = Depends(get_db),
):
    """Get session detail with all analyses."""
    session = db.query(DBSession).filter(DBSession.id == session_id).first()
    if not session:
        raise HTTPException(404, "Session not found")

    # Patients can only see their own; clinicians can see any
    if user.role == "patient" and session.user_id != user.id:
        raise HTTPException(403, "Access denied")

    return {
        "id": session.id,
        "user_id": session.user_id,
        "end_time": session.end_time.isoformat() if session.end_time else None,
        "final_severity": session.final_severity,
        "dominant_emotion": session.dominant_emotion,
        "avg_valence": session.avg_valence,
        "avg_confidence": session.avg_confidence,
        "turn_count": session.turn_count,
        "routing_reason": session.routing_reason,
        "analyses": [
            {
                "id": a.id,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None,
                "face_emotion": a.face_emotion,
                "face_confidence": a.face_confidence,
                "voice_emotion": a.voice_emotion,
                "voice_confidence": a.voice_confidence,
                "text_emotion": a.text_emotion,
                "text_confidence": a.text_confidence,
                "fused_emotion": a.fused_emotion,
                "fused_confidence": a.fused_confidence,
                "valence": a.valence,
                "arousal": a.arousal,
                "severity": a.severity,
                "transcript": a.transcript,
            }
            for a in session.analyses
        ],
    }


# ═══ Clinician Endpoints ═════════════════════════════════════════════════

@app.get("/api/clinician/patients")
async def list_patients(
    user: User = Depends(require_clinician),
    db: SASession = Depends(get_db),
):
    """List all patients (clinician only)."""
    patients = db.query(User).filter(User.role == "patient").all()
    return [
        {
            "id": p.id,
            "username": p.username,
            "full_name": p.full_name,
            "email": p.email,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "session_count": len(p.sessions),
        }
        for p in patients
    ]


@app.get("/api/clinician/patients/{patient_id}/sessions")
async def list_patient_sessions(
    patient_id: int,
    user: User = Depends(require_clinician),
    db: SASession = Depends(get_db),
):
    """List a patient's sessions (clinician only)."""
    patient = db.query(User).filter(User.id == patient_id, User.role == "patient").first()
    if not patient:
        raise HTTPException(404, "Patient not found")

    sessions = db.query(DBSession).filter(DBSession.user_id == patient_id).order_by(DBSession.end_time.desc()).all()
    return {
        "patient": {
            "id": patient.id,
            "username": patient.username,
            "full_name": patient.full_name,
        },
        "sessions": [
            {
                "id": s.id,
                "end_time": s.end_time.isoformat() if s.end_time else None,
                "final_severity": s.final_severity,
                "dominant_emotion": s.dominant_emotion,
                "avg_valence": s.avg_valence,
                "turn_count": s.turn_count,
                "analysis_count": len(s.analyses),
            }
            for s in sessions
        ],
    }


# ─── Pre-load Models at Startup ──────────────────────────────────────────

model_status = {
    "face": "loading",
    "voice": "loading",
    "text": "loading",
    "stt": "loading",
    "all_ready": False,
    "elapsed": 0,
}

@app.on_event("startup")
async def preload_models():
    """Eagerly load all ML models sequentially in a background thread.

    Sequential loading is required because:
    - Python's import system is not fully thread-safe for heavy ML packages
    - CUDA context initialization deadlocks when done from multiple threads
    - ThreadPoolExecutor causes 'interpreter shutdown' errors with torch imports
    """
    import threading

    def _load():
        import time
        start = time.perf_counter()
        logger.info("🔄 Pre-loading ML models (this happens once at startup)...")

        # ── 1. Face (MTCNN + ViT — heaviest, loads first) ──
        try:
            from multimodal.face.face_emotion import face_emotion_detector
            if face_emotion_detector.is_available():
                model_status["face"] = "ready"
                logger.info(f"✅ Face model loaded ({time.perf_counter() - start:.1f}s)")
            else:
                model_status["face"] = "error: not available"
                logger.error("Face model not available")
        except Exception as e:
            model_status["face"] = f"error: {e}"
            logger.error(f"Face model error: {e}")

        # ── 2. Voice (wav2vec2) ──
        try:
            from multimodal.voice.vocal_emotion import vocal_emotion_detector
            if vocal_emotion_detector.is_available():
                model_status["voice"] = "ready"
                logger.info(f"✅ Voice model loaded ({time.perf_counter() - start:.1f}s)")
            else:
                model_status["voice"] = "error: not available"
                logger.error("Voice model not available")
        except Exception as e:
            model_status["voice"] = f"error: {e}"
            logger.error(f"Voice model error: {e}")

        # ── 3. Text (DistilRoBERTa) ──
        try:
            from multimodal.text.text_emotion import text_emotion_analyzer
            if text_emotion_analyzer.is_available():
                model_status["text"] = "ready"
                logger.info(f"✅ Text model loaded ({time.perf_counter() - start:.1f}s)")
            else:
                model_status["text"] = "error: not available"
                logger.error("Text model not available")
        except Exception as e:
            model_status["text"] = f"error: {e}"
            logger.error(f"Text model error: {e}")

        # ── 4. STT (Whisper) ──
        try:
            from multimodal.stt.stt_engine import stt_engine
            if stt_engine.is_available():
                model_status["stt"] = "ready"
                logger.info(f"✅ STT model loaded ({time.perf_counter() - start:.1f}s)")
            else:
                model_status["stt"] = "error: not available"
                logger.error("STT model not available")
        except Exception as e:
            model_status["stt"] = f"error: {e}"
            logger.error(f"STT model error: {e}")

        elapsed = time.perf_counter() - start
        model_status["elapsed"] = round(elapsed, 1)
        model_status["all_ready"] = all(
            model_status[k] == "ready" for k in ["face", "voice", "text", "stt"]
        )
        logger.info(f"🚀 All models loaded in {elapsed:.1f}s — ready for requests!")

    # Run in background so uvicorn can start accepting requests immediately
    threading.Thread(target=_load, daemon=True).start()


@app.get("/api/models/status")
async def get_model_status():
    """Get the loading status of all ML models."""
    return model_status


# ─── Schemas ──────────────────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str

class LLMChatRequest(BaseModel):
    message: str
    history: Optional[List[ChatMessage]] = None
    user_id: Optional[str] = "default_user"

class EmotionData(BaseModel):
    dominant_emotion: str = "neutral"
    severity: str = "MILD"
    confidence: float = 0.0
    valence: float = 0.0
    arousal: float = 0.3
    safety_flags: dict = {}
    routing_reason: str = ""

class LLMChatResponse(BaseModel):
    response: str
    is_crisis: bool = False
    model_loaded: bool = True
    llm_failed: bool = False
    latency_ms: Optional[float] = None
    emotion: Optional[EmotionData] = None

class TTSRequest(BaseModel):
    text: str

class STTResponse(BaseModel):
    text: str
    success: bool
    confidence: float = 1.0
    language: str = "en"
    duration_ms: int = 0
    has_crisis_keywords: bool = False
    crisis_keywords: List[str] = []
    is_low_confidence: bool = False
    latency_ms: Optional[float] = None


# ─── Crisis Detection ────────────────────────────────────────────────────────

_CRISIS_PATTERN = re.compile(
    r'\b(suicide|kill myself|end my life|want to die|'
    r'harm myself|self-harm|hurting myself)\b',
    re.IGNORECASE
)

CRISIS_RESPONSE = (
    "I'm really concerned about what you've shared. Your safety is the most "
    "important thing right now. Please reach out to a crisis helpline — in "
    "Kerala, you can call DISHA at 1056 (24/7) or iCall at 9152987821. "
    "You don't have to face this alone."
)


# ─── Root Endpoints ──────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "service": "MHSRS API",
        "version": "2.0.0",
        "status": "running"
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}


# ─── LLM Endpoints ───────────────────────────────────────────────────────────

def _run_emotion_pipeline(message: str, user_id: str) -> EmotionData:
    """
    Run the full MIRO pipeline: text emotion → fusion → trend bridge → routing.
    Returns EmotionData for the response.
    """
    try:
        from multimodal.text.text_emotion import text_emotion_analyzer
        from multimodal.schemas import ModalityResult
        from multimodal.fusion.fusion_engine import fusion_engine
        from multimodal.integration.trend_bridge import trend_bridge

        # Step 1: Text emotion analysis
        text_result = text_emotion_analyzer.analyze(message)

        # Step 2: Create placeholder modalities (text-only mode)
        face_result = ModalityResult(source="face", error="No video input")
        voice_result = ModalityResult(source="voice", error="No audio input")

        # Step 3: Fusion
        fusion_result = fusion_engine.fuse([face_result, voice_result, text_result])

        # Step 4: Trend bridge → routing decision
        fusion_dict = fusion_result.model_dump()
        routing = trend_bridge.process_turn(user_id, fusion_dict)

        # Extract safety flags from text result metadata
        safety_flags = {}
        if text_result.metadata and "safety_flags" in text_result.metadata:
            safety_flags = text_result.metadata["safety_flags"]

        return EmotionData(
            dominant_emotion=fusion_result.dominant_emotion,
            severity=routing.severity,
            confidence=round(fusion_result.confidence, 3),
            valence=round(fusion_result.valence, 2),
            arousal=round(fusion_result.arousal, 2),
            safety_flags=safety_flags,
            routing_reason=routing.routing_reason,
        )

    except Exception as e:
        logger.error(f"Emotion pipeline error: {e}")
        return EmotionData()  # Neutral fallback


@app.post("/api/llm/chat", response_model=LLMChatResponse)
async def llm_chat(request: LLMChatRequest):
    """Chat with the LLM psychologist + MIRO emotion analysis."""
    import asyncio
    start_time = time.perf_counter()
    user_id = request.user_id or "default_user"

    # ── Run emotion pipeline + LLM call IN PARALLEL ──────────────
    from llm_service import llm_service, FALLBACK_RESPONSE

    # Convert history
    history = None
    if request.history:
        history = [{"role": m.role, "content": m.content} for m in request.history]

    loop = asyncio.get_event_loop()

    async def run_emotion():
        return await loop.run_in_executor(None, _run_emotion_pipeline, request.message, user_id)

    async def run_llm():
        try:
            return await llm_service.generate_response_async(
                user_message=request.message,
                conversation_history=history
            )
        except Exception as e:
            logger.error(f"LLM chat error: {e}")
            return None

    emotion, llm_response = await asyncio.gather(run_emotion(), run_llm())

    # ── Crisis Detection: LLM-based (primary) + keyword fallback ──
    is_crisis = False

    if llm_response and llm_response != FALLBACK_RESPONSE:
        # Primary: LLM contextual crisis detection
        # The LLM appends [CRISIS_DETECTED] only when it determines genuine crisis intent
        crisis_pattern = re.compile(r'\s*\[CRISIS_DETECTED\]\s*', re.IGNORECASE)
        if crisis_pattern.search(llm_response):
            is_crisis = True
            llm_response = crisis_pattern.sub('', llm_response).strip()
            logger.warning(f"CRISIS DETECTED by LLM (contextual): user_id={user_id}")
            # Override severity to SEVERE when LLM confirms genuine crisis
            emotion.severity = "SEVERE"
    else:
        # Fallback: keyword-based crisis detection ONLY when LLM is unavailable
        if _CRISIS_PATTERN.search(request.message):
            is_crisis = True
            emotion.severity = "SEVERE"
            logger.warning(f"CRISIS DETECTED by keyword fallback (LLM unavailable): user_id={user_id}")

    # Also check if emotion pipeline flagged crisis (safety net)
    if not is_crisis and emotion.severity == "SEVERE" and (
        emotion.safety_flags.get("suicidal_keywords")
        or emotion.safety_flags.get("self_harm_indicators")
    ):
        is_crisis = True
        logger.warning(f"CRISIS DETECTED by emotion pipeline safety flags: user_id={user_id}")

    if is_crisis:
        emotion.valence = -1.0

    logger.info(
        f"MIRO: {emotion.dominant_emotion} | {emotion.severity} | "
        f"v={emotion.valence} a={emotion.arousal} conf={emotion.confidence} | "
        f"crisis={is_crisis}"
    )

    latency_ms = (time.perf_counter() - start_time) * 1000
    logger.info(f"chat_latency_ms={latency_ms:.1f}")

    # If crisis, still return the LLM's empathetic response (not the canned one)
    if is_crisis and llm_response and llm_response != FALLBACK_RESPONSE:
        return LLMChatResponse(
            response=llm_response,
            is_crisis=True,
            model_loaded=True,
            latency_ms=latency_ms,
            emotion=emotion,
        )

    # Crisis with no LLM response — use canned response
    if is_crisis:
        return LLMChatResponse(
            response=CRISIS_RESPONSE,
            is_crisis=True,
            model_loaded=True,
            latency_ms=latency_ms,
            emotion=emotion,
        )

    if llm_response is None:
        return LLMChatResponse(
            response="[⚠️ The AI assistant encountered an error. Your message was received but could not be processed. Please try again.]",
            is_crisis=False,
            model_loaded=False,
            llm_failed=True,
            latency_ms=latency_ms,
            emotion=emotion,
        )

    failed = (llm_response == FALLBACK_RESPONSE)
    return LLMChatResponse(
        response=llm_response,
        is_crisis=False,
        model_loaded=llm_service.is_available(),
        llm_failed=failed,
        latency_ms=latency_ms,
        emotion=emotion,
    )


@app.get("/api/llm/status")
async def llm_status():
    """Check LLM service status and concurrency."""
    try:
        from llm_service import llm_service
        return {
            "available": llm_service.is_available(),
            "model": "nvidia/nemotron-3-super-120b-a12b:free",
            "concurrency": llm_service.get_concurrency_status()
        }
    except Exception:
        return {"available": False, "model": None, "concurrency": None}


# ─── Voice Endpoints ─────────────────────────────────────────────────────────

@app.post("/api/voice/stt", response_model=STTResponse)
async def speech_to_text(audio: UploadFile = File(...)):
    """Convert speech to text using local Whisper."""
    start_time = time.perf_counter()

    try:
        from voice_service import voice_service

        audio_bytes = await audio.read()
        logger.info(f"STT: received {len(audio_bytes)} bytes, filename={audio.filename}")

        if len(audio_bytes) < 1000:
            logger.warning(f"STT: audio too short ({len(audio_bytes)} bytes)")
            return STTResponse(
                text="Audio too short",
                success=False,
                latency_ms=(time.perf_counter() - start_time) * 1000
            )

        if not voice_service.is_stt_available():
            logger.error("STT: service not available!")
            return STTResponse(
                text="STT service not available",
                success=False,
                latency_ms=(time.perf_counter() - start_time) * 1000
            )

        logger.info("STT: starting transcription...")
        result = await voice_service.transcribe_async(audio_bytes)

        latency_ms = (time.perf_counter() - start_time) * 1000
        logger.info(f"STT: result='{result.text}' confidence={result.confidence:.2f} latency={latency_ms:.0f}ms")

        return STTResponse(
            text=result.text,
            success=bool(result.text and not result.text.startswith("Error:")),
            confidence=result.confidence,
            language=result.language,
            duration_ms=result.duration_ms,
            has_crisis_keywords=result.has_crisis_keywords,
            crisis_keywords=result.crisis_keywords_found,
            is_low_confidence=result.is_low_confidence,
            latency_ms=latency_ms
        )

    except Exception as e:
        logger.error(f"STT endpoint error: {e}")
        return STTResponse(
            text=f"Error: {str(e)}",
            success=False,
            latency_ms=(time.perf_counter() - start_time) * 1000
        )


@app.post("/api/voice/tts")
async def text_to_speech(request: TTSRequest):
    """Convert text to speech using edge-tts (streaming MP3)."""
    from voice_service import voice_service

    if not request.text.strip():
        raise HTTPException(400, "Text cannot be empty")

    text = request.text[:500]  # Limit for performance

    if not voice_service.is_tts_available():
        raise HTTPException(501, "TTS service unavailable.")

    async def audio_stream():
        try:
            import edge_tts
            communicate = edge_tts.Communicate(text, "en-US-JennyNeural")
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]
        except Exception as e:
            logger.error(f"TTS stream error: {e}")

    return StreamingResponse(
        audio_stream(),
        media_type="audio/mpeg",
        headers={"Content-Disposition": "inline; filename=response.mp3"}
    )


@app.get("/api/voice/status")
async def voice_status():
    """Check if voice services are available."""
    try:
        from voice_service import voice_service
        status = voice_service.get_status()
        return {
            "stt_available": status["stt"].get("available", False),
            "tts_available": status["tts"].get("available", False),
            "whisper_model": status["stt"].get("model", "unknown"),
            "details": status
        }
    except Exception as e:
        return {
            "stt_available": False,
            "tts_available": False,
            "error": str(e)
        }


# ─── Multimodal Endpoints ───────────────────────────────────────────────────

@app.post("/api/multimodal/turn")
async def multimodal_turn(
    audio: UploadFile = File(...),
    video: UploadFile | None = File(None),
):
    """
    Process one multimodal emotion analysis turn.

    Accepts audio (required) + video frame (optional).
    Runs: STT → parallel [face, voice, text emotion] → fusion → severity.
    Returns TurnResult JSON.
    """
    start_time = time.perf_counter()

    try:
        from multimodal.orchestrator import orchestrator
        from multimodal.capture.video_capture import video_capture

        # Read audio
        audio_bytes = await audio.read()
        if len(audio_bytes) < 1000:
            raise HTTPException(400, "Audio too short")

        # Read video frame (optional)
        video_frame = None
        if video:
            video_bytes = await video.read()
            video_frame = video_capture.capture_frame_from_bytes(video_bytes)

        # Run full pipeline
        result = await orchestrator.process_turn(audio_bytes, video_frame)

        logger.info(
            f"Multimodal turn: {result.fusion.dominant_emotion} "
            f"(severity={result.severity}, latency={result.latency_ms:.0f}ms)"
        )

        return result.model_dump()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Multimodal turn error: {e}")
        raise HTTPException(500, f"Pipeline error: {str(e)}")


@app.post("/api/multimodal/turn-text")
async def multimodal_turn_text(request: LLMChatRequest):
    """
    Process a text-only emotion analysis turn (no audio/video).
    Useful for typed chat integration.
    """
    try:
        from multimodal.orchestrator import orchestrator

        result = await orchestrator.process_turn_text_only(request.message)

        return result.model_dump()

    except Exception as e:
        logger.error(f"Multimodal text turn error: {e}")
        raise HTTPException(500, f"Pipeline error: {str(e)}")


def _build_contextual_fallback(face_result, voice_result, text_result, emotion, transcript: str) -> str:
    """Build a rich fallback response when LLM fails, referencing all modalities."""
    import random
    parts = []

    # Reference facial expression
    if face_result.confidence > 0:
        face_phrases = {
            "happiness": "I can see from your expression that there's some positivity there.",
            "sadness": "I noticed your expression carries some sadness.",
            "anger": "I can see some frustration in your expression.",
            "fear": "Your expression seems to reflect some worry or anxiety.",
            "surprise": "You seem surprised about something.",
            "disgust": "I can sense some discomfort from your expression.",
            "neutral": "Your expression appears quite calm.",
        }
        parts.append(face_phrases.get(face_result.dominant_emotion,
            f"Your facial expression suggests {face_result.dominant_emotion}."))

    # Reference voice tone
    if voice_result.confidence > 0:
        voice_phrases = {
            "happiness": "Your voice also carries a lighter tone.",
            "sadness": "I'm hearing a heaviness in your tone of voice.",
            "anger": "I can hear some tension in your voice.",
            "fear": "Your voice seems to carry some unease.",
            "neutral": "Your voice has a steady, even tone.",
        }
        parts.append(voice_phrases.get(voice_result.dominant_emotion,
            f"Your voice conveys {voice_result.dominant_emotion}."))

    # Reference what they said
    if transcript and len(transcript.strip()) > 0:
        text_emotion = text_result.dominant_emotion if text_result.confidence > 0 else None
        
        if text_emotion and text_emotion != "neutral":
            text_phrases = [
                f"From what you've shared, I can pick up on some {text_emotion}.",
                f"The things you're describing seem to carry a lot of {text_emotion}.",
                f"I can hear the {text_emotion} in what you're telling me.",
                f"What you've just shared really conveys a sense of {text_emotion}.",
                f"It sounds like there's some {text_emotion} wrapped up in what you just said."
            ]
            parts.append(random.choice(text_phrases))
        else:
            neutral_phrases = [
                "I've listened carefully to what you just shared.",
                "I hear the situation you're describing.",
                "Thank you for sharing those thoughts with me.",
                "I'm taking in everything you just mentioned.",
                "I appreciate you being open about what happened."
            ]
            parts.append(random.choice(neutral_phrases))

    if parts:
        response = " ".join(parts)
        closing_phrases = [
            " Can you tell me more about what's going on and how you're feeling right now?",
            " I'd like to understand better—could you expand on that a bit?",
            " How are you feeling about all of this right now?",
            " What thoughts are going through your mind as you share this?"
        ]
        response += random.choice(closing_phrases)
    else:
        response = (
            f"Thank you for sharing that video. I'm sensing that you're feeling "
            f"{emotion.dominant_emotion}. I'm here to listen — "
            f"can you tell me more about what's been on your mind?"
        )

    return response


@app.post("/api/multimodal/analyze-video")
async def analyze_video(
    video: UploadFile = File(...),
    user_id: str = "default_user",
):
    """
    Analyze an uploaded video: extract face + voice + text emotions.

    Pipeline:
      1. Extract audio (WAV) + frames from video
      2. STT on audio → transcript
      3. Face emotion from best frame
      4. Voice emotion from audio
      5. Text emotion from transcript
      6. Fusion → trend bridge → routing
      7. Generate initial LLM response based on detected emotion

    Returns: emotion data + transcript + initial response
    """
    start_time = time.perf_counter()

    try:
        from video_processor import video_processor
        from multimodal.face.face_emotion import face_emotion_detector
        from multimodal.voice.vocal_emotion import vocal_emotion_detector
        from multimodal.text.text_emotion import text_emotion_analyzer
        from multimodal.schemas import ModalityResult
        from multimodal.fusion.fusion_engine import fusion_engine
        from multimodal.integration.trend_bridge import trend_bridge

        # ── Step 1: Read and process video ──────────────────────────
        video_bytes = await video.read()
        if len(video_bytes) < 5000:
            raise HTTPException(400, "Video file too small or empty")

        result = video_processor.process_video(video_bytes, video.filename or "video.mp4")
        if result.get("error"):
            raise HTTPException(400, f"Video processing error: {result['error']}")

        frames = result.get("frames", [])
        audio_bytes = result.get("audio_bytes")
        transcript = result.get("transcript", "")
        duration = result.get("duration_seconds", 0)

        logger.info(
            f"Video processed: {len(frames)} frames, "
            f"audio={'yes' if audio_bytes else 'no'}, "
            f"transcript='{transcript[:50]}...', duration={duration:.1f}s"
        )

        # ── Step 2: Run emotion analysis on all 3 modalities IN PARALLEL ─
        import asyncio
        loop = asyncio.get_event_loop()

        async def analyze_face():
            if not frames:
                return ModalityResult(source="face", error="No frames extracted")
            best_frame = frames[len(frames) // 2]
            try:
                return await loop.run_in_executor(None, face_emotion_detector.analyze, best_frame)
            except Exception as e:
                logger.error(f"Face analysis error: {e}")
                return ModalityResult(source="face", error=str(e))

        async def analyze_voice():
            if not audio_bytes or len(audio_bytes) <= 1000:
                return ModalityResult(source="voice", error="No audio extracted")
            try:
                return await loop.run_in_executor(None, vocal_emotion_detector.analyze, audio_bytes)
            except Exception as e:
                logger.error(f"Voice analysis error: {e}")
                return ModalityResult(source="voice", error=str(e))

        async def analyze_text():
            if not transcript or len(transcript.strip()) <= 2:
                return ModalityResult(source="text", error="No transcript")
            try:
                return await loop.run_in_executor(None, text_emotion_analyzer.analyze, transcript)
            except Exception as e:
                logger.error(f"Text analysis error: {e}")
                return ModalityResult(source="text", error=str(e))

        # Run all 3 in parallel — total time = max(face, voice, text) instead of sum
        face_result, voice_result, text_result = await asyncio.gather(
            analyze_face(), analyze_voice(), analyze_text()
        )

        # ── Step 3: Fusion ──────────────────────────────────────────
        fusion_result = fusion_engine.fuse([face_result, voice_result, text_result])

        # ── Step 4: Trend bridge → routing ──────────────────────────
        fusion_dict = fusion_result.model_dump()
        routing = trend_bridge.process_turn(user_id, fusion_dict)

        # Extract safety flags
        safety_flags = {}
        if text_result.metadata and "safety_flags" in text_result.metadata:
            safety_flags = text_result.metadata["safety_flags"]

        emotion = EmotionData(
            dominant_emotion=fusion_result.dominant_emotion,
            severity=routing.severity,
            confidence=round(fusion_result.confidence, 3),
            valence=round(fusion_result.valence, 2),
            arousal=round(fusion_result.arousal, 2),
            safety_flags=safety_flags,
            routing_reason=routing.routing_reason,
        )

        # ── Step 5: Generate initial LLM response ──────────────────
        initial_response = ""
        is_crisis = emotion.severity == "SEVERE" and (
            safety_flags.get("suicidal_keywords")
            or safety_flags.get("self_harm_indicators")
        )

        if is_crisis:
            initial_response = CRISIS_RESPONSE
        else:
            try:
                from llm_service import llm_service, ANALYST_PROMPT, FALLBACK_RESPONSE

                # Build multimodal-aware prompt
                modality_details = []
                if face_result.confidence > 0:
                    modality_details.append(
                        f"Facial expression: {face_result.dominant_emotion} ({face_result.confidence:.0%} confident)"
                    )
                if voice_result.confidence > 0:
                    modality_details.append(
                        f"Voice tone: {voice_result.dominant_emotion} ({voice_result.confidence:.0%} confident)"
                    )
                if text_result.confidence > 0:
                    modality_details.append(
                        f"Speech content: {text_result.dominant_emotion} ({text_result.confidence:.0%} confident)"
                    )

                modality_str = "; ".join(modality_details) if modality_details else "neutral across all channels"

                emotion_context = (
                    f"The user shared a video. Multimodal emotion analysis detected: {modality_str}. "
                    f"Overall fused emotion: {emotion.dominant_emotion} (valence={emotion.valence}, arousal={emotion.arousal}). "
                    f"They said: \"{transcript[:200]}\". "
                    f"Respond empathetically. Reference what you observed from their face, voice, and words. "
                    f"Ask a thoughtful follow-up question to understand their emotional state better."
                )

                initial_response = await llm_service.generate_response_async(
                    user_message=emotion_context,
                    conversation_history=None,
                    system_prompt=ANALYST_PROMPT
                )

                # Check for LLM-based crisis detection in the response
                crisis_marker = re.compile(r'\s*\[CRISIS_DETECTED\]\s*', re.IGNORECASE)
                if crisis_marker.search(initial_response):
                    is_crisis = True
                    initial_response = crisis_marker.sub('', initial_response).strip()
                    emotion.severity = "SEVERE"
                    logger.warning(f"CRISIS DETECTED by LLM in video analysis: user_id={user_id}")

                # If LLM returned generic fallback, build a contextual one instead
                if initial_response == FALLBACK_RESPONSE:
                    initial_response = _build_contextual_fallback(
                        face_result, voice_result, text_result, emotion, transcript
                    )

            except Exception as e:
                logger.error(f"LLM initial response error: {e}")
                initial_response = _build_contextual_fallback(
                    face_result, voice_result, text_result, emotion, transcript
                )

        if is_crisis:
            emotion.valence = -1.0

        latency_ms = (time.perf_counter() - start_time) * 1000

        logger.info(
            f"Video analysis complete: {emotion.dominant_emotion} | {emotion.severity} | "
            f"{latency_ms:.0f}ms | modalities: face={face_result.dominant_emotion}, "
            f"voice={voice_result.dominant_emotion}, text={text_result.dominant_emotion}"
        )

        return {
            "success": True,
            "transcript": transcript,
            "duration_seconds": round(duration, 1),
            "emotion": emotion.model_dump(),
            "modalities": {
                "face": {
                    "emotion": face_result.dominant_emotion,
                    "confidence": round(face_result.confidence, 3),
                    "valence": round(face_result.valence, 2),
                    "error": face_result.error,
                },
                "voice": {
                    "emotion": voice_result.dominant_emotion,
                    "confidence": round(voice_result.confidence, 3),
                    "valence": round(voice_result.valence, 2),
                    "error": voice_result.error,
                },
                "text": {
                    "emotion": text_result.dominant_emotion,
                    "confidence": round(text_result.confidence, 3),
                    "valence": round(text_result.valence, 2),
                    "error": text_result.error,
                },
            },
            "initial_response": initial_response,
            "is_crisis": is_crisis,
            "latency_ms": round(latency_ms, 1),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Video analysis error: {e}", exc_info=True)
        raise HTTPException(500, f"Video analysis failed: {str(e)}")
