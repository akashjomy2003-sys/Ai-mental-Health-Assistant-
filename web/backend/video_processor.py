"""
Video Processor — Extract audio and frames from uploaded video files

Supports: .mp4, .webm, .avi, .mov, .mkv
Uses OpenCV for frame extraction, moviepy for audio extraction.

Pipeline:
  1. Save uploaded video to temp file
  2. Extract audio track → WAV bytes (16kHz mono)
  3. Extract key frames → list of numpy arrays
  4. Clean up temp files
"""

import io
import os
import time
import wave
import struct
import tempfile
import logging
from pathlib import Path

import cv2
import numpy as np

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".mp4", ".webm", ".avi", ".mov", ".mkv"}
MAX_FRAMES = 10  # Max frames to extract for face analysis
TARGET_AUDIO_SR = 16000


class VideoProcessor:
    """Extract audio and frames from uploaded video files."""

    def process_video(self, video_bytes: bytes, filename: str = "video.mp4") -> dict:
        """
        Process a video file: extract audio + frames.

        Args:
            video_bytes: Raw video file bytes
            filename: Original filename (for extension detection)

        Returns:
            {
                "audio_bytes": bytes (WAV format),
                "frames": list[np.ndarray] (BGR frames),
                "duration_seconds": float,
                "frame_count": int,
                "transcript": str (from STT),
                "error": str | None
            }
        """
        start = time.perf_counter()

        # Validate extension
        ext = Path(filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            return {"error": f"Unsupported format: {ext}. Use: {SUPPORTED_EXTENSIONS}"}

        # Save to temp file
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as f:
                f.write(video_bytes)
                tmp_path = f.name

            logger.info(f"Video saved to temp: {tmp_path} ({len(video_bytes)} bytes)")

            # Extract frames
            frames, duration, fps = self._extract_frames(tmp_path)
            logger.info(f"Extracted {len(frames)} frames, duration={duration:.1f}s, fps={fps:.1f}")

            # Extract audio
            audio_bytes = self._extract_audio(tmp_path, duration)
            if audio_bytes:
                logger.info(f"Extracted audio: {len(audio_bytes)} bytes")
            else:
                logger.warning("No audio track found in video")

            # Run STT on audio
            transcript = ""
            if audio_bytes:
                try:
                    from multimodal.stt.stt_engine import stt_engine
                    transcript, _ = stt_engine.transcribe(audio_bytes)
                    logger.info(f"Transcript: '{transcript[:60]}...'")
                except Exception as e:
                    logger.error(f"STT error: {e}")

            elapsed = (time.perf_counter() - start) * 1000
            logger.info(f"Video processing complete: {elapsed:.0f}ms")

            return {
                "audio_bytes": audio_bytes,
                "frames": frames,
                "duration_seconds": duration,
                "frame_count": len(frames),
                "transcript": transcript,
                "fps": fps,
                "error": None,
            }

        except Exception as e:
            logger.error(f"Video processing error: {e}", exc_info=True)
            return {"error": str(e)}

        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass

    def _extract_frames(self, video_path: str) -> tuple[list[np.ndarray], float, float]:
        """
        Extract evenly-spaced frames from video using OpenCV.

        Returns:
            (frames, duration_seconds, fps)
        """
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {video_path}")

        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration = total_frames / fps if fps > 0 else 0

            # Calculate which frames to extract (evenly spaced)
            n_extract = min(MAX_FRAMES, max(1, int(duration)))  # ~1 per second, max 10
            if total_frames <= n_extract:
                frame_indices = list(range(total_frames))
            else:
                step = total_frames / n_extract
                frame_indices = [int(i * step) for i in range(n_extract)]

            frames = []
            for idx in frame_indices:
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                ret, frame = cap.read()
                if ret and frame is not None:
                    frames.append(frame)

            return frames, duration, fps

        finally:
            cap.release()

    def _extract_audio(self, video_path: str, duration: float) -> bytes | None:
        """
        Extract audio from video as WAV bytes.

        Uses moviepy if available, falls back to OpenCV-only (no audio).
        """
        # Try moviepy first (best quality)
        try:
            return self._extract_audio_moviepy(video_path)
        except ImportError:
            logger.warning("moviepy not installed, trying pydub...")
        except Exception as e:
            logger.warning(f"moviepy audio extraction failed: {e}")

        # Try pydub
        try:
            return self._extract_audio_pydub(video_path)
        except ImportError:
            logger.warning("pydub not installed")
        except Exception as e:
            logger.warning(f"pydub audio extraction failed: {e}")

        # Generate silence as fallback (audio analysis will just return neutral)
        logger.warning("No audio extraction library available. Generating silence.")
        return self._generate_silence(duration)

    def _extract_audio_moviepy(self, video_path: str) -> bytes:
        """Extract audio using moviepy v2."""
        from moviepy import VideoFileClip

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_wav = tmp.name

        try:
            clip = VideoFileClip(video_path)
            if clip.audio is None:
                dur = clip.duration
                clip.close()
                return self._generate_silence(dur)

            clip.audio.write_audiofile(
                tmp_wav, fps=TARGET_AUDIO_SR, nbytes=2,
                codec="pcm_s16le"
            )
            clip.close()

            with open(tmp_wav, "rb") as f:
                return f.read()
        finally:
            if os.path.exists(tmp_wav):
                os.unlink(tmp_wav)

    def _extract_audio_pydub(self, video_path: str) -> bytes:
        """Extract audio using pydub (requires ffmpeg)."""
        from pydub import AudioSegment

        audio = AudioSegment.from_file(video_path)
        audio = audio.set_frame_rate(TARGET_AUDIO_SR).set_channels(1).set_sample_width(2)

        buf = io.BytesIO()
        audio.export(buf, format="wav")
        return buf.getvalue()

    def _generate_silence(self, duration: float) -> bytes:
        """Generate silent WAV as fallback."""
        n_samples = int(TARGET_AUDIO_SR * max(0.5, duration))
        samples = np.zeros(n_samples, dtype=np.int16)

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(TARGET_AUDIO_SR)
            wf.writeframes(samples.tobytes())

        return buf.getvalue()


# Global instance
video_processor = VideoProcessor()
