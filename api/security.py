"""Access keys, rate limits, size limits and security headers.

Configuration (environment variables, never committed):

    WISHSIM_API_KEYS      "name:sha256hex,name2:sha256hex" (make one: python -m api.keys new <name>)
    WISHSIM_ENV           "production" refuses to start without keys and turns on HSTS
    WISHSIM_RATE_PER_MIN  requests per minute per key (default 30)
    WISHSIM_ALLOWED_HOSTS comma-separated host names (optional, e.g. "wish.example.com")

With no keys configured outside production the API is open (local development).
Only hashes are stored; a key is checked by hashing it and comparing in constant time.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time
from dataclasses import dataclass, field

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

PUBLIC_PATHS = {"/api/health"}
MAX_BODY_BYTES = 16 * 1024          # requests are a few hundred bytes
FAILED_AUTH_PER_MIN = 20            # per client address, slows down key guessing

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
       "form-action 'self'; frame-ancestors 'none'")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def parse_keys(raw: str) -> dict[str, str]:
    """'name:hash,name2:hash2' -> {hash: name}. Raises ValueError on a malformed entry."""
    keys = {}
    for entry in filter(None, (e.strip() for e in raw.split(","))):
        name, sep, digest = entry.partition(":")
        digest = digest.strip().lower()
        if not sep or not name.strip() or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError(f"WISHSIM_API_KEYS: expected name:sha256hex, got {entry[:20]!r}...")
        keys[digest] = name.strip()
    return keys


@dataclass
class SecurityConfig:
    keys: dict[str, str] = field(default_factory=dict)   # sha256 hex -> key name
    production: bool = False
    rate_per_min: int = 30
    allowed_hosts: list[str] = field(default_factory=list)

    @property
    def auth_enabled(self) -> bool:
        return bool(self.keys)

    @classmethod
    def from_env(cls) -> "SecurityConfig":
        cfg = cls(
            keys=parse_keys(os.getenv("WISHSIM_API_KEYS", "")),
            production=os.getenv("WISHSIM_ENV", "").lower() == "production",
            rate_per_min=int(os.getenv("WISHSIM_RATE_PER_MIN", 30)),
            allowed_hosts=[h.strip() for h in os.getenv("WISHSIM_ALLOWED_HOSTS", "").split(",") if h.strip()],
        )
        if cfg.production and not cfg.keys:
            raise RuntimeError("WISHSIM_ENV=production needs WISHSIM_API_KEYS (python -m api.keys new <name>)")
        return cfg

    def identify(self, presented: str | None) -> str | None:
        """The key's name, or None. Checks every stored hash so timing does not leak which matched."""
        if not presented:
            return None
        digest = hash_key(presented)
        found = None
        for stored, name in self.keys.items():
            if hmac.compare_digest(digest, stored):
                found = name
        return found


class RateLimiter:
    """Fixed one-minute windows per bucket, in memory (one process)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.windows: dict[str, tuple[int, int]] = {}

    def allow(self, bucket: str, limit: int) -> bool:
        minute = int(time.time() // 60)
        with self.lock:
            start, count = self.windows.get(bucket, (minute, 0))
            if start != minute:
                start, count = minute, 0
            if count >= limit:
                return False
            self.windows[bucket] = (start, count + 1)
            if len(self.windows) > 10_000:  # forget old buckets
                self.windows = {k: v for k, v in self.windows.items() if v[0] == minute}
            return True


def _presented_key(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("x-api-key")


def _error(status: int, detail: str, **headers) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status, headers=headers)


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, config: SecurityConfig):
        super().__init__(app)
        self.config = config
        self.limiter = RateLimiter()

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if path.startswith("/api/") and path not in PUBLIC_PATHS:
            blocked = self._check(request)
            if blocked is not None:
                return self._headers(blocked, path)
        return self._headers(await call_next(request), path)

    def _check(self, request: Request) -> Response | None:
        length = request.headers.get("content-length")
        if length is not None and (not length.isdigit() or int(length) > MAX_BODY_BYTES):
            return _error(413, "Request body too large.")
        if request.method == "POST" and length is None:
            return _error(411, "Content-Length required.")
        client = request.client.host if request.client else "unknown"
        if self.config.auth_enabled:
            name = self.config.identify(_presented_key(request))
            if name is None:
                if not self.limiter.allow(f"fail:{client}", FAILED_AUTH_PER_MIN):
                    return _error(429, "Too many attempts, wait a minute.", **{"Retry-After": "60"})
                return _error(401, "An access key is required.", **{"WWW-Authenticate": "Bearer"})
            bucket = f"key:{name}"
        else:
            bucket = f"ip:{client}"
        if request.method == "POST" and not self.limiter.allow(bucket, self.config.rate_per_min):
            return _error(429, "Too many simulations this minute, try again shortly.", **{"Retry-After": "60"})
        return None

    def _headers(self, response: Response, path: str) -> Response:
        h = response.headers
        h["X-Content-Type-Options"] = "nosniff"
        h["Referrer-Policy"] = "no-referrer"
        h["X-Frame-Options"] = "DENY"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        if not path.startswith("/api/docs"):  # the dev-only docs page loads its own scripts
            h["Content-Security-Policy"] = CSP
        if path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
        if self.config.production:
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response
