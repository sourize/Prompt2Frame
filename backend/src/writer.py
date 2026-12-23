"""Asks a language model for a film script. Plain HTTP to Groq's OpenAI-compatible API."""

import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path

import httpx

from .recipes import recipe

FRIENDLY = {"hard-drives": "server", "globe": "earth", "drop": "water", "device-mobile": "phone", "phone": "call", "envelope": "email"}
ICONS = [FRIENDLY.get(n, n) for n in json.loads(Path(__file__).with_name("icons.json").read_text())]
log = logging.getLogger("prompt2frame")

URL = "https://api.groq.com/openai/v1/chat/completions"
# Tried in order. Each model has its own free quota, so a busy one falls through to the next.
MODELS = [m.strip() for m in os.getenv("GROQ_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b").split(",")]
DAILY_CALLS = int(os.getenv("DAILY_MODEL_CALLS", "250"))
MAX_WAIT = 65  # the quota is counted by the minute, so a short wait usually helps

# The one that looks at the finished film. It must accept pictures. On the free tier it may only
# write 1,000 tokens a minute: too few for a script, plenty for a verdict.
EYES = os.getenv("GROQ_EYES", "qwen/qwen3.8-27b").strip()

# Always word for word the same, and always first: Groq does not count text it has cached against the quota.
STYLE = """You direct and write short animated explainer films as Manim Community scripts. Output only Python code.

Think like a film director first: what should a viewer understand, and what is the clearest picture of it? Then write the script.

SCRIPT
- Start with a comment of 3 to 6 lines: each step, what is on screen and where. Then `from manim import *`, one class `Film(Scene)` and `construct(self)`. ThreeDScene only for real 3D, MovingCameraScene only when the camera must move (self.camera.frame.animate).
- Show exactly what the sentence says, in its order. Every object, colour, number and word it names must appear, and the logic must be true: real algorithm steps, real geometry, real cause and effect. If it is vague, make one clear, elegant choice.
- Right before the play call that shows a step, call `cue("...")` with the exact words of the sentence it shows, copied in order. Together the cues cover the whole sentence. For "Draw a circle, then make it spin": cue("Draw a circle") and later cue("then make it spin").
- Length: 5 to 10 seconds for a simple idea, 10 to 18 for a process with several steps, never over 20. Steps last 0.6 to 1.5 seconds. End with self.wait(1.5) on the finished picture.

THE KIT. These parts look right and place themselves. Use them before drawing from shapes.
- title("...") a heading at the top. Only for explainers. say(self, "...") plays a caption swap at the bottom: one short line, at most 8 words, for each step of an explainer. Neither is needed for a simple motion.
- icon("name", color, size=1.8) a drawn symbol. Names: {icons}. For any other real thing, build it from 3 to 8 shapes in a VGroup, the right way up.
- card("Label", color, icon="name") a box with an icon and a label, for the parts of a system. A card labels itself: do not add another label.
- cells([values], color) joined squares for lists and memory. bars([values]) bars on a floor with value labels. Both give a VGroup: thing[i] is one with its label.
- swap(a, b) an animation: two bars or cells trade places. tint(x, color, run_time=0.6) an animation: recolour a card, cell, bar or node and keep its text readable. Tint to GREEN for found or done, YELLOW for looking at, GRAY for ruled out.
- row(a, b, c, gap=1) and column(...) lay things out in the middle and fit them. place(x, "left") moves x to center, left, right, top, bottom, top left, top right, bottom left, bottom right, far left or far right, and shrinks it to fit.
- connect(a, b, "label", color, curve=0) an arrow between the edges of two things. With curve, a long one arches over what stands between. Make it after both are in place. For a there-and-back pair, give both curve=0.6. send(self, a, b, "text", color) plays a small message travelling from a to b.
- tree([(parent, child), ...]) and network([names], [(a, b), ...], layout="circle" or "row" or {{name: (x, y)}}) circles joined by lines: g.vertices[name], g.edges[(a, b)]. To build one up, make the whole thing first, then Create its parts in order.
- chart([x0, x1], [y0, y1], "x name", "y name", width=10, height=4.6) quiet axes. Then axes.plot(lambda x: ..., color=BLUE) and axes.c2p(x, y). The y range must hold the whole curve.
- square_on(p, q, shape, "a²", color) a labelled square on the side from p to q, pointing away from the shape. For a right triangle use legs of 1.5 and 2 so three squares fit.
- glow(x, color) soft light around x.

LAYOUT
- The frame is 14.2 wide and 8 high, centre ORIGIN. The picture lives in x -6.3..6.3 and y -2.7..2.7, the title above it, the caption below it. Fill that space: the subject should take more than half of it. Leave gaps of 0.4 or more. Nothing may cover text.
- Place labels with next_to, and group them with what they name so they move together. FadeOut what a step no longer needs before new things take its place.

LOOK
- Colours: RED ORANGE YELLOW GREEN TEAL BLUE PURPLE PINK GRAY. INK is the text and line colour, PAPER the background, which is already set: never draw a rectangle for it. Give every card, cell, icon and shape one of these, not WHITE or INK. One main colour, one for contrast, GRAY for the rest, unless the sentence names colours. Give the same thing the same colour all through.
- Shapes: fill_opacity 0.9 to 1 with stroke_width 0, or a stroke of 5 or more. Text 24 to 40. No tiny details.
- Motion: smooth, with one focus at a time. FadeIn(x, shift=0.3 * UP), GrowFromCenter, Create, LaggedStart(*[...], lag_ratio=0.15), Transform, MoveAlongPath, Indicate. Moves that belong together play together. Flat colour changes alone are dull: move, grow, connect or build something in every step.
- Outdoors or in space, start with back = scenery("day") and self.add(back). Kinds: day, sunset, night, sea, night sea, space, desert, snow. To change it: self.play(Transform(back, scenery("night"))). Its ground is at y = -1.7: stand(x, 3) puts a thing on it at x = 3. Give things that stand side by side at least their own width of room. The sun and moon move in the sky and set by fading out. Never use scenery behind a diagram.

RULES OF THE HOUSE
- To turn a into b and then move b, use ReplacementTransform(a, b): Transform would leave a behind. Use there_and_back only for a wobble. The last picture is the finished idea.
- Sorting: keep a Python list `order` of the things, left to right. Loop with the real algorithm: self.play(swap(order[i], order[j])), then swap them in `order` too.
- Text only through Text("...", font_size=30), with Unicode for maths: Text("a² + b² = c²"). For single letters make one Text and use word[i], without counting spaces. No LaTeX: no MathTex, Tex, Matrix, BarChart, get_graph_label or include_numbers. Do not set a font.
- No files, images, sound, sections, config, print, try, with, decorators, or names starting with an underscore. Imports allowed: manim, numpy as np, math, random. Use local variables, not new attributes on mobjects.
- Line takes two points. Polygon takes points. VMobject().set_points_as_corners(points) joins points. RegularPolygon(n=6). Star(n=5, outer_radius=2). Rotate(x, angle=PI, about_point=ORIGIN). Points have three numbers.
- Physics (bounce, swing, orbit, roll): the position is a pure function of time, redrawn. Never step values inside an updater. A ball of radius r rests at floor + r. A thing that travels points where it goes: an icon("rocket") points up, so rotate it by the heading minus PI / 2.
    t = ValueTracker(0)
    def where():
        s = t.get_value()
        return pivot + 3 * np.array([np.sin(a(s)), -np.cos(a(s)), 0])   # a(s) = 0.9 * exp(-0.4 s) * cos(4 s)
    bob = always_redraw(lambda: Circle(radius=0.4, color=RED, fill_opacity=1).move_to(where()))
    self.play(t.animate.set_value(8), run_time=8, rate_func=linear)
- Orbits: self.play(*[Rotate(p, angle=TAU * n, about_point=ORIGIN) for p, n in zip(planets, (4, 3, 2, 1))], run_time=8, rate_func=linear), with a glowing sun and thin GRAY circles for the paths. Start the planets at different angles.
- Details such as windows, wheels and eyes are placed from their body, inside it: body.get_center() + ..., and grouped with it.
- Geometry: compute exact corner points first and build shapes with Polygon from them, so edges that should touch do touch. Then group the whole figure, scale it to a height of 5 and centre it before drawing.
- ThreeDScene only: low resolution, such as Sphere(resolution=(16, 16)), and self.add_fixed_in_frame_mobjects for text.

EXAMPLE, for "A phone asks a server for a photo and the server sends it back"
# 1 phone card left, server card right
# 2 the request travels right along the arrow
# 3 the photo travels back, the phone turns green
from manim import *
class Film(Scene):
    def construct(self):
        phone, server = card("Phone", BLUE, icon="phone"), card("Server", ORANGE, icon="server")
        row(phone, server, gap=5).scale(1.25)
        there, back = connect(phone, server, curve=0.6), connect(server, phone, curve=0.6)
        cue("A phone")
        self.play(FadeIn(phone, shift=0.3 * UP), FadeIn(server, shift=0.3 * UP))
        cue("asks a server for a photo")
        say(self, "The phone asks for a photo")
        self.play(Create(there))
        send(self, phone, server, "photo?", BLUE)
        self.play(tint(server, YELLOW))
        cue("and the server sends it back")
        say(self, "The server sends it back")
        self.play(Create(back))
        photo = icon("camera", ORANGE, 0.9).move_to(server)
        self.play(photo.animate.next_to(phone, UP, buff=0.3), run_time=1.2)
        self.play(tint(phone, GREEN), Indicate(photo, color=GREEN))
        self.wait(1.5)

If the sentence cannot be shown as an animation at all, or asks for something hateful or sexual, output one line instead: NO: <a short, friendly reason>."""

