"""
NeuralHire — Face Identity Match
Compares the apply-form enrolled photo with live interview webcam frames.

Model choice: DeepFace + SFace
- Same DeepFace stack already used for FER emotion analysis
- SFace is a lightweight face-recognition model (good speed / accuracy tradeoff)
- DeepFace.verify() returns distance + threshold → easy match %
"""
from __future__ import annotations

import base64
import os
from typing import Any


FACE_MODEL = "SFace"
DETECTOR = "opencv"


def _decode_frame_b64(frame_b64: str):
    import cv2
    import numpy as np

    raw = frame_b64
    if "," in raw:
        raw = raw.split(",", 1)[1]
    arr = np.frombuffer(base64.b64decode(raw), dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return frame


def match_live_frame_to_photo(enrolled_photo_path: str, frame_b64: str) -> dict[str, Any] | None:
    """
    Returns:
      {
        "verified": bool,
        "match_pct": 0-100,
        "distance": float,
        "threshold": float,
        "model": "SFace",
      }
    """
    if not enrolled_photo_path or not os.path.isfile(enrolled_photo_path):
        return None
    try:
        from deepface import DeepFace

        live = _decode_frame_b64(frame_b64)
        if live is None:
            return None

        result = DeepFace.verify(
            img1_path=enrolled_photo_path,
            img2_path=live,
            model_name=FACE_MODEL,
            detector_backend=DETECTOR,
            enforce_detection=False,
        )
        distance = float(result.get("distance", 1.0))
        threshold = float(result.get("threshold", 0.593)) or 0.593
        verified = bool(result.get("verified", False))

        # Convert distance to an easy-to-read 0-100 match score.
        # distance <= 0 → 100%, distance >= threshold → ~0-33%, above threshold falls off.
        match_pct = int(round(max(0.0, min(100.0, (1.0 - (distance / (threshold * 1.25))) * 100.0))))

        return {
            "verified": verified,
            "match_pct": match_pct,
            "distance": distance,
            "threshold": threshold,
            "model": FACE_MODEL,
        }
    except Exception as e:
        print(f"[WARN] face identity match failed: {e}")
        return None
