"""
Protects the server's memory (Render free: 512 MB). FastAPI reads the whole request body into memory
BEFORE the login check and before our own size checks, so without this anyone, even not logged in,
could crash the site with one huge upload. This middleware counts the bytes WHILE they arrive.
"""
from starlette.responses import JSONResponse

MB = 1024 * 1024
AUDIO_PATH = "/api/transcribe"
MAX_AUDIO = 25 * MB
MAX_OTHER = 1 * MB  # a 10,000-character experience is far below this
MAX_AUDIO_AT_ONCE = 2


class BodyLimitMiddleware:
    def __init__(self, app):
        self.app = app
        self.audio_now = 0  # safe without a lock: the event loop runs this code in one thread

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            return await self.app(scope, receive, send)

        is_audio = scope["path"].rstrip("/") == AUDIO_PATH
        if not is_audio:
            return await self._limited(MAX_OTHER, scope, receive, send)

        if self.audio_now >= MAX_AUDIO_AT_ONCE:
            busy = JSONResponse({"detail": "Other recordings are being transcribed. Try again in a moment."}, 503)
            return await busy(scope, receive, send)
        self.audio_now += 1
        try:
            await self._limited(MAX_AUDIO, scope, receive, send)
        finally:
            self.audio_now -= 1

    async def _limited(self, limit, scope, receive, send):
        too_large = JSONResponse({"detail": f"Request is too large (max {limit // MB} MB)."}, 413)

        declared = dict(scope["headers"]).get(b"content-length", b"0")
        if declared.isdigit() and int(declared) > limit:
            return await too_large(scope, receive, send)  # refused without reading anything

        # The declared size can be missing (chunked upload), so count what really arrives.
        total, over, started = 0, False, False

        async def counting_receive():
            nonlocal total, over
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > limit:
                    over = True
                    return {"type": "http.disconnect"}  # the app stops reading
            return message

        async def guarded_send(message):
            nonlocal started
            if over and not started:
                return  # we answer 413 ourselves below
            started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            if not over:
                raise
        if over and not started:
            await too_large(scope, receive, send)