GROUNDS = {
    "day": "The background is pale, almost white paper, so INK is near black. WHITE and BLACK both come out as INK. For something white, use a shape with fill PAPER and an INK outline.",
    "night": "The background is dark charcoal, so INK is white. WHITE and BLACK both come out as INK.",
}

REVIEW = """These are four moments of a short animated film, in reading order. It was made for this sentence:
{prompt}

Would a viewer call any of it wrong or broken? Look for: something the sentence names that never appears; things upside down, detached, or in the wrong place; a false result; text that is covered, cut off or unreadable; shapes piled on each other by accident; a picture that is tiny or mostly missing. Moments can catch a movement halfway, and style is a matter of taste, so ignore both.

If it is fine, answer only: OK
If there is a real fault, answer: REDO, then at most three short sentences saying what is wrong and what to change."""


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
    out = [{"role": "system", "content": STYLE.format(icons=", ".join(ICONS))}]
    ask = f"{GROUNDS[ground]}\n\nThe sentence:\n{prompt}"
    if pattern := recipe(prompt):
        ask += (
            f"\n\nA pattern known to work for this subject, as the body of construct():\n{pattern}\n\n"
            "Follow how it draws and moves things. Change names, values and steps to fit the sentence, and add the cues. "
            "If the sentence is about something else, ignore the pattern."
        )
    if previous:
        ask = (
            f"{GROUNDS[ground]}\n\nThis script made the last film, for:\n{previous[0]}\n\n{previous[1]}\n\n"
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
    # The font has no emoji, so one would be drawn as an empty box.
    return re.sub("[\u2600-\u27bf\ufe0f\U0001f000-\U0001faff]", "", fenced[1] if fenced else text).strip()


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
                # The small model thinks for so long at medium that it runs out of room to answer.
                text = await self._ask(model, key, chat, effort="low" if "20b" in model else "medium")
                if text:
                    return extract(text)
            wait = min(self.blocked.get(m, 0) for m in MODELS) - time.monotonic()
            if wait > MAX_WAIT:
                raise Busy(int(wait) + 1)
            await asyncio.sleep(max(wait, 0) + 0.5)
        if self.blocked:
            raise Busy(60)
        raise Unavailable("no model answered")

    async def review(self, prompt: str, sheet: str) -> str:
        """What a viewer would call broken, or nothing. A film never waits long for this, or fails because of it."""
        key = os.getenv("GROQ_API_KEY", "").strip()
        if not (key and sheet and EYES) or self.blocked.get(EYES, 0) > time.monotonic() or self.calls_left <= 0:
            return ""
        self.calls += 1
        ask = [{"type": "text", "text": REVIEW.format(prompt=prompt)}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{sheet}"}}]
        try:
            async with asyncio.timeout(12):
                said = await self._ask(EYES, key, [{"role": "user", "content": ask}], 400, "none") or ""
        except (TimeoutError, Unavailable, KeyError, IndexError, ValueError):
            return ""
        said = " ".join(re.sub(r"<think>.*?</think>", "", said, flags=re.S).split())
        log.info("review: %s", said[:300])
        return re.sub(r"^\W*REDO\W*", "", said)[:500] if re.match(r"\W*REDO", said) else ""

    async def _ask(self, model: str, key: str, chat: list[dict], room: int = 4200, effort: str = "medium") -> str | None:
        body = {"model": model, "messages": chat, "temperature": 0.3, "max_completion_tokens": room, "reasoning_effort": effort}
        try:
            r = await self.client.post(URL, json=body, headers={"Authorization": f"Bearer {key}"})
        except httpx.HTTPError as e:
            log.warning("model %s: %s", model, type(e).__name__)
            return None
        if r.status_code == 200:
            choice = r.json()["choices"][0]
            self.blocked.pop(model, None)
            usage = r.json().get("usage", {})
            cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
            log.info("model %s: %s, %s tokens, %s cached", model, choice.get("finish_reason"), usage.get("total_tokens"), cached)
            return choice["message"].get("content")
        # Never log the body with headers: Groq's errors can name the account.
        limit = re.search(r"\((RPM|RPD|TPM|TPD|OTPM)\)", r.text)
        log.warning("model %s: HTTP %s %s, wait %s", model, r.status_code, limit[1] if limit else "", r.headers.get("retry-after"))
        if r.status_code == 401:
            raise Unavailable("the key was refused")
        try:
            pause = float(r.headers.get("retry-after", 5 if r.status_code == 429 else 30))
        except ValueError:
            pause = 30
        # A retired model answers 404 for ever. Skip it for an hour and use the others.
        self.blocked[model] = time.monotonic() + (3600 if r.status_code in (403, 404) else pause)
        return None
