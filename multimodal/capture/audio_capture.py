"""
Audio Capture — Microphone recording with silence detection

Uses sounddevice for low-latency cross-platform recording.
Returns WAV bytes suitable for STT and vocal emotion analysis.
"""

import io
import wave
import logging
import numpy as np

logger = logging.getLogger(__name__)

# Recording config
SAMPLE_RATE = 16000       # 16kHz (optimal for Whisper + emotion models)
CHANNELS = 1              # Mono
DTYPE = "int16"           # 16-bit PCM
MAX_DURATION_S = 15       # Hard cap per turn
SILENCE_THRESHOLD = 500   # Amplitude threshold for silence detection
SILENCE_DURATION_S = 1.5  # Seconds of silence before auto-stop


class AudioCapture:
    """Captures audio from the default microphone."""

    def __init__(self):
        self._sd = None
        try:
            import sounddevice as sd
            self._sd = sd
            logger.info(f"AudioCapture ready (device: {sd.query_devices(kind='input')['name']})")
        except ImportError:
            logger.warning("sounddevice not installed. Run: pip install sounddevice")
        except Exception as e:
            logger.warning(f"AudioCapture init error: {e}")

    def is_available(self) -> bool:
        return self._sd is not None

    def record(self, max_duration: float = MAX_DURATION_S) -> bytes:
        """
        Record from microphone until silence or max duration.
        Returns WAV bytes (16kHz mono 16-bit PCM).
        """
        if not self.is_available():
            raise RuntimeError("AudioCapture not available (sounddevice not installed)")

        total_frames = int(max_duration * SAMPLE_RATE)
        logger.info(f"Recording (max {max_duration}s)...")

        # Record full duration
        audio = self._sd.rec(
            total_frames,
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype=DTYPE,
            blocking=True
        )

        # Trim trailing silence
        audio = self._trim_silence(audio)
        logger.info(f"Recorded {len(audio) / SAMPLE_RATE:.1f}s of audio")

        return self._to_wav_bytes(audio)

    def _trim_silence(self, audio: np.ndarray) -> np.ndarray:
        """Remove trailing silence from recording."""
        silence_samples = int(SILENCE_DURATION_S * SAMPLE_RATE)
        abs_audio = np.abs(audio.flatten())

        # Walk backwards to find last non-silent sample
        for i in range(len(abs_audio) - silence_samples, 0, -SAMPLE_RATE):
            window = abs_audio[i:i + silence_samples]
            if np.max(window) > SILENCE_THRESHOLD:
                end_idx = min(i + silence_samples + SAMPLE_RATE, len(abs_audio))
                return audio[:end_idx]

        return audio  # No silence found, return full

    def _to_wav_bytes(self, audio: np.ndarray) -> bytes:
        """Convert numpy audio array to WAV bytes."""
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(2)  # 16-bit = 2 bytes
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(audio.tobytes())
        return buf.getvalue()


# Global instance
audio_capture = AudioCapture()
