"""
Facial Emotion Detection — PyTorch ViT + MTCNN

╔══════════════════════════════════════════════════════════════════════════════╗
║  Model Selection Reasoning                                                  ║
║                                                                              ║
║  Face Detection:  MTCNN (facenet-pytorch)                                    ║
║    - Fast multi-stage detector, outputs bounding boxes + confidence          ║
║    - Already installed as dependency                                         ║
║                                                                              ║
║  Emotion Classification:  ViT (trpakov/vit-face-expression)                 ║
║    - Vision Transformer fine-tuned on FER2013                                ║
║    - 7-class output (angry, disgust, fear, happy, neutral, sad, surprise)    ║
║    - Better accuracy than CNN-based FER on occluded/rotated faces            ║
║    - Native PyTorch — GPU acceleration out of the box                       ║
║    - ~100ms inference on GPU, ~300ms on CPU                                  ║
║                                                                              ║
║  Why not FER library?                                                        ║
║    - Requires TensorFlow, which has no Python 3.14 build                     ║
║                                                                              ║
║  Why not DeepFace?                                                           ║
║    - Heavy (~2GB models), slower, also TF-dependent                         ║
║                                                                              ║
║  Why not Cloud API?                                                          ║
║    - Adds network latency, privacy concerns with facial data                ║
╚══════════════════════════════════════════════════════════════════════════════╝

Performance:
  - Target: <500ms per frame on GPU
  - Typical: ~150ms GPU, ~400ms CPU
  - Model loaded once, never reloaded
"""

import time
import logging
from typing import Any

import numpy as np
import torch

from multimodal.schemas import ModalityResult, EKMAN_EMOTIONS

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURABLE EMOTION MAPPINGS
# ═══════════════════════════════════════════════════════════════════════════════

# ViT model output labels → our Ekman labels
VIT_TO_EKMAN: dict[str, str] = {
    "angry":    "anger",
    "disgust":  "disgust",
    "fear":     "fear",
    "happy":    "happiness",
    "neutral":  "neutral",
    "sad":      "sadness",
    "surprise": "surprise",
}

# Valence mapping: emotion → float in [-1, 1]
VALENCE_MAP: dict[str, float] = {
    "happiness": +0.8,
    "neutral":    0.0,
    "surprise":  +0.2,
    "sadness":   -0.7,
    "anger":     -0.6,
    "fear":      -0.8,
    "disgust":   -0.8,
}

# Arousal mapping: emotion → float in [0, 1]
AROUSAL_MAP: dict[str, float] = {
    "anger":     0.9,
    "fear":      0.85,
    "happiness": 0.7,
    "surprise":  0.8,
    "disgust":   0.5,
    "sadness":   0.4,
    "neutral":   0.3,
}


def _get_valence_arousal(emotion: str) -> tuple[float, float]:
    """Get (valence, arousal) for an Ekman emotion label."""
    return (
        VALENCE_MAP.get(emotion, 0.0),
        AROUSAL_MAP.get(emotion, 0.3),
    )


# ═══════════════════════════════════════════════════════════════════════════════
# BLURRINESS DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

def _laplacian_variance(gray_frame: np.ndarray) -> float:
    """
    Compute Laplacian variance as a sharpness metric.
    Low values (<100) indicate a blurry image.
    """
    try:
        import cv2
        lap = cv2.Laplacian(gray_frame, cv2.CV_64F)
        return float(lap.var())
    except Exception:
        return 999.0  # Assume sharp if we can't compute


# ═══════════════════════════════════════════════════════════════════════════════
# FACIAL EMOTION DETECTOR
# ═══════════════════════════════════════════════════════════════════════════════

