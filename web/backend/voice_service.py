"""
Voice Service - Local STT (faster-whisper) + TTS (edge-tts)

Merged from stt/ module + voice_service into a single file.
"""

import re
import asyncio
import logging
import time
import tempfile
import os
import io
from typing import Optional, Tuple, List

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# TRANSCRIPTION RESULT MODEL (from stt/models.py)
# ═══════════════════════════════════════════════════════════════════════════════

class TranscriptionResult(BaseModel):
    """Structured output from STT transcription."""
    text: str = Field(default="", description="Transcribed text")
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    language: str = Field(default="en")
    duration_ms: int = Field(ge=0, default=0)
    is_final: bool = True
    has_crisis_keywords: bool = False
    crisis_keywords_found: List[str] = Field(default_factory=list)
    is_low_confidence: bool = False


# ═══════════════════════════════════════════════════════════════════════════════
# CRISIS KEYWORD SCANNER (from stt/crisis_scanner.py)
# ═══════════════════════════════════════════════════════════════════════════════

_SUICIDAL_PATTERN = re.compile(
    r'\b(kill myself|suicide|suicidal|end my life|want to die|'
    r'don\'t want to live|better off dead|end it all|take my life)\b',
    re.IGNORECASE
)

_SELF_HARM_PATTERN = re.compile(
    r'\b(hurt myself|harm myself|self[- ]?harm|cutting myself|'
    r'burn myself|scratch myself)\b',
    re.IGNORECASE
)

_VIOLENCE_PATTERN = re.compile(
    r'\b(kill someone|hurt someone|murder|attack them|'
    r'make them pay)\b',
    re.IGNORECASE
)

_PSYCHOSIS_PATTERN = re.compile(
    r'\b(voices told me|they\'re watching me|'
    r'not real|aliens|government tracking)\b',
    re.IGNORECASE
)


def scan_for_crisis(text: str) -> Tuple[bool, List[str]]:
    """Scan text for crisis keywords. Returns (has_crisis, keywords_found)."""
    if not text:
        return False, []

    keywords_found = []
    for pattern in [_SUICIDAL_PATTERN, _SELF_HARM_PATTERN,
                    _VIOLENCE_PATTERN, _PSYCHOSIS_PATTERN]:
        matches = pattern.findall(text)
        keywords_found.extend(matches)

    # Deduplicate while preserving order
    seen = set()
    unique = []
    for kw in keywords_found:
        kw_lower = kw.lower()
        if kw_lower not in seen:
            seen.add(kw_lower)
            unique.append(kw)

    return len(unique) > 0, unique


# ═══════════════════════════════════════════════════════════════════════════════
# WHISPER TRANSCRIBER (from stt/transcriber.py)
# ═══════════════════════════════════════════════════════════════════════════════

WHISPER_MODEL = "tiny"
WHISPER_DEVICE = "cpu"
WHISPER_COMPUTE_TYPE = "int8"
MIN_AUDIO_LENGTH_MS = 500
CONFIDENCE_THRESHOLD = 0.7


