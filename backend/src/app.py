"""The HTTP side: accept a sentence, report on its film, hand over the file."""

import asyncio
import contextlib
import hmac
import logging
import os
import re
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, ValidationError

from .jobs import MAX_QUEUE, Studio
from .lockdown import hide_from_children

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

MAX_BODY = 4096
MAX_PROMPT = 300
# (films, seconds). A repeat of a finished sentence is free and never counted.
LIMITS = [(5, 10 * 60), (10, 24 * 3600)]
# These words need a dark ground: a white moon on white paper is no moon at all.
NIGHT = re.compile(r"\b(white|night|moon|stars|starry|space|galaxy|(black|dark) (background|sky))\b", re.I)


class Ask(BaseModel):
    prompt: str = Field(max_length=MAX_PROMPT)
    ground: str = Field("day", pattern="^(day|night)$")
    previous: str | None = Field(None, max_length=32, alias="from")


class Limiter:
    def __init__(self, limits=LIMITS):
        self.limits = limits
        self.seen: dict[str, deque[float]] = defaultdict(deque)

    def wait(self, who: str) -> int:
        """Seconds until this visitor may ask again. Zero counts the request."""
        now, longest = time.time(), max(w for _, w in self.limits)
        for name in [n for n, times in self.seen.items() if times[-1] < now - longest]:
            del self.seen[name]
        times = self.seen[who]
        while times and times[0] < now - longest:
            times.popleft()
        for count, window in self.limits:
            recent = [t for t in times if t > now - window]
            if len(recent) >= count:
                return int(recent[-count] + window - now) + 1
        times.append(now)
        return 0


def visitor(request: Request) -> str:
    """Who is asking. Only our own proxy, which knows PROXY_SECRET, may speak for someone else."""
    secret, sent = os.getenv("PROXY_SECRET", ""), request.headers.get("x-proxy-secret", "")
    if secret and hmac.compare_digest(secret.encode(), sent.encode()):
        return request.headers.get("x-visitor-ip", "proxy")[:64]
    # The host's proxy adds the real address last. Earlier entries are whatever the caller typed.
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return (forwarded or (request.client.host if request.client else "unknown"))[:64]


def problem(status: int, code: str, message: str, retry_after: int = 0) -> JSONResponse:
    headers = {"Retry-After": str(retry_after)} if retry_after else None
    return JSONResponse({"error": {"code": code, "message": message, "retryAfter": retry_after}}, status, headers)


def create_app(studio: Studio | None = None, limits=LIMITS) -> FastAPI:
    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        hide_from_children()
        app.state.studio = studio or Studio()
        worker = asyncio.create_task(app.state.studio.run())
        yield
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)

    app = FastAPI(title="Prompt2Frame", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    limiter = Limiter(limits)
    # The site calls through its own proxy, so no browser origin is allowed unless one is named.
    if origins := [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip() not in ("", "*")]:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = "default-src 'none'"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/")
    @app.get("/health")
    async def health():
        s = app.state.studio
        return {
            "ok": bool(s.walls and s.walls.get("seccomp") and os.getenv("GROQ_API_KEY")),
            "key": bool(os.getenv("GROQ_API_KEY")),
            "walls": s.walls,
            "waiting": len(s.waiting) + (s.current is not None),
            "callsLeftToday": s.writer.calls_left,
        }

    @app.post("/jobs")
    async def ask(request: Request):
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_BODY:
                return problem(413, "too_long", "That is too long.")
        try:
            wanted = Ask.model_validate_json(body)
        except ValidationError:
            return problem(422, "invalid", f"Write one sentence, up to {MAX_PROMPT} characters.")
        prompt = " ".join("".join(c if c.isprintable() else " " for c in wanted.prompt).split())
        if len(prompt) < 3:
            return problem(422, "invalid", "Write a sentence first.")

        s: Studio = app.state.studio
        ground = "night" if NIGHT.search(prompt) else wanted.ground
        previous = s.jobs.get(wanted.previous or "")
        previous = previous if previous and previous.state == "done" else None
        key = s.key(prompt, ground, previous)
        if job := s.find(key):
            return JSONResponse(job.view(ahead=s.ahead(job)), 200)
        if len(s.waiting) >= MAX_QUEUE:
            return problem(503, "full", "The queue is full. Try again in a minute.", 60)
        if wait := limiter.wait(visitor(request)):
            return problem(429, "rate_limited", "That is a lot of films. Take a short break.", wait)
        job = s.add(prompt, ground, previous, key)
        return JSONResponse(job.view(ahead=s.ahead(job)), 202)

    @app.get("/jobs/{job_id}")
    async def look(job_id: str, since: int = -1):
        s = app.state.studio
        job = s.jobs.get(job_id)
        if not job:
            return problem(404, "gone", "That film is no longer here. Films are kept for a day.")
        return JSONResponse(job.view(since, s.ahead(job)), headers={"Cache-Control": "no-store"})

    @app.get("/jobs/{job_id}/film.mp4")
    async def film(job_id: str):
        # job_id is only ever a dictionary key, so it can never name a path.
        job = app.state.studio.jobs.get(job_id)
        if not job or job.state != "done" or not job.film.exists():
            return problem(404, "gone", "That film is no longer here. Films are kept for a day.")
        return FileResponse(job.film, media_type="video/mp4", headers={"Cache-Control": "private, max-age=86400"})

    return app


app = create_app()