class FaceEmotionDetector:
    """
    Facial emotion detector using MTCNN + ViT.

    - MTCNN: face detection → bounding box + detection confidence
    - ViT: emotion classification → 7 Ekman emotions with softmax probs

    Singleton pattern: models loaded once, reused across all turns.
    GPU automatically selected if CUDA is available.
    """

    _instance = None
    _mtcnn = None
    _vit_model = None
    _vit_processor = None
    _device = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if FaceEmotionDetector._initialized:
            return
        FaceEmotionDetector._initialized = True
        self._setup_device()
        self._load_models()

    # ── Device Setup ─────────────────────────────────────────────────────

    def _setup_device(self):
        """Auto-select CUDA GPU if available, else CPU."""
        if torch.cuda.is_available():
            FaceEmotionDetector._device = torch.device("cuda:0")
            gpu_name = torch.cuda.get_device_name(0)
            logger.info(f"FaceEmotion: GPU selected → {gpu_name}")
        else:
            FaceEmotionDetector._device = torch.device("cpu")
            logger.info("FaceEmotion: No GPU found, using CPU")

    # ── Model Loading ────────────────────────────────────────────────────

    def _load_models(self):
        """Load MTCNN (face detect) and ViT (emotion classify) once."""
        self._load_mtcnn()
        self._load_vit()

    def _load_mtcnn(self):
        try:
            from facenet_pytorch import MTCNN

            logger.info("Loading MTCNN face detector...")
            start = time.perf_counter()

            FaceEmotionDetector._mtcnn = MTCNN(
                keep_all=True,           # Detect all faces
                device=self._device,
                select_largest=False,    # We'll select largest manually
                post_process=False,      # Return raw tensors
            )

            logger.info(f"MTCNN loaded in {time.perf_counter() - start:.2f}s")

        except ImportError:
            logger.error("facenet-pytorch not installed. Run: pip install facenet-pytorch")
        except Exception as e:
            logger.error(f"MTCNN load error: {e}")

    def _load_vit(self):
        try:
            from transformers import AutoImageProcessor, AutoModelForImageClassification

            model_name = "trpakov/vit-face-expression"
            logger.info(f"Loading ViT emotion model: {model_name}")
            start = time.perf_counter()

            FaceEmotionDetector._vit_processor = AutoImageProcessor.from_pretrained(model_name)
            FaceEmotionDetector._vit_model = AutoModelForImageClassification.from_pretrained(
                model_name
            ).to(self._device).eval()

            # Disable gradient computation globally for inference
            for param in FaceEmotionDetector._vit_model.parameters():
                param.requires_grad = False

            logger.info(f"ViT emotion model loaded in {time.perf_counter() - start:.2f}s")

        except ImportError:
            logger.error("transformers not installed. Run: pip install transformers")
        except Exception as e:
            logger.error(f"ViT load error: {e}")

    # ── Availability ─────────────────────────────────────────────────────

    def is_available(self) -> bool:
        return (
            self._mtcnn is not None
            and self._vit_model is not None
            and self._vit_processor is not None
        )

    # ── Main Analysis ────────────────────────────────────────────────────

    def analyze(self, frame: np.ndarray) -> ModalityResult:
        """
        Detect emotions from a face in a BGR frame.

        Pipeline:
          1. MTCNN face detection → bounding boxes + detection confidences
          2. Select primary face (largest bounding box)
          3. Crop + preprocess face region
          4. ViT emotion classification → softmax probabilities
          5. Map to standardized output with V/A

        Args:
            frame: BGR numpy array from OpenCV (H, W, 3)

        Returns:
            ModalityResult with source="face", including metadata
        """
        # ── Guard: module not loaded ─────────────────────────────────
        if not self.is_available():
            return ModalityResult(
                source="face",
                error="Face emotion models not available (MTCNN or ViT failed to load)"
            )

        # ── Guard: no frame ──────────────────────────────────────────
        if frame is None:
            return ModalityResult(
                source="face",
                error="No frame provided"
            )

        start = time.perf_counter()

        try:
            import cv2
            from PIL import Image

            # ── Step 1: Convert BGR → RGB ────────────────────────────
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_image = Image.fromarray(rgb_frame)

            # ── Step 2: Detect faces ─────────────────────────────────
            boxes, probs = self._mtcnn.detect(pil_image)

            if boxes is None or len(boxes) == 0:
                return ModalityResult(
                    source="face",
                    dominant_emotion="neutral",
                    confidence=0.0,
                    error="No face detected in frame"
                )

            # ── Step 3: Select primary face (largest bbox area) ──────
            areas = [(b[2] - b[0]) * (b[3] - b[1]) for b in boxes]
            primary_idx = int(np.argmax(areas))
            bbox = boxes[primary_idx]
            detection_conf = float(probs[primary_idx]) if probs is not None else 1.0

            # Clamp bbox to frame bounds
            h, w = frame.shape[:2]
            x1 = max(0, int(bbox[0]))
            y1 = max(0, int(bbox[1]))
            x2 = min(w, int(bbox[2]))
            y2 = min(h, int(bbox[3]))

            if x2 - x1 < 10 or y2 - y1 < 10:
                return ModalityResult(
                    source="face",
                    dominant_emotion="neutral",
                    confidence=0.0,
                    error="Detected face too small"
                )

            # ── Step 4: Crop face region ─────────────────────────────
            face_crop = rgb_frame[y1:y2, x1:x2]

            # ── Step 5: Check blurriness ─────────────────────────────
            gray_crop = cv2.cvtColor(face_crop, cv2.COLOR_RGB2GRAY)
            sharpness = _laplacian_variance(gray_crop)
            blur_penalty = 1.0
            if sharpness < 50:
                blur_penalty = 0.5
                logger.warning(f"Blurry face detected (sharpness={sharpness:.0f})")
            elif sharpness < 100:
                blur_penalty = 0.75

            # ── Step 6: ViT emotion classification ───────────────────
            face_pil = Image.fromarray(face_crop)
            inputs = self._vit_processor(images=face_pil, return_tensors="pt")
            inputs = {k: v.to(self._device) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = self._vit_model(**inputs)
                logits = outputs.logits
                probs_tensor = torch.nn.functional.softmax(logits, dim=-1)
                probs_np = probs_tensor.cpu().numpy()[0]

            # ── Step 7: Map to Ekman labels ──────────────────────────
            id2label = self._vit_model.config.id2label
            emotion_probs: dict[str, float] = {}

            for idx, prob in enumerate(probs_np):
                raw_label = id2label[idx].lower()
                ekman_label = VIT_TO_EKMAN.get(raw_label, raw_label)
                emotion_probs[ekman_label] = float(prob)

            # ── Step 8: Dominant emotion + confidence ────────────────
            dominant = max(emotion_probs, key=emotion_probs.get)
            softmax_conf = emotion_probs[dominant]

            # Final confidence = softmax × detection confidence × blur penalty
            confidence = min(1.0, softmax_conf * detection_conf * blur_penalty)

            # ── Step 9: Valence / Arousal ────────────────────────────
            valence, arousal = _get_valence_arousal(dominant)

            latency = (time.perf_counter() - start) * 1000

            logger.info(
                f"Face: {dominant} (conf={confidence:.3f}, "
                f"detect={detection_conf:.2f}, blur={blur_penalty}, "
                f"sharp={sharpness:.0f}) latency={latency:.0f}ms"
            )

            return ModalityResult(
                source="face",
                dominant_emotion=dominant,
                emotion_probabilities=emotion_probs,
                valence=valence,
                arousal=arousal,
                confidence=confidence,
                metadata={
                    "face_bbox": [x1, y1, x2, y2],
                    "detection_confidence": detection_conf,
                    "sharpness": round(sharpness, 1),
                    "blur_penalty": blur_penalty,
                    "faces_detected": len(boxes),
                    "raw_softmax": {k: round(v, 4) for k, v in emotion_probs.items()},
                    "device": str(self._device),
                    "latency_ms": round(latency, 1),
                },
            )

        except Exception as e:
            logger.error(f"Face emotion error: {e}", exc_info=True)
            return ModalityResult(
                source="face",
                error=str(e)
            )


# ═══════════════════════════════════════════════════════════════════════════════
# GLOBAL INSTANCE
# ═══════════════════════════════════════════════════════════════════════════════

face_emotion_detector = FaceEmotionDetector()
