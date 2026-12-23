"""Asks a language model for a film script. Plain HTTP to Groq's OpenAI-compatible API."""

import asyncio
import logging
import os
import re
import time

import httpx

log = logging.getLogger("prompt2frame")

URL = "https://api.groq.com/openai/v1/chat/completions"
# Tried in order. Each model has its own free quota, so a busy one falls through to the next.
MODELS = [m.strip() for m in os.getenv("GROQ_MODELS", "qwen/qwen3.8-27b,openai/gpt-oss-120b,openai/gpt-oss-20b").split(",")]
DAILY_CALLS = int(os.getenv("DAILY_MODEL_CALLS", "250"))
MAX_WAIT = 20

# Kept short on purpose: the free tier allows 8,000 tokens a minute, prompt included.
STYLE = """You write short animated films as Manim Community scripts. Output only Python code.

The film is drawn on {ground_line} INK is the neutral line and text colour, and PAPER is the background. Fills: RED ORANGE YELLOW GREEN TEAL BLUE PURPLE PINK GRAY. Use these plain names, never the _A to _E shades, unless the sentence asks for a light or dark one. The background is already set.
{neutral_line}

Rules
- Start with `from manim import *`. One class `Film(Scene)` with `construct(self)`. Use ThreeDScene only for real 3D, MovingCameraScene only when the camera must move (self.camera.frame.animate).
- Do exactly what the sentence says, in its order. Every object, colour, number and word it names must appear. If it is vague, make one clear, elegant choice.
- Right before the play call that shows a step, call `cue("...")` with the exact words of the sentence that the step shows, copied in order. Between them the cues should cover the whole sentence. Example: for "Draw a circle, then make it spin" use cue("Draw a circle") and later cue("then make it spin").
- Length 5 to 12 seconds in total. End with self.wait(1).
- The frame is 14.2 wide and 8 high, centre ORIGIN. Keep every edge within x -6.5..6.5 and y -3.5..3.5, so a shape of width w stops w/2 before that. Make the subject large: it should fill about half the height. Nothing may overlap text. Place labels with next_to and to_edge, and remove or replace a label before another takes its place. Do not write the sentence itself on screen.
- Bold and simple: filled shapes (fill_opacity 0.8 to 1), thick strokes (6 or more), few objects, smooth motion. Prefer Transform, MoveAlongPath and LaggedStart. Each step must leave its result on screen, so only use there_and_back for a wobble. The last picture is the finished idea. To turn a into b and then move b, use ReplacementTransform(a, b): Transform would leave a behind.
- Sorting or moving things into slots: keep a Python list of the current order, and swap in both the list and on screen, until the list is really sorted. Compute every target from slot positions fixed at the start.
- Text only through Text("..."), with Unicode for maths: Text("a² + b² = c²"). To animate single letters, make one Text and use its parts: word[i], without counting spaces. There is no LaTeX: no MathTex, Tex, Matrix, BarChart, get_graph_label or include_numbers. Do not set a font. Build bar charts from Rectangle.
- No files, images, SVGs, sound, sections, config, print, try, with, or names starting with an underscore. Imports allowed: manim, numpy as np, math, random. Use local variables, not new attributes on mobjects.
- axes.plot(lambda x: ..., color=BLUE), axes.c2p(x, y). Line takes two points. Polygon takes points. A path through points is VMobject().set_points_as_corners(points). RegularPolygon(n=6). Star(n=5, outer_radius=2). Rotate(m, angle=PI, about_point=ORIGIN).
- Motion with physics (bounce, swing, orbit, wave): work out the position as a pure function of time and redraw it. Never step values inside an updater. A ball of radius r rests at floor + r. For example:
    t = ValueTracker(0)
    def where():
        s = t.get_value()
        return pivot + 3 * np.array([np.sin(a(s)), -np.cos(a(s)), 0])   # a(s) = 0.9 * exp(-0.4 s) * cos(4 s)
    bob = always_redraw(lambda: Circle(radius=0.4, color=RED, fill_opacity=1).move_to(where()))
    self.play(t.animate.set_value(8), run_time=8, rate_func=linear)
- Geometry: compute exact corner points first and build shapes with Polygon from them, so edges that should touch do touch. A square on a side with corners p and q uses the vector q - p turned 90 degrees away from the shape. Then put the whole figure in a VGroup, scale it to fit a height of 6.5 and centre it before drawing.
- ThreeDScene only: low resolution, such as Sphere(resolution=(16, 16)), and self.add_fixed_in_frame_mobjects for text.

If the sentence cannot be shown as an animation at all, or asks for something hateful or sexual, output one line instead: NO: <a short, friendly reason>."""

