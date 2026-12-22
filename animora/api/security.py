"""Local-only protection. The app has no accounts, so the browser itself is the thing to defend against:
other websites must not be able to read from or write to this server."""
from __future__ import annotations
import json, logging, secrets, threading, time
from collections import defaultdict, deque
from ..config import settings

log = logging.getLogger("animora.http")
JSON_LIMIT, UPLOAD_LIMIT, MODEL_LIMIT = 1_500_000, 26_000_000, 101_000_000
HEADERS = {
    b"content-security-policy": b"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; media-src 'self' blob:; font-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    b"x-content-type-options": b"nosniff", b"x-frame-options": b"DENY", b"referrer-policy": b"no-referrer", b"cross-origin-resource-policy": b"same-origin", b"cross-origin-opener-policy": b"same-origin",
    b"permissions-policy": b"camera=(), geolocation=(), microphone=(self)"}


class Limiter:
    def __init__(self, rules: dict[str, tuple[int, float]]):
        self.rules, self.seen, self.lock = rules, defaultdict(deque), threading.Lock()

    def allow(self, bucket: str) -> bool:
        n, span = self.rules[bucket]
        now = time.monotonic()
        with self.lock:
            q = self.seen[bucket]
            while q and now - q[0] > span:
                q.popleft()
            if len(q) >= n:
                return False
            q.append(now)
            return True


limiter = Limiter({"write": (300, 60), "heavy": (40, 60), "write_story": (12, 60)})


def hosts() -> set[str]:
    return {f"127.0.0.1:{settings.port}", f"localhost:{settings.port}"}


def bucket(path: str) -> str:
    if path.endswith(("/story/generate", "/story/translate", "/plan")):
        return "write_story"
    return "heavy" if path.endswith(("/jobs", "/voice/preview", "/frames", "/story/import")) or "/references/" in path or "/recordings/" in path or path.endswith("/model") or "/try/" in path or "/layers/" in path else "write"


class Guard:
    """ASGI middleware: host check, cross-site check, size limit, rate limit, headers, request id, access log."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        rid, t0, status = secrets.token_hex(6), time.time(), [0]
        scope.setdefault("state", {})["rid"] = rid
        h = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope["headers"]}
        path, method = scope["path"], scope["method"]

        async def out(msg):
            if msg["type"] == "http.response.start":
                status[0] = msg["status"]
                keep = {k.lower() for k, _ in msg["headers"]}
                extra = [(k, v) for k, v in HEADERS.items() if k not in keep] + [(b"x-request-id", rid.encode())]
                if b"cache-control" not in keep:
                    extra.append((b"cache-control", b"no-store" if path.startswith("/api") else b"no-cache"))
                msg = {**msg, "headers": list(msg["headers"]) + extra}
            await send(msg)

        async def refuse(code, text, kind):
            body = json.dumps({"error": text, "code": kind, "request_id": rid}).encode()
            await out({"type": "http.response.start", "status": code, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
            await out({"type": "http.response.body", "body": body})
        try:
            why = self.check(h, path, method)
            if why:
                return await refuse(*why)
            await self.app(scope, receive, out)
        finally:
            if path.startswith("/api") and (status[0] >= 400 or method != "GET"):
                log.info(json.dumps({"id": rid, "method": method, "path": path, "status": status[0], "ms": int((time.time() - t0) * 1000)}))

    @staticmethod
    def check(h, path, method):
        if h.get("host", "") not in hosts():                     # stops DNS rebinding
            return 421, "Open Animora Studio at http://127.0.0.1:%d" % settings.port, "WRONG_HOST"
        origin = h.get("origin")
        if origin is not None and origin not in {f"http://{x}" for x in hosts()} or h.get("sec-fetch-site") in ("cross-site", "same-site") and path.startswith("/api"):
            return 403, "Requests from other websites are not allowed.", "CROSS_SITE"
        if method in ("GET", "HEAD"):
            return None
        if h.get("x-animora") != "1":                            # a plain web form cannot send this header
            return 403, "Requests from other websites are not allowed.", "CROSS_SITE"
        size = h.get("content-length")
        if method != "DELETE" and (size is None or not size.isdigit()):
            return 411, "The request has no size.", "LENGTH_REQUIRED"
        limit = (MODEL_LIMIT if path.endswith("/model") else UPLOAD_LIMIT) if h.get("content-type", "").startswith("multipart/form-data") else JSON_LIMIT
        if size and int(size) > limit:
            return 413, f"That is too large. The limit is {limit // 1_000_000} MB.", "TOO_LARGE"
        if not limiter.allow(bucket(path)):
            return 429, "Too many requests at once. Wait a few seconds and try again.", "RATE_LIMIT"
        return None
