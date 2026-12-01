"""
Vocal Emotion Detection — audeering wav2vec2 (MSP-Podcast) + Acoustic Features

╔══════════════════════════════════════════════════════════════════════════════╗
║  Model Selection Reasoning                                                  ║
║                                                                              ║
║  Model: audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim              ║
║    - wav2vec2-large fine-tuned on MSP-Podcast (real-world speech)           ║
║    - Outputs continuous arousal, dominance, valence (V/A/D regression)     ║
║    - Trained on natural spontaneous speech → far better on real audio      ║
║    - V/A/D mapped to Ekman emotions via circumplex prototypes              ║
║    - PyTorch native → GPU acceleration out of the box                       ║
║                                                                              ║
║  Why this over ehcalabres/wav2vec2-lg-xlsr?                                ║
║    - ehcalabres was trained on RAVDESS+TESS (acted speech)                 ║
║    - Acted speech models have strong neutral bias on real-world audio      ║
║    - MSP-Podcast model handles natural prosody much better                 ║
║                                                                              ║
║  Acoustic features (MFCC, pitch, energy, etc.) are extracted separately     ║
║  for explainability metadata — NOT used for classification.                  ║
╚══════════════════════════════════════════════════════════════════════════════╝

Performance:
  - Target: <600ms total per turn
  - Feature extraction: <200ms
  - Inference: <300ms (GPU), <500ms (CPU)
  - Model loaded once at init, never reloaded
"""

import io
import os
import time
import wave
import logging
import tempfile
from typing import Any

import numpy as np
import torch

from multimodal.schemas import ModalityResult

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# EMOTION PROTOTYPES IN VALENCE-AROUSAL SPACE (Russell's Circumplex)
# ═══════════════════════════════════════════════════════════════════════════════

# The audeering model outputs [arousal, dominance, valence] in [0..1].
# We map these to Ekman emotions using nearest-prototype in V/A space.

import math

EMOTION_PROTOTYPES: dict[str, dict[str, float]] = {
    "anger":     {"valence": 0.15, "arousal": 0.80},
    "fear":      {"valence": 0.20, "arousal": 0.75},
    "disgust":   {"valence": 0.20, "arousal": 0.45},
    "sadness":   {"valence": 0.15, "arousal": 0.25},
    "surprise":  {"valence": 0.55, "arousal": 0.75},
    "happiness": {"valence": 0.80, "arousal": 0.65},
    "neutral":   {"valence": 0.50, "arousal": 0.30},
}


def _va_to_ekman(valence: float, arousal: float) -> tuple[str, float, dict[str, float]]:
    """
    Map (valence, arousal) to the nearest Ekman emotion prototype.

    Returns:
        (emotion_label, confidence, emotion_distances)
        confidence is 1 - normalized_distance (higher = closer match)
    """
    distances: dict[str, float] = {}
    for emotion, proto in EMOTION_PROTOTYPES.items():
        dist = math.sqrt(
            (valence - proto["valence"]) ** 2 +
            (arousal - proto["arousal"]) ** 2
        )
        distances[emotion] = dist

    nearest = min(distances, key=distances.get)
    min_dist = distances[nearest]

    # Confidence: inverse of distance, capped at [0.1, 1.0]
    # Max possible distance in [0,1]x[0,1] space is sqrt(2) ≈ 1.414
    confidence = max(0.1, 1.0 - (min_dist / 0.707))  # normalize by half-diagonal

    # Build probability-like scores (inverse distance, softmax-style)
    inv_dists = {k: max(0.001, 1.0 / (v + 0.01)) for k, v in distances.items()}
    total = sum(inv_dists.values())
    probs = {k: round(v / total, 4) for k, v in inv_dists.items()}

    return nearest, confidence, probs


# Valence mapping: emotion → float in [-1, 1]
VALENCE_MAP: dict[str, float] = {
    "happiness": +0.7,
    "neutral":    0.0,
    "surprise":  +0.2,
    "sadness":   -0.6,
    "anger":     -0.7,
    "fear":      -0.8,
    "disgust":   -0.8,
}