class WhisperTranscriber:
    """Local STT using faster-whisper. Singleton pattern."""

    _instance = None
    _model = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if WhisperTranscriber._initialized:
            return
        self._load_model()
        WhisperTranscriber._initialized = True

    def _load_model(self):
        """Load Whisper model."""
        try:
            from faster_whisper import WhisperModel

            logger.info(f"Loading Whisper model: {WHISPER_MODEL}")
            start = time.perf_counter()

            WhisperTranscriber._model = WhisperModel(
                WHISPER_MODEL,
                device=WHISPER_DEVICE,
                compute_type=WHISPER_COMPUTE_TYPE
            )

            load_time = time.perf_counter() - start
            logger.info(f"Whisper model loaded in {load_time:.2f}s")

        except ImportError:
            logger.warning("faster-whisper not installed. Run: pip install faster-whisper")
            WhisperTranscriber._model = None
        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            WhisperTranscriber._model = None

    def is_available(self) -> bool:
        return self._model is not None

    def transcribe(self, audio_bytes: bytes) -> TranscriptionResult:
        """Transcribe audio bytes synchronously."""
        start_time = time.perf_counter()

        if not self.is_available():
            return TranscriptionResult(
                text="Error: STT model not available",
                confidence=0.0,
                is_low_confidence=True
            )

        if len(audio_bytes) < MIN_AUDIO_LENGTH_MS * 16:
            return TranscriptionResult(
                text="", confidence=0.0, duration_ms=0, is_low_confidence=True
            )

        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp.write(audio_bytes)
                tmp_path = tmp.name

            try:
                segments, info = self._model.transcribe(
                    tmp_path,
                    beam_size=1,
                    word_timestamps=False,
                    vad_filter=True,
                    language="en",
                )

                full_text = []
                confidences = []

                for segment in segments:
                    full_text.append(segment.text)
                    if segment.words:
                        for word in segment.words:
                            confidences.append(word.probability)

                text = " ".join(full_text).strip()
                avg_confidence = (
                    sum(confidences) / len(confidences)
                    if confidences else 1.0
                )

                has_crisis, crisis_keywords = scan_for_crisis(text)
                duration_ms = int(info.duration * 1000)

                latency_ms = (time.perf_counter() - start_time) * 1000
                logger.info(
                    f"stt_latency_ms={latency_ms:.1f} "
                    f"confidence={avg_confidence:.2f}"
                )

                return TranscriptionResult(
                    text=text,
                    confidence=avg_confidence,
                    language=info.language or "en",
                    duration_ms=duration_ms,
                    has_crisis_keywords=has_crisis,
                    crisis_keywords_found=crisis_keywords,
                    is_low_confidence=avg_confidence < CONFIDENCE_THRESHOLD
                )

            finally:
                try:
                    os.unlink(tmp_path)
                except:
                    pass

        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return TranscriptionResult(
                text=f"Error: {str(e)}",
                confidence=0.0,
                is_low_confidence=True
            )

    async def transcribe_async(self, audio_bytes: bytes) -> TranscriptionResult:
        """Transcribe audio bytes asynchronously (non-blocking)."""
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self.transcribe, audio_bytes),
                timeout=15.0
            )
        except asyncio.TimeoutError:
            logger.error("STT transcription timed out after 15s")
            return TranscriptionResult(
                text="Error: Transcription timed out",
                confidence=0.0,
                is_low_confidence=True
            )

    def get_status(self) -> dict:
        return {
            "available": self.is_available(),
            "model": WHISPER_MODEL,
            "device": WHISPER_DEVICE,
            "compute_type": WHISPER_COMPUTE_TYPE
        }


# ═══════════════════════════════════════════════════════════════════════════════
# VOICE SERVICE (from app/core/voice_service.py)
# ═══════════════════════════════════════════════════════════════════════════════

TTS_VOICE = "en-US-JennyNeural"


class VoiceService:
    """Voice service integrating local STT (Whisper) and TTS (edge-tts)."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._stt = WhisperTranscriber()
        self._tts_available = False
        try:
            import edge_tts
            self._tts_available = True
            logger.info(f"TTS service initialized (voice: {TTS_VOICE})")
        except ImportError:
            logger.warning("edge-tts not installed. Run: pip install edge-tts")
        self._initialized = True

    async def transcribe_async(self, audio_bytes: bytes) -> TranscriptionResult:
        """Transcribe audio (async, non-blocking)."""
        return await self._stt.transcribe_async(audio_bytes)

    def is_stt_available(self) -> bool:
        return self._stt.is_available()

    def is_tts_available(self) -> bool:
        return self._tts_available

    def get_status(self) -> dict:
        return {
            "stt": self._stt.get_status(),
            "tts": {"available": self._tts_available, "voice": TTS_VOICE}
        }


# Global instance
voice_service = VoiceService()
