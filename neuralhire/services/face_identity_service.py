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
import tempfile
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


def _write_temp_image(img, suffix: str = ".jpg") -> str | None:
    """Write BGR numpy image to a temp JPEG for DeepFace reliability."""
    import cv2

    if img is None:
        return None
    try:
        fd, path = tempfile.mkstemp(suffix=suffix, prefix="nh_face_")
        os.close(fd)
        ok = cv2.imwrite(path, img)
        if not ok:
            try:
                os.unlink(path)
            except OSError:
                pass
            return None
        return path
    except Exception:
        return None


def _resolve_enrolled_image(enrolled_photo_path: str | None, photo_base64: str | None):
    """
    Prefer disk path; if missing (common on Render ephemeral disk),
    fall back to photo_base64 stored in Mongo.
    Returns (bgr_image_or_None, cleanup_temp_path_or_None)
    """
    import cv2

    if enrolled_photo_path and os.path.isfile(enrolled_photo_path):
        img = cv2.imread(enrolled_photo_path)
        if img is not None:
            return img, None

    if photo_base64:
        img = _decode_frame_b64(photo_base64)
        if img is not None:
            return img, None

    return None, None


def match_live_frame_to_photo(
    enrolled_photo_path: str | None,
    frame_b64: str,
    photo_base64: str | None = None,
) -> dict[str, Any] | None:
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
    enrolled_img, _ = _resolve_enrolled_image(enrolled_photo_path, photo_base64)
    if enrolled_img is None:
        print("[WARN] face identity: enrolled photo missing on disk and no photo_base64")
        return None

    live = _decode_frame_b64(frame_b64)
    if live is None:
        return None

    enrolled_tmp = None
    live_tmp = None
    try:
        from deepface import DeepFace

        # DeepFace is more reliable with file paths than mixed numpy/path inputs.
        enrolled_tmp = _write_temp_image(enrolled_img)
        live_tmp = _write_temp_image(live)
        if not enrolled_tmp or not live_tmp:
            return None

        result = DeepFace.verify(
            img1_path=enrolled_tmp,
            img2_path=live_tmp,
            model_name=FACE_MODEL,
            detector_backend=DETECTOR,
            enforce_detection=False,
            align=True,
        )
        distance = float(result.get("distance", 1.0))
        threshold = float(result.get("threshold", 0.593)) or 0.593
        verified = bool(result.get("verified", False))

        # Softer mapping so same-person / hard angles don't collapse to 0%.
        # distance 0 → 100%; distance == threshold → ~55%; 2x threshold → ~0%.
        denom = max(threshold * 2.0, 1e-6)
        match_pct = int(round(max(0.0, min(100.0, (1.0 - (distance / denom)) * 100.0))))
        if verified and match_pct < 60:
            match_pct = max(match_pct, 60)

        return {
            "verified": verified or match_pct >= 70,
            "match_pct": match_pct,
            "distance": distance,
            "threshold": threshold,
            "model": FACE_MODEL,
        }
    except Exception as e:
        print(f"[WARN] face identity match failed: {e}")
        return None
    finally:
        for p in (enrolled_tmp, live_tmp):
            if p and os.path.isfile(p):
                try:
                    os.unlink(p)
                except OSError:
                    pass