# Arousal mapping: emotion → float in [0, 1]
AROUSAL_MAP: dict[str, float] = {
    "anger":     0.9,
    "fear":      0.85,
    "happiness": 0.75,
    "surprise":  0.8,
    "disgust":   0.5,
    "sadness":   0.4,
    "neutral":   0.3,
}

# Duration thresholds
MIN_DURATION_S = 0.5     # Below this → return low-confidence neutral
REC_DURATION_S = 1.5     # Below this → reduce confidence
TARGET_SAMPLE_RATE = 16000  # wav2vec2 expects 16kHz


def _get_valence_arousal(emotion: str) -> tuple[float, float]:
    """Get (valence, arousal) for an Ekman emotion label."""
    return (
        VALENCE_MAP.get(emotion, 0.0),
        AROUSAL_MAP.get(emotion, 0.3),
    )


# ═══════════════════════════════════════════════════════════════════════════════
# AUDIO QUALITY UTILITIES
# ═══════════════════════════════════════════════════════════════════════════════

def _wav_bytes_to_numpy(audio_bytes: bytes) -> tuple[np.ndarray, int]:
    """
    Decode WAV bytes to float32 numpy array + sample rate.
    Returns (waveform, sample_rate).
    """
    buf = io.BytesIO(audio_bytes)
    with wave.open(buf, "rb") as wf:
        sr = wf.getframerate()
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    # Convert to numpy
    if sampwidth == 2:
        dtype = np.int16
    elif sampwidth == 4:
        dtype = np.int32
    else:
        dtype = np.int16

    audio = np.frombuffer(raw, dtype=dtype).astype(np.float32)

    # Mix to mono if stereo
    if n_channels > 1:
        audio = audio.reshape(-1, n_channels).mean(axis=1)

    # Normalize to [-1, 1]
    max_val = np.iinfo(dtype).max
    audio = audio / max_val

    return audio, sr


