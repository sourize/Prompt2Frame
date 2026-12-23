"""One film from sentence to file: write, check, rehearse, draw, and repair up to twice."""

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .check import MAX_CHARS, Rejected, check
from .writer import Busy, Declined, Unavailable, Writer, messages

log = logging.getLogger("prompt2frame")

FILMS = Path(os.getenv("FILMS_DIR", os.path.join(tempfile.gettempdir(), "films")))
RENDER_SECONDS = int(os.getenv("RENDER_SECONDS", "120"))
RENDER_MEMORY_MB = int(os.getenv("RENDER_MEMORY_MB", "2500"))
KEEP_HOURS = 24
KEEP_FILMS = 200
MAX_QUEUE = 6
ATTEMPTS = 3
MAX_EVENT_BYTES = 256 * 1024
MAX_FILM_BYTES = 32 * 1024 * 1024
STAGE = str(Path(__file__).with_name("stage.py"))

MESSAGES = {
    "declined": "That one can't be drawn.",
    "script": "Three scripts in a row broke in rehearsal. Try naming fewer things, or saying it more simply.",
    "too_heavy": "That film was too much for this small server. Try fewer objects or less 3D.",
    "busy": "The free model quota is used up for now.",
    "unavailable": "The model service is not answering. Your sentence is safe, so try again in a minute.",
    "internal": "Something broke on our side. Try again.",
}


@dataclass
class Job:
    prompt: str
    ground: str
    key: str
    previous: tuple[str, str] | None = None
    id: str = field(default_factory=lambda: secrets.token_urlsafe(12))
    created: float = field(default_factory=time.time)
    state: str = "queued"  # queued, writing, rehearsing, drawing, checking, done, failed
    attempt: int = 1
    note: str = ""  # why the last attempt was thrown away
    sheet: str = ""  # key moments as one picture, for the reviewer
    frame: int = 0
    frames: int = 0
    seconds: float = 0
    beats: list[float] = field(default_factory=list)
    stills: list[tuple[int, str]] = field(default_factory=list)
    script: str = ""
    error: dict | None = None
    finished: float = 0

    @property
    def film(self) -> Path:
        return FILMS / f"{self.id}.mp4"

    def view(self, since: int = -1, ahead: int = 0) -> dict:
        over = self.state in ("done", "failed")
        return {
            "id": self.id, "prompt": self.prompt, "ground": self.ground, "state": self.state, "ahead": ahead,
            "attempt": self.attempt, "note": self.note, "frame": self.frame, "frames": self.frames,
            "seconds": self.seconds, "beats": self.beats, "error": self.error,
            "took": round((self.finished or time.time()) - self.created, 1),
            "script": self.script if over else "",
            "stills": [] if over else [{"frame": f, "jpeg": j} for f, j in self.stills if f > since][-3:],
        }  # fmt: skip


