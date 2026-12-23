"""The render process. One script goes in on stdin, events come out on stdout, then it exits.

A script runs twice. The rehearsal plays it without drawing, which finds crashes
in about a second and gives the exact length. The take draws every frame.
"""

import json
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import base64  # noqa: E402
import builtins  # noqa: E402
import inspect  # noqa: E402
import io  # noqa: E402
import math  # noqa: E402
import random  # noqa: E402
import re  # noqa: E402

import av  # noqa: E402
import manim  # noqa: E402
import numpy as np  # noqa: E402
from av.video.reformatter import ColorRange, Colorspace  # noqa: E402
from manim.camera.moving_camera import MovingCamera  # noqa: E402
from manim.camera.three_d_camera import ThreeDCamera  # noqa: E402
from manim.renderer.cairo_renderer import CairoRenderer  # noqa: E402
from manim.utils import rate_functions  # noqa: E402
from PIL import Image  # noqa: E402

import kit  # noqa: E402
from check import BUILTINS, COLORS, HUES, KIT, MANIM, RATES, Rejected, check  # noqa: E402
from lockdown import lock_down  # noqa: E402

WIDTH, HEIGHT, FPS = 1920, 1080, 30
REHEARSAL_FPS = 6
MIN_SECONDS, MAX_SECONDS = 1, 30
STILLS = 24
SHEET = 4  # moments on the sheet that a second model looks at

GROUNDS = {
    "day": {
        "PAPER": "#F3F3F4", "INK": "#18181B", "RED": "#E4322B", "ORANGE": "#F26B1D", "YELLOW": "#F5B700",
        "GOLD": "#C98A00", "GREEN": "#0B8F5A", "TEAL": "#0C8C9A", "BLUE": "#1F48F5", "PURPLE": "#7B3FE4",
        "MAROON": "#8E1F4B", "PINK": "#F0569A", "GRAY": "#8A8A92", "BROWN": "#7A4A2B",
    },
    "night": {
        "PAPER": "#222225", "INK": "#FAFAFA", "RED": "#FF5A4F", "ORANGE": "#FF9147", "YELLOW": "#FFD23F",
        "GOLD": "#E8B04B", "GREEN": "#3DDC97", "TEAL": "#3CCFCF", "BLUE": "#5B8CFF", "PURPLE": "#B08CFF",
        "MAROON": "#D9527F", "PINK": "#FF8BC2", "GRAY": "#8E8E96", "BROWN": "#B9855E",
    },
}  # fmt: skip


def palette(ground: str) -> dict[str, manim.ManimColor]:
    base = {k: manim.ManimColor(v) for k, v in GROUNDS[ground].items()}
    white, black = manim.ManimColor("#FFFFFF"), manim.ManimColor("#000000")
    out = dict(base)
    for hue in [*HUES, "GRAY"]:
        shades = {
            "_A": base[hue].interpolate(white, 0.5), "_B": base[hue].interpolate(white, 0.25), "_C": base[hue],
            "_D": base[hue].interpolate(black, 0.15), "_E": base[hue].interpolate(black, 0.35),
        }  # fmt: skip
        out |= {hue + s: c for s, c in shades.items()}
    # White on pale paper or black on charcoal would vanish, so both mean ink.
    out |= {"WHITE": base["INK"], "BLACK": base["INK"]}
    out |= {
        "LIGHT_BROWN": out["BROWN"], "DARK_BROWN": out["BROWN"], "LIGHT_PINK": out["PINK_A"], "DARK_BLUE": out["BLUE_E"],
        "LIGHT_GRAY": out["GRAY_B"], "LIGHTER_GRAY": out["GRAY_A"], "DARK_GRAY": out["GRAY_D"], "DARKER_GRAY": out["GRAY_E"],
        "PURE_RED": out["RED"], "PURE_GREEN": out["GREEN"], "PURE_BLUE": out["BLUE"],
    }  # fmt: skip
    return out | {k.replace("GRAY", "GREY"): v for k, v in out.items() if "GRAY" in k}


