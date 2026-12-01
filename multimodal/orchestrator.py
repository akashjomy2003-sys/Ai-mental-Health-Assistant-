"""
Multimodal Orchestrator — Turn-Based Pipeline Coordinator

Responsibilities:
1. Call STT (audio → text)
2. Trigger face, voice, text emotion analysis in parallel
3. Collect all modality outputs
4. Pass to fusion engine
5. Return unified TurnResult

Parallel execution via ThreadPoolExecutor (GPU-safe).
"""

import time
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from multimodal.schemas import TurnResult
from multimodal.stt.stt_engine import stt_engine
from multimodal.face.face_emotion import face_emotion_detector
from multimodal.voice.vocal_emotion import vocal_emotion_detector
from multimodal.text.text_emotion import text_emotion_analyzer
from multimodal.fusion.fusion_engine import fusion_engine

logger = logging.getLogger(__name__)

# Thread pool for CPU/GPU-bound inference (avoids GIL blocking)
_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="emotion")


class MultimodalOrchestrator:
    """
    Turn-based multimodal emotion pipeline.

    Each turn:
      audio + video_frame → STT → parallel [face, voice, text] → fusion → TurnResult

    Models are loaded once at first use and never reloaded.
    """

    async def process_turn(
        self,
        audio_bytes: bytes,
        video_frame: np.ndarray | None = None,
    ) -> TurnResult:
        """
        Process one conversational turn.

        Args:
            audio_bytes: WAV audio (16kHz mono)
            video_frame: BGR numpy array from webcam (optional)

        Returns:
            TurnResult with transcript, fusion, severity, latency
        """
        turn_start = time.perf_counter()
        loop = asyncio.get_event_loop()

        # ── Step 1: STT ──────────────────────────────────────────────────
        stt_start = time.perf_counter()
        transcript, stt_confidence = await loop.run_in_executor(
            _executor, stt_engine.transcribe, audio_bytes
        )
        stt_ms = (time.perf_counter() - stt_start) * 1000
        logger.info(f"STT completed: {stt_ms:.0f}ms")

        # ── Step 2: Parallel emotion analysis ────────────────────────────
        emotion_start = time.perf_counter()

        face_task = loop.run_in_executor(
            _executor, face_emotion_detector.analyze, video_frame
        )
        voice_task = loop.run_in_executor(
            _executor, vocal_emotion_detector.analyze, audio_bytes
        )
        text_task = loop.run_in_executor(
            _executor, text_emotion_analyzer.analyze, transcript
        )

        # Await all three in parallel
        face_result, voice_result, text_result = await asyncio.gather(
            face_task, voice_task, text_task
        )

        emotion_ms = (time.perf_counter() - emotion_start) * 1000
        logger.info(f"Emotion analysis completed: {emotion_ms:.0f}ms")

        # ── Step 3: Fusion ───────────────────────────────────────────────
        fusion_result = fusion_engine.fuse([face_result, voice_result, text_result])
        severity = fusion_engine.determine_severity(fusion_result)

        # ── Step 4: Package result ───────────────────────────────────────
        total_ms = (time.perf_counter() - turn_start) * 1000
        logger.info(f"Turn completed: {total_ms:.0f}ms total")

        return TurnResult(
            transcript=transcript,
            fusion=fusion_result,
            severity=severity,
            latency_ms=total_ms,
        )

    async def process_turn_text_only(self, text: str) -> TurnResult:
        """
        Process a turn with only text input (no audio/video).
        Useful for typed chat or testing.
        """
        turn_start = time.perf_counter()
        loop = asyncio.get_event_loop()

        # Only text emotion
        text_result = await loop.run_in_executor(
            _executor, text_emotion_analyzer.analyze, text
        )

        fusion_result = fusion_engine.fuse([text_result])
        severity = fusion_engine.determine_severity(fusion_result)

        total_ms = (time.perf_counter() - turn_start) * 1000

        return TurnResult(
            transcript=text,
            fusion=fusion_result,
            severity=severity,
            latency_ms=total_ms,
        )


# Global instance
orchestrator = MultimodalOrchestrator()