GROUND_LINES = {
    "day": ("pale, almost white paper.", "WHITE and BLACK both come out as INK. For something white, use a shape with fill PAPER and an INK outline."),
    "night": ("dark charcoal.", "WHITE and BLACK both come out as INK, which is white here."),
}


class Busy(Exception):
    """Every model is over its limit. retry_after is in seconds."""

    def __init__(self, retry_after: int):
        super().__init__("busy")
        self.retry_after = retry_after


class Unavailable(Exception):
    """The model service failed for a reason waiting will not fix."""


class Declined(Exception):
    """The model says the sentence is not a film."""


def messages(prompt: str, ground: str, previous: tuple[str, str] | None = None, failure: tuple[str, str] | None = None):
    line, neutral = GROUND_LINES[ground]
    out = [{"role": "system", "content": STYLE.format(ground_line=line, neutral_line=neutral)}]
    ask = f"The sentence:\n{prompt}"
    if previous:
        ask = (
            f"This script made the last film, for:\n{previous[0]}\n\n{previous[1]}\n\n"
            f"The next message is:\n{prompt}\n\nIf it asks for a change, change only that and keep the rest. "
            "If it describes a different film, ignore the old script and write a new one. "
            "Either way, cue only words of the new message, in order, where each one shows. Output the whole script."
        )
    if failure:
        ask += (
            f"\n\nYour last script failed.\n{failure[0]}\n\nThe error: {failure[1]}\n\n"
            "Fix the cause, keep the film the same otherwise, and output the whole script."
        )
    return [*out, {"role": "user", "content": ask}]


def extract(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if declined := re.match(r"NO:\s*(.+)", text):
        raise Declined(declined[1].strip()[:200])
    fenced = re.search(r"```(?:python)?\s*\n(.*?)(?:```|$)", text, re.S)
    return (fenced[1] if fenced else text).strip()


class Writer:
    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client or httpx.AsyncClient(timeout=45)
        self.blocked: dict[str, float] = {}
        self.day, self.calls = "", 0

    @property
    def calls_left(self) -> int:
        today = time.strftime("%Y-%m-%d", time.gmtime())
        if today != self.day:
            self.day, self.calls = today, 0
        return DAILY_CALLS - self.calls

    async def write(self, chat: list[dict]) -> str:
        key = os.getenv("GROQ_API_KEY", "").strip()
        if not key:
            raise Unavailable("no key")
        for _ in range(3):
            for model in MODELS:
                if self.blocked.get(model, 0) > time.monotonic():
                    continue
                if self.calls_left <= 0:
                    raise Busy(3600)
                self.calls += 1
                text = await self._ask(model, key, chat)
                if text:
                    return extract(text)
            wait = min(self.blocked.get(m, 0) for m in MODELS) - time.monotonic()
            if wait > MAX_WAIT:
                raise Busy(int(wait) + 1)
            await asyncio.sleep(max(wait, 0) + 0.5)
        if self.blocked:
            raise Busy(60)
        raise Unavailable("no model answered")

    async def _ask(self, model: str, key: str, chat: list[dict]) -> str | None:
        body = {"model": model, "messages": chat, "temperature": 0.3, "max_completion_tokens": 4200, "reasoning_effort": "medium"}
        try:
            r = await self.client.post(URL, json=body, headers={"Authorization": f"Bearer {key}"})
        except httpx.HTTPError as e:
            log.warning("model %s: %s", model, type(e).__name__)
            return None
        if r.status_code == 200:
            choice = r.json()["choices"][0]
            self.blocked.pop(model, None)
            log.info("model %s: %s, %s tokens", model, choice.get("finish_reason"), r.json().get("usage", {}).get("total_tokens"))
            return choice["message"].get("content")
        # Never log the body with headers: Groq's errors can name the account.
        log.warning("model %s: HTTP %s", model, r.status_code)
        if r.status_code == 401:
            raise Unavailable("the key was refused")
        try:
            pause = float(r.headers.get("retry-after", 5 if r.status_code == 429 else 30))
        except ValueError:
            pause = 30
        # A retired model answers 404 for ever. Skip it for an hour and use the others.
        self.blocked[model] = time.monotonic() + (3600 if r.status_code in (403, 404) else pause)
        return None