class TooLong(Exception):
    pass


class Critic:
    """Watches the rehearsal for films that run but look wrong."""

    def __init__(self):
        self.last, self.moving, self.samples = None, 0, 0
        self.notes: list[str] = []
        self.ends: list[float] = []
        self.edges = [99.0, -99.0, 99.0, -99.0]  # left, right, bottom, top of everything seen
        self.full = False

    def glance(self, scene) -> None:
        now = [(m.points.sum(), m.points.shape, *m.get_fill_rgbas().flat) for t in scene.mobjects for m in t.family_members_with_points()
               if isinstance(m, manim.VMobject)]  # fmt: skip
        self.moving += now != self.last
        self.samples += 1
        self.last = now
        self.measure(scene)

    def look(self, scene, flat: bool) -> None:
        """Called at the end of every step, when things should have settled."""
        self.ends.append(scene.time)
        if not flat:
            return
        self.measure(scene)
        if self.notes:
            return
        texts = []
        for top in scene.mobjects:
            for part in top.get_family():
                if isinstance(part, manim.Text) and part.submobjects and part.submobjects[0].get_fill_opacity() > 0.1:
                    texts.append((part.text, _box(part)))
        for i, (a, (l1, r1, b1, t1)) in enumerate(texts):
            for b, (l2, r2, b2, t2) in texts[i + 1 :]:
                if min(r1, r2) - max(l1, l2) > 0.1 and min(t1, t2) - max(b1, b2) > 0.1:
                    self.notes.append(f"At {scene.time:.1f}s the texts '{a[:30]}' and '{b[:30]}' are on top of each other.")
                    if len(a) == len(b) == 1:
                        self.notes.append("A Text of one space has no size. Make the phrase one Text and animate its letters, text[i].")
                    return
        for top in scene.mobjects:
            # Shapes that move together arrive in a plain Group, so every top level mobject is checked.
            if not any(isinstance(m, manim.CoordinateSystem) for m in top.get_family()):
                parts = [m for m in top.family_members_with_points() if isinstance(m, manim.VMobject)]
                shown = [m for m in parts if m.get_fill_opacity() + m.get_stroke_opacity() > 0.1]
                if not shown:
                    continue
                left, right, bottom, up = _box(manim.VGroup(*shown))
                if self.full and right - left > 13.5:
                    # The scenery itself, unless it is made of small things in a row.
                    if max(m.width for m in shown) > 13.5:
                        continue
                # A little over the edge is fine: the camera steps back for it.
                # Not when there is scenery, which would show its own edge.
                x, y = (7.2, 4.1) if self.full else (9, 5.2)
                if left < -x or right > x or bottom < -y or up > y:
                    self.notes.append(
                        f"At {scene.time:.1f}s a {type(top).__name__} runs outside the frame: x {left:.1f} to {right:.1f}, "
                        f"y {bottom:.1f} to {up:.1f}. The frame is x -7.1 to 7.1, y -4 to 4."
                    )
                    return

    def measure(self, scene) -> None:
        for m in (m for top in scene.mobjects for m in top.family_members_with_points() if isinstance(m, manim.VMobject)):
            if m.get_fill_opacity() + m.get_stroke_opacity() < 0.1 and not isinstance(m, manim.Text):
                continue
            left, right, bottom, up = _box(m)
            # Skies and floors span the frame on purpose. Things past the edge are leaving.
            self.full |= 13.5 < right - left < 15.5
            if abs(left + right) < 14.2 and abs(bottom + up) < 8:
                e = self.edges
                self.edges = [min(e[0], left), max(e[1], right), min(e[2], bottom), max(e[3], up)]

    def framing(self) -> tuple[float, float, float]:
        """How far to step back or in, and where to look, so the picture fills the frame."""
        left, right, bottom, up = self.edges
        if self.full or right < left:
            return 1.0, 0.0, 0.0
        need = max((right - left + 1.2) / 14.22, (up - bottom + 1.0) / 8)
        return float(np.clip(need, 0.72, 1.4)), (left + right) / 2, (bottom + up) / 2

    def verdict(self) -> str:
        if self.samples and self.moving / self.samples < 0.3:
            return "The picture stands still for most of the film. Make sure the play calls really move what is on screen."
        return " ".join(self.notes)


