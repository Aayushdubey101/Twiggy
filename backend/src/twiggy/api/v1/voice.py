"""Voice ordering API backed by Sarvam AI (STT & TTS)."""

import logging
from typing import Any

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from twiggy.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["voice"])


class SpeakRequest(BaseModel):
    """Text-to-speech payload for Sarvam AI Bulbul TTS."""

    text: str = Field(min_length=1, max_length=2500)
    language_code: str | None = Field(default=None, min_length=2, max_length=12)


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    language_code: str | None = Form(default=None),
) -> dict[str, Any]:
    """Transcribe spoken audio to text using Sarvam AI speech-to-text API."""
    settings = get_settings()
    if not settings.sarvam_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SARVAM_API_KEY is not configured. Using browser voice fallback.",
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio upload.")
    if len(audio_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio file exceeds 5 MB limit.")

    url = f"{settings.sarvam_base_url.rstrip('/')}/speech-to-text"
    headers = {"api-subscription-key": settings.sarvam_api_key.strip()}
    files = {
        "file": (
            file.filename or "recording.webm",
            audio_bytes,
            file.content_type or "audio/webm",
        )
    }
    data = {
        "model": settings.sarvam_stt_model,
        "language_code": language_code or settings.sarvam_stt_language_code,
        "mode": settings.sarvam_stt_mode,
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers=headers, files=files, data=data)
        if resp.status_code >= 400:
            logger.warning("Sarvam STT error %s: %s", resp.status_code, resp.text[:250])
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Sarvam STT failed ({resp.status_code}).",
            )
        payload = resp.json()
        return {
            "transcript": str(payload.get("transcript", "")).strip(),
            "language_code": payload.get("language_code"),
            "provider": "sarvam",
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Sarvam STT request failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to reach Sarvam AI speech-to-text service.",
        ) from None


@router.post("/speak")
async def synthesize_speech(payload: SpeakRequest) -> dict[str, Any]:
    """Convert assistant text into spoken audio using Sarvam AI TTS."""
    settings = get_settings()
    if not settings.sarvam_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SARVAM_API_KEY is not configured. Using browser speech fallback.",
        )

    url = f"{settings.sarvam_base_url.rstrip('/')}/text-to-speech"
    headers = {
        "api-subscription-key": settings.sarvam_api_key.strip(),
        "Content-Type": "application/json",
    }
    body = {
        "text": payload.text,
        "target_language_code": payload.language_code or settings.sarvam_tts_language_code,
        "speaker": settings.sarvam_tts_voice,
        "model": settings.sarvam_tts_model,
        "pace": settings.sarvam_tts_pace,
        "speech_sample_rate": settings.sarvam_tts_sample_rate,
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers=headers, json=body)
        if resp.status_code >= 400:
            logger.warning("Sarvam TTS error %s: %s", resp.status_code, resp.text[:250])
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Sarvam TTS failed ({resp.status_code}).",
            )
        data = resp.json()
        audios = data.get("audios") or []
        if not audios:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Sarvam TTS returned no audio.",
            )
        return {
            "audio_base64": audios[0],
            "mime_type": "audio/wav",
            "provider": "sarvam",
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Sarvam TTS request failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to reach Sarvam AI text-to-speech service.",
        ) from None
