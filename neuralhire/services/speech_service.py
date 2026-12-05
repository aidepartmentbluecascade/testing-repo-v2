"""
NeuralHire — Speech Service
ElevenLabs-only STT/TTS for interview sessions.
"""
from __future__ import annotations

from io import BytesIO
import requests

from ..config import settings


def _require_elevenlabs_key() -> str:
    key = (settings.elevenlabs_api_key or "").strip()
    if not key:
        raise ValueError("ELEVENLABS_API_KEY is missing.")
    return key


def transcribe_audio_bytes(audio_bytes: bytes, filename: str = "audio.webm") -> str:
    api_key = _require_elevenlabs_key()
    url = "https://api.elevenlabs.io/v1/speech-to-text"
    headers = {"xi-api-key": api_key}
    files = {"file": (filename, BytesIO(audio_bytes), "audio/webm")}
    data = {"model_id": settings.stt_model}
    resp = requests.post(url, headers=headers, files=files, data=data, timeout=60)
    if resp.status_code >= 400:
        raise ValueError(f"ElevenLabs STT failed: {resp.status_code} {resp.text[:300]}")
    payload = resp.json()
    return (payload.get("text") or payload.get("transcript") or "").strip()


def synthesize_speech_bytes(text: str) -> bytes:
    api_key = _require_elevenlabs_key()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{settings.elevenlabs_voice_id}/stream"
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": text,
        "model_id": settings.tts_model,
        "voice_settings": {
            "stability": 0.4,
            "similarity_boost": 0.8,
            "style": 0.2,
            "use_speaker_boost": True,
        },
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    if resp.status_code >= 400:
        raise ValueError(f"ElevenLabs TTS failed: {resp.status_code} {resp.text[:300]}")
    return resp.content