def _box(m) -> tuple[float, float, float, float]:
    return m.get_left()[0], m.get_right()[0], m.get_bottom()[1], m.get_top()[1]


class Film(CairoRenderer):
    """Counts time in rehearsal, and draws and encodes in the take. Writes no temporary clips."""

    def __init__(self, camera_class, sink=None):
        super().__init__(camera_class=camera_class)
        self.sink = sink

    def init_scene(self, scene, session_spec, file_writer_settings):
        self.file_writer = None

    def play(self, scene, *args, **kwargs):
        # play(circle) means "show the circle". A thing that is already there needs no showing.
        args = [
            (manim.Wait(0.3) if a in scene.mobjects else manim.FadeIn(a)) if isinstance(a, manim.Mobject) else a for a in args
        ] or [manim.Wait(0.3)]
        # Recolouring a thing and flashing it at once would leave the old colour behind. The recolouring matters more.
        moved = {id(a.mobject) for a in args if not isinstance(a, manim.Indicate) and getattr(a, "mobject", None)}
        args = [a for a in args if not (isinstance(a, manim.Indicate) and id(a.mobject) in moved)]
        for a in args:
            if isinstance(a, manim.Animation) and a.run_time <= 0:
                a.run_time = 0.1
        # Manim lets play(run_time=...) overrule animations that were each given their own, so orbits all run at one speed.
        if len({getattr(a, "run_time", 1) for a in args}) > 1:
            kwargs.pop("run_time", None)
        scene.compile_animation_data(*args, **kwargs)
        if self.time + scene.duration > MAX_SECONDS:
            raise TooLong(f"The film runs past {MAX_SECONDS} seconds. Use fewer or shorter steps.")
        scene.begin_animations()
        if self.sink:
            self.save_static_frame_data(scene, scene.static_mobjects)
        if scene.is_current_animation_frozen_frame():
            self.update_frame(scene, mobjects=scene.moving_mobjects)
            self.freeze_current_frame(scene.duration)
        else:
            scene.play_internal()
        self.num_plays += 1

    def update_frame(self, *args, **kwargs):
        if self.sink:
            super().update_frame(*args, **kwargs)

    def get_frame(self):
        return super().get_frame() if self.sink else None

    def add_frame(self, frame, num_frames=1):
        self.time += num_frames / self.camera.frame_rate
        if self.sink:
            self.sink(frame, num_frames)


