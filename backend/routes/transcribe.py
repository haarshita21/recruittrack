"""
POST /api/transcribe: turn a recorded clip into text for the user to review.

The audio is sent as the RAW request body (Content-Type: audio/webm, audio/wav, ...), not as a
multipart form. Reason: multipart uploads (UploadFile) are spooled to a temporary file on disk once
they pass 1 MB, and audio must never be saved to disk. A raw body stays in memory.

Nothing is stored here. The flow is:
  1. POST /api/transcribe            -> {"transcript": "..."}  (user reads and edits it)
  2. POST /api/experiences           with experience_text = edited transcript, input_mode = "audio"
     -> the same redaction, NLP tagging and two-database submit as typed text.
"""
from fastapi import APIRouter, Body, Depends, Header, HTTPException

from backend.services import stt
from backend.services.auth_stub import require_role

router = APIRouter(prefix="/api/transcribe", tags=["voice"])

ALLOWED_TYPES = set(stt.EXTENSIONS)  # audio/webm, audio/ogg, audio/wav, audio/mpeg, audio/mp4, ...
MAX_AUDIO_BYTES = 25 * 1024 * 1024   # 25 MB, Groq's upload limit; roughly 25+ minutes of compressed speech


@router.post("")
def transcribe_audio(
    audio: bytes = Body(..., media_type="audio/webm"),
    content_type: str = Header(...),
    user=Depends(require_role("alumni", "admin")),
):
    mime = content_type.split(";")[0].strip().lower()  # "audio/webm;codecs=opus" -> "audio/webm"
    if mime not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail=f"Send audio ({', '.join(sorted(ALLOWED_TYPES))}).")
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio is too large (max 25 MB).")

    try:
        transcript = stt.transcribe(audio, content_type=mime)
    except stt.AudioUnreadable as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except stt.STTUnavailable:
        raise HTTPException(status_code=503, detail="Transcription is not available right now.")
    except stt.STTUpstreamError:
        raise HTTPException(status_code=502, detail="The transcription service failed. Try again.")

    if not transcript:
        raise HTTPException(status_code=400, detail="No speech was detected in the audio.")
    # input_mode tells the client what to send with POST /api/experiences
    return {"transcript": transcript, "input_mode": "audio"}
