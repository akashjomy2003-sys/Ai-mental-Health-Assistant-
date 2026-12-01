"""
STT Engine — Speech-to-Text using faster-whisper

Singleton pattern: model loaded once at first use, reused across all turns.
Target latency: <1.5s per utterance.
"""

import os
import time
import logging
import tempfile

logger = logging.getLogger(__name__)

# Config
WHISPER_MODEL = "tiny"       # tiny/base/small — tiny is fastest

# Auto-detect GPU
import torch as _torch
WHISPER_DEVICE = "cuda" if _torch.cuda.is_available() else "cpu"
COMPUTE_TYPE = "float16" if WHISPER_DEVICE == "cuda" else "int8"


class STTEngine:
    """Local STT using faster-whisper. Singleton."""

    _instance = None
    _model = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if STTEngine._model is not None:
            return
        self._load_model()

    def _load_model(self):
        try:
            from faster_whisper import WhisperModel

            logger.info(f"Loading Whisper model: {WHISPER_MODEL}")
            start = time.perf_counter()

            STTEngine._model = WhisperModel(
                WHISPER_MODEL,
                device=WHISPER_DEVICE,
                compute_type=COMPUTE_TYPE
            )

            load_time = time.perf_counter() - start
            logger.info(f"Whisper loaded in {load_time:.2f}s")

        except ImportError:
            logger.error("faster-whisper not installed. Run: pip install faster-whisper")
            STTEngine._model = None
        except Exception as e:
            logger.error(f"Failed to load Whisper: {e}")
            STTEngine._model = None

    def is_available(self) -> bool:
        return self._model is not None

    def transcribe(self, audio_bytes: bytes) -> tuple[str, float]:
        """
        Transcribe audio bytes to text.

        Args:
            audio_bytes: WAV audio bytes (16kHz mono)

        Returns:
            (transcript, confidence) tuple
        """
        if not self.is_available():
            return ("Error: STT not available", 0.0)

        start = time.perf_counter()

        # Write to temp file (faster-whisper needs file path)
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

            text_parts = []
            confidences = []

            for segment in segments:
                text_parts.append(segment.text)
                if segment.words:
                    confidences.extend(w.probability for w in segment.words)

            text = " ".join(text_parts).strip()
            confidence = sum(confidences) / len(confidences) if confidences else 0.8

            latency = (time.perf_counter() - start) * 1000
            logger.info(f"STT: '{text[:50]}...' confidence={confidence:.2f} latency={latency:.0f}ms")

            return (text, confidence)

        except Exception as e:
            logger.error(f"STT error: {e}")
            return (f"Error: {e}", 0.0)

        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


# Global instance
stt_engine = STTEngine()