class Encoder:
    def __init__(self, path: str, total: int, emit, marks=()):
        self.file = av.open(path, "w", options={"movflags": "+faststart"})
        self.stream = self.file.add_stream("libx264", rate=FPS, options={"crf": "20", "preset": "veryfast"})
        self.stream.width, self.stream.height, self.stream.pix_fmt = WIDTH, HEIGHT, "yuv420p"
        context = self.stream.codec_context
        # Tagged as bt709 so browsers show the paper in the same colour as the page.
        context.color_range, context.colorspace, context.color_primaries, context.color_trc = 1, 1, 1, 1
        self.every = max(1, total // STILLS)
        self.count, self.emit = 0, emit
        self.marks, self.sheet = sorted({min(max(int(t * FPS) - 1, 0), total - 1) for t in marks}), []

    def __call__(self, pixels, repeat):
        rgb = np.ascontiguousarray(pixels[:, :, :3])
        frame = av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(
            format="yuv420p", dst_colorspace=Colorspace.ITU709, dst_color_range=ColorRange.MPEG
        )
        still = None
        for _ in range(repeat):
            frame.pts = self.count
            self.file.mux(self.stream.encode(frame))
            if self.count % self.every == 0 and still is None:
                buffer = io.BytesIO()
                Image.fromarray(rgb).resize((480, 270), Image.LANCZOS).save(buffer, "JPEG", quality=72)
                still = base64.b64encode(buffer.getvalue()).decode()
                self.emit(event="still", frame=self.count, jpeg=still)
            if len(self.sheet) < len(self.marks) and self.count >= self.marks[len(self.sheet)]:
                self.sheet.append(Image.fromarray(rgb).resize((480, 270), Image.LANCZOS))
            self.count += 1
        self.emit(event="frame", frame=self.count)

    def close(self) -> str:
        """Finish the file. Returns the key moments as one picture, two by two."""
        self.file.mux(self.stream.encode(None))
        self.file.close()
        sheet, buffer = Image.new("RGB", (964, 544), "white"), io.BytesIO()
        for i, moment in enumerate(self.sheet):
            sheet.paste(moment, (i % 2 * 484, i // 2 * 274))
        sheet.save(buffer, "JPEG", quality=80)
        return base64.b64encode(buffer.getvalue()).decode()


def key_moments(ends: list[float], seconds: float) -> list[float]:
    """The ends of up to SHEET steps, spread over the film, always with the first and the last."""
    ends = sorted({round(t, 2) for t in ends if t > 0.5} | {round(seconds, 2)})
    if len(ends) <= SHEET:
        return ends
    return [min(ends, key=lambda t: abs(t - (ends[0] + (seconds - ends[0]) * i / (SHEET - 1)))) for i in range(SHEET)]


def _import(name, _globals=None, _locals=None, fromlist=(), _level=0):
    # numpy looks names up again while it runs. Only what is already loaded, and only its own.
    if name.split(".")[0] == "numpy" and name in sys.modules:
        return sys.modules[name if fromlist else "numpy"]
    raise ImportError("Imports are not available here.")


def names_for(colors: dict, cue) -> dict:
    """The only globals a script ever sees."""
    safe = {n: getattr(builtins, n) for n in BUILTINS}
    space = {"__builtins__": safe | {"__build_class__": builtins.__build_class__, "__import__": _import}, "__name__": "film"}
    space |= {n: getattr(manim, n) for n in MANIM}
    space |= {n: getattr(kit, n) for n in KIT}
    space |= {n: getattr(rate_functions, n) for n in RATES}
    space |= {n: colors[n] for n in COLORS}
    return space | {"rate_functions": rate_functions, "np": np, "math": math, "random": random, "cue": cue}


CAMERAS = {"Scene": manim.Camera, "MovingCameraScene": MovingCamera, "ThreeDScene": ThreeDCamera}


def perform(program, base: str, colors: dict, sink=None, framing=(1.0, 0.0, 0.0)):
    """Run the script once. Returns (seconds, cues, what the critic saw)."""
    kit.reset()
    random.seed(7)
    np.random.seed(7)
    manim.config.frame_rate = FPS if sink else REHEARSAL_FPS
    film = Film(CAMERAS[base], sink)
    film.camera.frame_rate = manim.config.frame_rate
    if base == "Scene":
        zoom, x, y = framing
        film.camera.frame_width *= zoom
        film.camera.frame_height *= zoom
        film.camera.frame_center = np.array([x, y, 0.0])
    cues: list[tuple[float, str]] = []

    def cue(words):
        cues.append((round(film.time, 3), str(words)[:200]))

    space = names_for(colors, cue)
    exec(program, space)  # noqa: S102 - this is the job, behind check.py and lockdown.py
    scene = next(v for v in space.values() if isinstance(v, type) and v.__module__ == "film")(renderer=film)
    critic = Critic()
    if not sink:
        play, add_frame = film.play, film.add_frame

        def watched_play(*args, **kwargs):
            play(*args, **kwargs)
            critic.look(scene, base == "Scene")

        def watched_frame(frame, num_frames=1):
            add_frame(frame, num_frames)
            if base != "ThreeDScene" and num_frames == 1:
                critic.glance(scene)

        film.play, film.add_frame = watched_play, watched_frame
    scene.setup()
    scene.construct()
    return film.time, cues, critic


def explain(error: BaseException) -> str:
    """One line for the model: what went wrong and on which line of its script."""
    lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == "<film>"]
    where = f"Line {lines[-1]}: " if lines else ""
    hint = ""
    if isinstance(error, TypeError) and (bad := re.search(r"(\w+)(?:\.__init__)?\(\) got an unexpected", str(error))) and bad[1] in KIT:
        hint = f" It takes {inspect.signature(getattr(kit, bad[1]))}."
    if "has no points" in str(error):
        hint = " Give a new VMobject its points with set_points_as_corners(points)."
    return f"{where}{type(error).__name__}: {error}"[:500] + hint


def main() -> None:
    job_dir, cpu_seconds, memory_mb, need_landlock = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] != "0"
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    null = os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    os.dup2(null, 2)

    def emit(**message):
        out.write(json.dumps(message) + "\n")
        out.flush()

    os.chdir(job_dir)
    manim.config.media_dir = job_dir
    manim.config.pixel_width, manim.config.pixel_height = WIDTH, HEIGHT
    manim.config.progress_bar = "none"
    manim.config.verbosity = "CRITICAL"
    manim.config.dry_run = True
    # Loads fonts and lazy imports while the process still can. No encoder: its threads would start outside the walls.
    warm = {"event": "ready"}
    try:
        manim.Text("a")
        manim.Union(manim.Circle(), manim.Square())
        readable = ["/usr", "/lib", "/lib64", "/etc", sys.prefix, sys.base_prefix, os.path.dirname(os.path.abspath(__file__))]
        warm |= lock_down(job_dir, readable, cpu_seconds, memory_mb, need_landlock)
    except Exception as e:
        emit(event="broken", message=f"{type(e).__name__}: {e}")
        return
    emit(**warm)

    job = json.loads(sys.stdin.readline())
    try:
        tree = check(job["code"])
        base = next(n for n in tree.body if hasattr(n, "bases")).bases[0].id
        program = compile(tree, "<film>", "exec")
        colors = palette(job["ground"])
        # Manim's own defaults point at these same colour objects, so repainting them in place restyles everything.
        for name, color in colors.items():
            if isinstance(getattr(manim, name, None), manim.ManimColor):
                getattr(manim, name)._internal_value = color._internal_value.copy()
        manim.config.background_color = colors["PAPER"]
        manim.Text.set_default(font="Geist")
        manim.DecimalNumber.set_default(mob_class=manim.Text)
        manim.NumberLine.set_default(label_constructor=manim.Text)

        started = time.monotonic()
        seconds, cues, critic = perform(program, base, colors)
        verdict = critic.verdict()
        if seconds < MIN_SECONDS:
            raise Rejected("Nothing moves for long enough. Use self.play(...) so the film lasts a few seconds.")
        if verdict and job.get("strict"):
            emit(event="flawed", message=verdict)
            return
        total = int(seconds * FPS)
        emit(event="rehearsed", seconds=round(seconds, 2), frames=total, cues=cues, took=round(time.monotonic() - started, 2))
        encoder = Encoder(os.path.join(job_dir, "film.mp4"), total, emit, key_moments(critic.ends, seconds))
        seconds, cues, _ = perform(program, base, colors, encoder, critic.framing())
        sheet = encoder.close()
        emit(event="done", seconds=round(encoder.count / FPS, 2), cues=cues, sheet=sheet)
    except MemoryError:
        emit(event="error", message="The film needs too much memory. Use fewer objects.")
    except (Rejected, TooLong) as e:
        emit(event="error", message=str(e))
    except PermissionError:
        emit(event="error", message="The script used something that needs LaTeX, a file or another program. Use Text and shapes only.")
    except Exception as e:
        emit(event="error", message=explain(e))


if __name__ == "__main__":
    main()