def align(prompt: str, cues: list, seconds: float) -> list[float]:
    """Give every word of the sentence the moment its part of the film starts.

    Cues quote the sentence, but a model may skip or reword a little, so each one
    is matched at the best place after the last match and the gaps are filled in.
    """

    def norm(word: str) -> str:
        return re.sub(r"[^\w²³]+", "", word.lower())

    words = [norm(w) for w in prompt.split()]
    anchors: list[tuple[int, float]] = []
    at = 0
    for start, text in cues:
        wanted = [w for w in map(norm, text.split()) if w]
        best, score = None, 0
        for i in range(at, len(words)):
            hits = sum(a == b for a, b in zip(words[i:], wanted, strict=False))
            if hits > score:
                best, score = i, hits
        if best is None or score < max(1, len(wanted) // 2):
            continue
        anchors.append((best, float(start)))
        at = best + 1
    if not anchors or anchors[0][0] > 0:
        anchors.insert(0, (0, 0.0))
    anchors.append((len(words), max(seconds, anchors[-1][1])))
    beats: list[float] = []
    for (i, a), (j, b) in zip(anchors, anchors[1:], strict=False):
        # Words finish lighting a little before the next step begins.
        beats += [round(a + (b - a) * 0.8 * k / (j - i), 2) for k in range(j - i)]
    return beats


class Broken(Exception):
    """The render failed in a way the model can fix. code is used if it never does."""

    def __init__(self, message: str, code: str = "script"):
        super().__init__(message)
        self.code = code


class Flawed(Broken):
    """It runs, but the rehearsal saw something wrong. Good enough to show if nothing better comes."""


class Performer:
    """A locked-down render process, started early so Manim is loaded before it is needed."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="stage-"))
        self.process: asyncio.subprocess.Process | None = None
        self.walls: dict = {}

    async def start(self) -> None:
        self.process = await asyncio.create_subprocess_exec(
            sys.executable, "-I", STAGE, str(self.dir), str(RENDER_SECONDS * 2), str(RENDER_MEMORY_MB),
            "0" if os.getenv("ALLOW_NO_LANDLOCK") == "1" else "1",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            cwd=self.dir, limit=MAX_EVENT_BYTES,
            # A fresh environment: no API key, no tokens, nothing inherited.
            env={"PATH": "/usr/bin:/bin", "HOME": str(self.dir), "LANG": "C.UTF-8", "OPENBLAS_NUM_THREADS": "1"},
        )  # fmt: skip
        ready = await asyncio.wait_for(self.event(), 90)
        if not ready or ready.get("event") != "ready":
            raise RuntimeError(f"render process did not start: {ready}")
        self.walls = {"seccomp": ready.get("seccomp") is True, "landlock": ready.get("landlock") is True}

    async def event(self) -> dict | None:
        """The next event, or None at the end. The far side is untrusted, so anything odd ends it."""
        try:
            line = await self.process.stdout.readline()
            message = json.loads(line) if line else None
            return message if isinstance(message, dict) else None
        except (ValueError, asyncio.LimitOverrunError):
            return None

    async def perform(self, job: Job, code: str, strict: bool = False) -> None:
        self.process.stdin.write((json.dumps({"code": code, "ground": job.ground, "strict": strict}) + "\n").encode())
        await self.process.stdin.drain()
        job.state = "rehearsing"
        try:
            async with asyncio.timeout(RENDER_SECONDS):
                while message := await self.event():
                    if self.apply(job, message):
                        return
        except TimeoutError:
            raise Broken(f"Drawing took more than {RENDER_SECONDS} seconds. Use far fewer objects.", "too_heavy") from None
        raise Broken("The render process ran out of memory or time. Use far fewer objects.", "too_heavy")

    def apply(self, job: Job, m: dict) -> bool:
        match m.get("event"):
            case "rehearsed":
                job.state, job.frames, job.seconds = "drawing", int(m["frames"]), float(m["seconds"])
                job.beats = align(job.prompt, _cues(m), job.seconds)
            case "still" if _jpeg(m.get("jpeg")):
                if len(job.stills) < 60:
                    job.stills.append((int(m["frame"]), m["jpeg"]))
            case "frame":
                job.frame = int(m["frame"])
            case "flawed":
                raise Flawed(str(m.get("message"))[:600])
            case "error":
                raise Broken(str(m.get("message"))[:600])
            case "done":
                made = self.dir / "film.mp4"
                # Opened without following links: the job folder belongs to the script.
                fd = os.open(made, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
                with os.fdopen(fd, "rb") as source:
                    data = source.read(MAX_FILM_BYTES + 1)
                if len(data) > MAX_FILM_BYTES or data[4:8] != b"ftyp":
                    raise Broken("The film came out broken.")
                job.film.write_bytes(data)
                job.seconds = float(m["seconds"])
                job.sheet = _jpeg(m.get("sheet"))
                job.beats = align(job.prompt, _cues(m), job.seconds)
                return True
        return False

    async def close(self) -> None:
        if self.process and self.process.returncode is None:
            self.process.kill()
            await self.process.wait()
        shutil.rmtree(self.dir, ignore_errors=True)


def _jpeg(value) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9+/=]+", value) else ""


def _cues(m: dict) -> list:
    return [(float(t), str(w)) for t, w in m.get("cues", [])[:60]]


class Studio:
    """The queue. One film at a time, because the free host has two small CPUs."""

    def __init__(self, writer: Writer | None = None, performer=Performer):
        self.writer = writer or Writer()
        self.performer = performer
        self.jobs: dict[str, Job] = {}
        self.by_key: dict[str, str] = {}
        self.waiting: list[Job] = []
        self.current: Job | None = None
        self.wake = asyncio.Event()
        self.spare: asyncio.Task | None = None
        self.walls: dict | None = None

    @staticmethod
    def key(prompt: str, ground: str, previous: Job | None) -> str:
        parts = [" ".join(prompt.lower().split()), ground, previous.script if previous else ""]
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()

    def find(self, key: str) -> Job | None:
        job = self.jobs.get(self.by_key.get(key, ""))
        if job and (job.state not in ("done", "failed") or (job.state == "done" and job.film.exists())):
            return job
        return None

    def add(self, prompt: str, ground: str, previous: Job | None, key: str) -> Job:
        job = Job(prompt, ground, key, (previous.prompt, previous.script) if previous else None)
        self.jobs[job.id], self.by_key[key] = job, job.id
        self.waiting.append(job)
        self.wake.set()
        return job

    def ahead(self, job: Job) -> int:
        return self.waiting.index(job) + (self.current is not None) if job in self.waiting else 0

    async def _new_performer(self) -> Performer:
        p = self.performer()
        try:
            await p.start()
        except BaseException:
            await p.close()
            raise
        self.walls = p.walls
        return p

    async def run(self) -> None:
        FILMS.mkdir(parents=True, exist_ok=True)
        self.spare = asyncio.create_task(self._new_performer())
        try:
            while True:
                while not self.waiting:
                    self.wake.clear()
                    await self.wake.wait()
                self.current = self.waiting.pop(0)
                await self.make(self.current)
                self.current = None
                self.tidy()
        finally:
            if self.spare:
                self.spare.cancel()
                done = (await asyncio.gather(self.spare, return_exceptions=True))[0]
                if isinstance(done, Performer):
                    await done.close()

    async def make(self, job: Job) -> None:
        def fail(code: str, message: str = "", retry_after: int = 0) -> None:
            job.error = {"code": code, "message": message or MESSAGES[code], "retryAfter": retry_after}
            job.state = "failed"

        failure, code, flawed, first_cut = None, "script", "", None
        try:
            for job.attempt in range(1, ATTEMPTS + 1):
                job.state, job.frame, job.frames, job.stills = "writing", 0, 0, []
                try:
                    job.script = await self.writer.write(messages(job.prompt, job.ground, job.previous, failure))
                except (Busy, Unavailable):
                    if flawed or first_cut:
                        break
                    raise
                try:
                    check(job.script)
                    # The last attempt is shown even if the rehearsal is not happy with its looks.
                    await self._perform(job, strict=job.attempt < ATTEMPTS)
                    # One look by eye, while there is still a try left to act on it.
                    if first_cut or job.attempt == ATTEMPTS:
                        return
                    job.state = "checking"
                    if not (seen := await self.writer.review(job.prompt, job.sheet)):
                        return
                    first_cut = (job.script, job.seconds, job.beats)
                    failure = (job.script[:MAX_CHARS], f"The film was drawn, and someone who watched it says: {seen}")
                except Rejected as e:
                    failure, code = (job.script[:MAX_CHARS], str(e)), "script"
                except Broken as e:
                    failure, code = (job.script[:MAX_CHARS], str(e)), e.code
                    if isinstance(e, Flawed):
                        flawed = job.script
                job.note = failure[1].removeprefix("The film was drawn, and someone who watched it says: ")[:200]
                log.info("job %s attempt %s: %s", job.id, job.attempt, job.note)
            if first_cut:
                # The second cut did not work out. The first is still on disk.
                job.script, job.seconds, job.beats = first_cut
                return
            if flawed:
                job.script = flawed
                with contextlib.suppress(Broken):
                    await self._perform(job, strict=False)
                    return
            fail(code)
        except Declined as e:
            fail("declined", str(e))
        except Busy as e:
            fail("busy", retry_after=e.retry_after)
        except Unavailable as e:
            log.error("model unavailable: %s", e)
            fail("unavailable")
        except Exception:
            log.exception("job %s", job.id)
            fail("internal")
        finally:
            if not job.error:
                job.state = "done"
            job.finished = time.time()
            job.stills, job.sheet = [], ""
            log.info("job %s: %s after %s attempt(s), %.1fs", job.id, job.state, job.attempt, job.finished - job.created)

    async def _perform(self, job: Job, strict: bool) -> None:
        performer = await self._take_spare()
        try:
            await performer.perform(job, job.script, strict)
        finally:
            await performer.close()

    async def _take_spare(self) -> Performer:
        ready, self.spare = self.spare, None
        try:
            performer = await ready if ready else await self._new_performer()
        except Exception:
            performer = await self._new_performer()
        self.spare = asyncio.create_task(self._new_performer())
        return performer

    def tidy(self) -> None:
        """Forget films after a day, or sooner if there are many."""
        over = sorted((j for j in self.jobs.values() if j.finished), key=lambda j: j.finished)
        extra = len(over) - KEEP_FILMS
        for i, job in enumerate(over):
            if i < extra or time.time() - job.finished > KEEP_HOURS * 3600:
                job.film.unlink(missing_ok=True)
                del self.jobs[job.id]
                if self.by_key.get(job.key) == job.id:
                    del self.by_key[job.key]
