"""
Video Capture — Webcam frame grabber

Uses OpenCV to capture a single frame from the default camera.
Returns a BGR numpy array suitable for facial emotion detection.
"""

import logging
import numpy as np

logger = logging.getLogger(__name__)


class VideoCapture:
    """Captures a single frame from the default webcam."""

    def __init__(self):
        self._cv2 = None
        try:
            import cv2
            self._cv2 = cv2
            logger.info("VideoCapture ready (OpenCV)")
        except ImportError:
            logger.warning("opencv-python not installed. Run: pip install opencv-python")

    def is_available(self) -> bool:
        return self._cv2 is not None

    def capture_frame(self) -> np.ndarray | None:
        """
        Capture a single frame from the default camera.
        Returns BGR numpy array or None if camera unavailable.
        """
        if not self.is_available():
            logger.error("VideoCapture not available (opencv not installed)")
            return None

        cap = self._cv2.VideoCapture(0)
        if not cap.isOpened():
            logger.error("Could not open camera")
            return None

        try:
            # Warm up camera (first frames are often dark)
            for _ in range(5):
                cap.read()

            ret, frame = cap.read()
            if not ret or frame is None:
                logger.error("Failed to capture frame")
                return None

            logger.info(f"Captured frame: {frame.shape}")
            return frame

        finally:
            cap.release()

    def capture_frame_from_bytes(self, image_bytes: bytes) -> np.ndarray | None:
        """
        Decode an image from bytes (for API uploads).
        Returns BGR numpy array.
        """
        if not self.is_available():
            return None

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        frame = self._cv2.imdecode(arr, self._cv2.IMREAD_COLOR)

        if frame is None:
            logger.error("Failed to decode image bytes")
            return None

        logger.info(f"Decoded frame: {frame.shape}")
        return frame


# Global instance
video_capture = VideoCapture()
