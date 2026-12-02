"""
Speech-to-text, switchable with the environment variable STT_BACKEND:
  local (default)  faster-whisper running on this machine (development; needs ~1 GB RAM)
  groq             Groq's hosted whisper-large-v3 (deployed site: free hosts can't run Whisper)

Same function either way:  transcribe(audio_bytes) -> str

Privacy: audio stays in memory (bytes / io.BytesIO) and is never written to disk by this code.
With groq, the audio is sent to Groq for transcription. Nothing here logs the audio or the transcript.
The transcript is NOT stored here: it goes back to the user to review, and is redacted when submitted.
"""
import io
import os
from functools import lru_cache

import httpx

from backend.nlp.tagger import DOMAIN_TERMS, TOPIC_KEYWORDS

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

# ---------------------------------------------------------------- domain vocabulary prompt
# Whisper treats the prompt as "text that came before this audio" and prefers its spellings,
# so "SQL joins" is heard as SQL, not "esquival". Built from the tagger's TOPIC keywords, so it
# stays in sync when they change. Whisper uses at most ~224 prompt tokens (faster-whisper keeps
# the last 223, Groq allows 224); the opt-in real-Whisper test checks the real token count.
# Question-type phrases ("what is", "explain") are left out: plain English that would waste tokens.
EXTRA_VOCABULARY = DOMAIN_TERMS  # defined once in the tagger (also protected from name redaction)
_ACRONYMS = {"dsa", "dbms", "sql", "oop", "oops", "os", "tcp", "udp", "dns", "http", "acid"}
_SPELLING = {"leetcode": "LeetCode", "osi model": "OSI model", "ip address": "IP address",
             "acid properties": "ACID properties", "hr round": "HR round"}


def _written(term):
    """How the term should appear in the prompt: acronyms in capitals, brand names as spelled,
    and without the "my"/"your" that only exists to help the tagger match ("my project" -> project)."""
    term = term.removeprefix("my ").removeprefix("your ")
    return _SPELLING.get(term, term.upper() if term in _ACRONYMS else term)


def _same_term(term):
    """Key for spotting repeats: case, hyphens and a plural -s don't make a new term
    (arrays = array, object-oriented = object oriented). Acronyms like OS/DBMS are kept as is."""
    key = term.lower().replace("-", " ")
    if key not in _ACRONYMS and len(key) > 4 and key.endswith("s"):
        key = key[:-1]
    return key


def build_vocabulary_prompt():
    terms = EXTRA_VOCABULARY + [_written(k) for keywords in TOPIC_KEYWORDS.values() for k in keywords]
    unique, seen = [], set()
    for t in terms:  # keep the first spelling of each term, drop repeats
        if _same_term(t) not in seen:
            seen.add(_same_term(t))
            unique.append(t)
    return "Placement interview experience. Terms: " + ", ".join(unique) + "."


VOCAB_PROMPT = build_vocabulary_prompt()

# file extension Groq needs for each audio type (it detects the format from the file name)
EXTENSIONS = {
    "audio/webm": "webm", "audio/ogg": "ogg", "audio/wav": "wav", "audio/x-wav": "wav",
    "audio/wave": "wav", "audio/mpeg": "mp3", "audio/mp4": "m4a", "audio/x-m4a": "m4a", "audio/m4a": "m4a",
}


class STTUnavailable(Exception):
    """Transcription is not set up (unknown backend, missing key, model can't load). Server-side problem."""


class AudioUnreadable(ValueError):
    """The audio itself could not be decoded or transcribed. Client-side problem."""


class STTUpstreamError(Exception):
    """The hosted service (Groq) failed or refused the request."""


def transcribe(audio_bytes: bytes, content_type: str = "audio/webm") -> str:
    """Return the spoken text ('' if no speech). content_type is only needed by the groq backend."""
    backend = os.getenv("STT_BACKEND", "local")  # read per call, so tests can switch it
    if backend == "local":
        return _transcribe_local(audio_bytes)
    if backend == "groq":
        return _transcribe_groq(audio_bytes, content_type)
    raise STTUnavailable(f"Unknown STT_BACKEND '{backend}' (use local or groq).")


# ---------------------------------------------------------------- local: faster-whisper

@lru_cache(maxsize=1)
def _get_model():
    """Load Whisper once, on first use (like spaCy in the tagger), so startup stays fast.
    The first call downloads the model (~145 MB for 'base') into the Hugging Face cache."""
    try:
        from faster_whisper import WhisperModel

        size = os.getenv("WHISPER_MODEL", "base")
        # int8 on CPU: smaller and faster, small accuracy cost; no GPU needed
        return WhisperModel(size, device="cpu", compute_type="int8")
    except Exception as exc:
        raise STTUnavailable(f"Could not load the Whisper model: {type(exc).__name__}") from exc


def _transcribe_local(audio_bytes: bytes) -> str:
    model = _get_model()  # STTUnavailable if it can't load (kept separate from audio errors)

    # PyAV: ships FFmpeg's decoders, so no separate FFmpeg install is needed. Imported after the model:
    # on Render neither is installed, and _get_model() already reports that as STTUnavailable (503).
    import av

    try:
        # BytesIO = a file-like object in memory: faster-whisper decodes it with PyAV, no temp file
        segments, _info = model.transcribe(
            io.BytesIO(audio_bytes), language="en", initial_prompt=VOCAB_PROMPT, vad_filter=True
        )
        # segments is a generator: the actual transcription happens while we iterate
        return " ".join(s.text.strip() for s in segments).strip()
    except av.error.FFmpegError as exc:
        # ONLY a decoding failure means the user's audio is bad. Any other exception is our bug
        # (e.g. a library version clash) and must surface as a server error, not blame the user.
        raise AudioUnreadable("Could not read this audio. Is it a supported audio file?") from exc


# ---------------------------------------------------------------- groq: hosted Whisper

def _transcribe_groq(audio_bytes: bytes, content_type: str) -> str:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise STTUnavailable("STT_BACKEND=groq but GROQ_API_KEY is not set.")
    filename = "audio." + EXTENSIONS.get(content_type, "webm")
    try:
        response = httpx.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (filename, audio_bytes, content_type)},  # sent from memory
            data={
                "model": os.getenv("GROQ_STT_MODEL", "whisper-large-v3"),
                "language": "en",
                "prompt": VOCAB_PROMPT,
                "response_format": "json",
            },
            timeout=60,
        )
    except httpx.HTTPError as exc:
        raise STTUpstreamError(f"Could not reach Groq: {type(exc).__name__}") from exc
    if response.status_code == 400:
        raise AudioUnreadable("The transcription service could not read this audio.")
    if response.status_code != 200:
        raise STTUpstreamError(f"Groq returned HTTP {response.status_code}.")
    return response.json().get("text", "").strip()