def _estimate_snr(waveform: np.ndarray) -> float:
    """
    Estimate Signal-to-Noise Ratio in dB.
    Uses top 10% energy as signal, bottom 10% as noise.
    """
    if len(waveform) < 100:
        return 0.0

    frame_size = max(1, len(waveform) // 100)
    energies = []
    for i in range(0, len(waveform) - frame_size, frame_size):
        frame = waveform[i:i + frame_size]
        energies.append(float(np.mean(frame ** 2)))

    energies.sort()
    n = max(1, len(energies) // 10)

    noise_energy = np.mean(energies[:n]) + 1e-10
    signal_energy = np.mean(energies[-n:]) + 1e-10

    snr = 10 * np.log10(signal_energy / noise_energy)
    return float(np.clip(snr, 0.0, 60.0))


def _detect_clipping(waveform: np.ndarray, threshold: float = 0.99) -> float:
    """Return fraction of samples that are clipped (near max amplitude)."""
    if len(waveform) == 0:
        return 0.0
    clipped = np.sum(np.abs(waveform) >= threshold)
    return float(clipped / len(waveform))


def _is_silence(waveform: np.ndarray, threshold: float = 0.01) -> bool:
    """Check if waveform is essentially silence."""
    return float(np.max(np.abs(waveform))) < threshold


def _extract_acoustic_features(waveform: np.ndarray, sr: int) -> dict[str, Any]:
    """
    Extract acoustic features for explainability metadata.
    Uses librosa for MFCC, pitch, energy, spectral centroid, ZCR.
    NOT used for classification — only for metadata.
    """
    features: dict[str, Any] = {}
    try:
        import librosa

        # MFCC (13 coefficients, mean across time)
        mfcc = librosa.feature.mfcc(y=waveform, sr=sr, n_mfcc=13)
        features["mfcc_mean"] = [round(float(x), 3) for x in mfcc.mean(axis=1)]

        # Pitch (F0) — median fundamental frequency
        f0, voiced, _ = librosa.pyin(
            waveform, fmin=50, fmax=500, sr=sr
        )
        valid_f0 = f0[~np.isnan(f0)] if f0 is not None else np.array([])
        features["pitch_mean_hz"] = round(float(np.median(valid_f0)), 1) if len(valid_f0) > 0 else 0.0
        features["pitch_std_hz"] = round(float(np.std(valid_f0)), 1) if len(valid_f0) > 0 else 0.0

        # Energy (RMS)
        rms = librosa.feature.rms(y=waveform)
        features["energy_mean"] = round(float(rms.mean()), 4)
        features["energy_std"] = round(float(rms.std()), 4)

        # Spectral centroid
        sc = librosa.feature.spectral_centroid(y=waveform, sr=sr)
        features["spectral_centroid_mean"] = round(float(sc.mean()), 1)

        # Zero-crossing rate
        zcr = librosa.feature.zero_crossing_rate(waveform)
        features["zcr_mean"] = round(float(zcr.mean()), 4)

    except ImportError:
        logger.debug("librosa not installed — skipping acoustic feature extraction")
    except Exception as e:
        logger.debug(f"Acoustic feature extraction error: {e}")

    return features


# ═══════════════════════════════════════════════════════════════════════════════
# VOCAL EMOTION DETECTOR
# ═══════════════════════════════════════════════════════════════════════════════

class VocalEmotionDetector:
    """
    Vocal emotion detector using audeering wav2vec2 (MSP-Podcast).

    Pipeline:
      1. Decode WAV bytes → float32 waveform
      2. Audio quality checks (SNR, duration, silence, clipping)
      3. Resample to 16kHz if needed
      4. wav2vec2 V/A/D regression → arousal, dominance, valence
      5. Map V/A to Ekman label via circumplex prototypes
      6. Extract acoustic features for metadata

    Singleton: model loaded once, never reloaded.
    GPU auto-selected via CUDA detection.
    """

    _instance = None
    _model = None
    _feature_extractor = None
    _device = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if VocalEmotionDetector._initialized:
            return
        VocalEmotionDetector._initialized = True
        self._setup_device()
        self._load_model()

    # ── Device Setup ─────────────────────────────────────────────────────

    def _setup_device(self):
        """Auto-select CUDA GPU if available, else CPU."""
        if torch.cuda.is_available():
            VocalEmotionDetector._device = torch.device("cuda:0")
            gpu_name = torch.cuda.get_device_name(0)
            logger.info(f"VocalEmotion: GPU selected → {gpu_name}")
        else:
            VocalEmotionDetector._device = torch.device("cpu")
            logger.info("VocalEmotion: No GPU found, using CPU")

    # ── Model Loading ────────────────────────────────────────────────────

    def _load_model(self):
        """Load audeering wav2vec2 emotion model (V/A/D regression)."""
        try:
            from transformers import Wav2Vec2Processor
            from transformers.models.wav2vec2.modeling_wav2vec2 import (
                Wav2Vec2Model,
                Wav2Vec2PreTrainedModel,
            )
            import torch.nn as nn

            # ── Custom model classes (required by audeering architecture) ──
            class RegressionHead(nn.Module):
                """Regression head for V/A/D output."""
                def __init__(self, config):
                    super().__init__()
                    self.dense = nn.Linear(config.hidden_size, config.hidden_size)
                    self.dropout = nn.Dropout(config.final_dropout)
                    self.out_proj = nn.Linear(config.hidden_size, config.num_labels)

                def forward(self, features, **kwargs):
                    x = features
                    x = self.dropout(x)
                    x = self.dense(x)
                    x = torch.tanh(x)
                    x = self.dropout(x)
                    x = self.out_proj(x)
                    return x

            class EmotionModel(Wav2Vec2PreTrainedModel):
                """wav2vec2 + regression head for dimensional emotion."""
                _tied_weights_keys = []
                def __init__(self, config):
                    super().__init__(config)
                    # Compat with newer transformers that expect this as a dict
                    if not hasattr(self, 'all_tied_weights_keys'):
                        self.all_tied_weights_keys = {}
                    self.config = config
                    self.wav2vec2 = Wav2Vec2Model(config)
                    self.classifier = RegressionHead(config)

                def forward(self, input_values):
                    outputs = self.wav2vec2(input_values)
                    hidden_states = outputs[0]
                    hidden_states = torch.mean(hidden_states, dim=1)
                    logits = self.classifier(hidden_states)
                    return hidden_states, logits

            model_name = "audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim"
            logger.info(f"Loading vocal emotion model: {model_name}")
            start = time.perf_counter()

            VocalEmotionDetector._feature_extractor = Wav2Vec2Processor.from_pretrained(
                model_name
            )
            VocalEmotionDetector._model = EmotionModel.from_pretrained(
                model_name
            ).to(self._device).eval()

            # Disable grad for inference
            for param in VocalEmotionDetector._model.parameters():
                param.requires_grad = False

            load_time = time.perf_counter() - start
            logger.info(
                f"Vocal emotion model loaded in {load_time:.2f}s on "
                f"{torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'}"
            )

        except ImportError:
            logger.error("transformers not installed. Run: pip install transformers torch")
            VocalEmotionDetector._model = None
        except Exception as e:
            logger.error(f"Vocal emotion model load error: {e}")
            VocalEmotionDetector._model = None

    # ── Availability ─────────────────────────────────────────────────────

    def is_available(self) -> bool:
        return self._model is not None and self._feature_extractor is not None

    # ── Main Analysis ────────────────────────────────────────────────────

    def analyze(self, audio_bytes: bytes) -> ModalityResult:
        """
        Detect emotion from audio.

        Pipeline:
          1. Decode WAV → float32 waveform
          2. Audio quality checks (SNR, duration, silence, clipping)
          3. Resample to 16kHz if needed
          4. wav2vec2 classification → 8-class softmax
          5. Map to Ekman + V/A
          6. Acoustic feature extraction (metadata)

        Args:
            audio_bytes: WAV audio bytes (any sample rate, mono preferred)

        Returns:
            ModalityResult with source="voice" and metadata
        """
        # ── Guard: not loaded ────────────────────────────────────────
        if not self.is_available():
            return ModalityResult(
                source="voice",
                error="Vocal emotion model not available"
            )

        if not audio_bytes or len(audio_bytes) < 100:
            return ModalityResult(
                source="voice",
                error="No audio provided"
            )

        start = time.perf_counter()

        try:
            # ── Step 1: Decode WAV bytes ─────────────────────────────
            waveform, sr = _wav_bytes_to_numpy(audio_bytes)
            duration_s = len(waveform) / sr

            # ── Step 2: Audio quality checks ─────────────────────────
            # Too short
            if duration_s < MIN_DURATION_S:
                return ModalityResult(
                    source="voice",
                    dominant_emotion="neutral",
                    confidence=0.1,
                    error=f"Audio too short ({duration_s:.1f}s < {MIN_DURATION_S}s)",
                    metadata={"audio_duration": round(duration_s, 2)},
                )

            # Silence
            if _is_silence(waveform):
                return ModalityResult(
                    source="voice",
                    dominant_emotion="neutral",
                    confidence=0.05,
                    error="Audio is silence",
                    metadata={"audio_duration": round(duration_s, 2)},
                )

            # SNR + clipping
            snr = _estimate_snr(waveform)
            clip_ratio = _detect_clipping(waveform)

            if clip_ratio > 0.05:
                logger.warning(f"Audio clipping detected: {clip_ratio:.1%} of samples clipped")

            # Quality penalty
            quality_penalty = 1.0
            if snr < 5:
                quality_penalty *= 0.5
                logger.warning(f"Very low SNR: {snr:.1f}dB")
            elif snr < 10:
                quality_penalty *= 0.75

            if duration_s < REC_DURATION_S:
                quality_penalty *= 0.8

            if clip_ratio > 0.01:
                quality_penalty *= 0.9

            # ── Step 3: Resample to 16kHz ────────────────────────────
            if sr != TARGET_SAMPLE_RATE:
                try:
                    import torchaudio
                    waveform_tensor = torch.tensor(waveform).unsqueeze(0)
                    resampler = torchaudio.transforms.Resample(sr, TARGET_SAMPLE_RATE)
                    waveform_tensor = resampler(waveform_tensor)
                    waveform = waveform_tensor.squeeze(0).numpy()
                    sr = TARGET_SAMPLE_RATE
                except ImportError:
                    # Fallback: simple decimation (less accurate)
                    ratio = sr / TARGET_SAMPLE_RATE
                    indices = np.round(np.arange(0, len(waveform), ratio)).astype(int)
                    indices = indices[indices < len(waveform)]
                    waveform = waveform[indices]
                    sr = TARGET_SAMPLE_RATE

            # ── Step 4: wav2vec2 inference (V/A/D regression) ──────────
            feat_start = time.perf_counter()

            inputs = self._feature_extractor(
                waveform,
                sampling_rate=sr,
                return_tensors="pt",
                padding=True,
            )
            input_values = inputs.input_values.to(self._device)

            feat_ms = (time.perf_counter() - feat_start) * 1000

            infer_start = time.perf_counter()
            with torch.no_grad():
                _hidden, logits = self._model(input_values)
                # Output order: [arousal, dominance, valence]
                raw_values = logits.cpu().numpy()[0]

            infer_ms = (time.perf_counter() - infer_start) * 1000

            raw_arousal  = float(raw_values[0])
            raw_dominance = float(raw_values[1])
            raw_valence  = float(raw_values[2])

            # ── Step 5: Map V/A to Ekman label ────────────────────────
            dominant, proto_conf, emotion_probs = _va_to_ekman(
                raw_valence, raw_arousal
            )

            # ── Step 6: Final confidence = prototype × quality ────────
            confidence = min(1.0, max(0.0, proto_conf * quality_penalty))

            # ── Step 7: Valence / Arousal (mapped to our [-1,1] / [0,1]) ─
            # Use the model's own V/A for richer output, mapped to our scale
            # Clamp: audeering model can output slightly outside [0,1]
            valence_mapped = max(-1.0, min(1.0, (raw_valence * 2.0) - 1.0))  # [0,1] → [-1,1]
            arousal_mapped = max(0.0, min(1.0, raw_arousal))                  # clamp to [0,1]

            # ── Step 8: Acoustic features (metadata) ────────────────
            acoustic = _extract_acoustic_features(waveform, sr)

            total_ms = (time.perf_counter() - start) * 1000

            logger.info(
                f"Voice: {dominant} (conf={confidence:.3f}, "
                f"V={raw_valence:.2f} A={raw_arousal:.2f} D={raw_dominance:.2f}, "
                f"snr={snr:.1f}dB, dur={duration_s:.1f}s) "
                f"feat={feat_ms:.0f}ms infer={infer_ms:.0f}ms total={total_ms:.0f}ms"
            )

            return ModalityResult(
                source="voice",
                dominant_emotion=dominant,
                emotion_probabilities=emotion_probs,
                valence=round(valence_mapped, 3),
                arousal=round(arousal_mapped, 3),
                confidence=confidence,
                metadata={
                    "audio_duration": round(duration_s, 2),
                    "snr_estimate": round(snr, 1),
                    "clip_ratio": round(clip_ratio, 4),
                    "quality_penalty": round(quality_penalty, 2),
                    "raw_vad": {
                        "valence": round(raw_valence, 4),
                        "arousal": round(raw_arousal, 4),
                        "dominance": round(raw_dominance, 4),
                    },
                    "feature_summary": acoustic if acoustic else None,
                    "feature_extract_ms": round(feat_ms, 1),
                    "inference_ms": round(infer_ms, 1),
                    "total_ms": round(total_ms, 1),
                    "device": str(self._device),
                },
            )

        except Exception as e:
            logger.error(f"Vocal emotion error: {e}", exc_info=True)
            return ModalityResult(
                source="voice",
                error=str(e)
            )


# ═══════════════════════════════════════════════════════════════════════════════
# GLOBAL INSTANCE
# ═══════════════════════════════════════════════════════════════════════════════

vocal_emotion_detector = VocalEmotionDetector()
