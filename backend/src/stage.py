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
import io  # noqa: E402
import math  # noqa: E402
import random  # noqa: E402

import av  # noqa: E402
import manim  # noqa: E402
import numpy as np  # noqa: E402
from av.video.reformatter import ColorRange, Colorspace  # noqa: E402
from manim.camera.moving_camera import MovingCamera  # noqa: E402
from manim.camera.three_d_camera import ThreeDCamera  # noqa: E402
from manim.renderer.cairo_renderer import CairoRenderer  # noqa: E402
from manim.utils import rate_functions  # noqa: E402
from PIL import Image  # noqa: E402

from check import BUILTINS, COLORS, HUES, MANIM, RATES, Rejected, check  # noqa: E402
from lockdown import lock_down  # noqa: E402

WIDTH, HEIGHT, FPS = 1280, 720, 30
REHEARSAL_FPS = 6
MIN_SECONDS, MAX_SECONDS = 1, 20
STILLS = 24

GROUNDS = {
    "day": {
        "PAPER": "#E8EDF2", "INK": "#14172B", "RED": "#E4322B", "ORANGE": "#F26B1D", "YELLOW": "#F5B700",
        "GOLD": "#C98A00", "GREEN": "#0B8F5A", "TEAL": "#0C8C9A", "BLUE": "#1F48F5", "PURPLE": "#7B3FE4",
        "MAROON": "#8E1F4B", "PINK": "#F0569A", "GRAY": "#8A92A3", "BROWN": "#7A4A2B",
    },
    "night": {
        "PAPER": "#0E1230", "INK": "#F3F5FB", "RED": "#FF5A4F", "ORANGE": "#FF9147", "YELLOW": "#FFD23F",
        "GOLD": "#E8B04B", "GREEN": "#3DDC97", "TEAL": "#3CCFCF", "BLUE": "#5B8CFF", "PURPLE": "#B08CFF",
        "MAROON": "#D9527F", "PINK": "#FF8BC2", "GRAY": "#8088A6", "BROWN": "#B9855E",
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
    # White on pale paper or black on midnight blue would vanish, so both mean ink.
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

    def glance(self, scene) -> None:
        now = [(m.points.sum(), m.points.shape, *m.get_fill_rgbas().flat) for t in scene.mobjects for m in t.family_members_with_points()
               if isinstance(m, manim.VMobject)]  # fmt: skip
        self.moving += now != self.last
        self.samples += 1
        self.last = now

    def look(self, scene, flat: bool) -> None:
        """Called at the end of every step, when things should have settled."""
        if not flat or self.notes:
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
                if left < -7.4 or right > 7.4 or bottom < -4.3 or up > 4.3:
                    self.notes.append(
                        f"At {scene.time:.1f}s a {type(top).__name__} runs outside the frame: x {left:.1f} to {right:.1f}, "
                        f"y {bottom:.1f} to {up:.1f}. The frame is x -7.1 to 7.1, y -4 to 4."
                    )
                    return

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
    def __init__(self, path: str, total: int, emit):
        self.file = av.open(path, "w", options={"movflags": "+faststart"})
        self.stream = self.file.add_stream("libx264", rate=FPS, options={"crf": "20", "preset": "veryfast"})
        self.stream.width, self.stream.height, self.stream.pix_fmt = WIDTH, HEIGHT, "yuv420p"
        context = self.stream.codec_context
        # Tagged as bt709 so browsers show the paper in the same colour as the page.
        context.color_range, context.colorspace, context.color_primaries, context.color_trc = 1, 1, 1, 1
        self.every = max(1, total // STILLS)
        self.count, self.emit = 0, emit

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
            self.count += 1
        self.emit(event="frame", frame=self.count)

    def close(self):
        self.file.mux(self.stream.encode(None))
        self.file.close()


def names_for(colors: dict, cue) -> dict:
    """The only globals a script ever sees."""
    safe = {n: getattr(builtins, n) for n in BUILTINS}
    space = {"__builtins__": safe | {"__build_class__": builtins.__build_class__}, "__name__": "film"}
    space |= {n: getattr(manim, n) for n in MANIM}
    space |= {n: getattr(rate_functions, n) for n in RATES}
    space |= {n: colors[n] for n in COLORS}
    return space | {"rate_functions": rate_functions, "np": np, "math": math, "random": random, "cue": cue}


CAMERAS = {"Scene": manim.Camera, "MovingCameraScene": MovingCamera, "ThreeDScene": ThreeDCamera}


def perform(program, base: str, colors: dict, sink=None, zoom: float = 1.0):
    """Run the script once. Returns (seconds, cues, how far text spills past the frame, what looks wrong)."""
    random.seed(7)
    np.random.seed(7)
    manim.config.frame_rate = FPS if sink else REHEARSAL_FPS
    film = Film(CAMERAS[base], sink)
    film.camera.frame_rate = manim.config.frame_rate
    if zoom > 1:
        film.camera.frame_width *= zoom
        film.camera.frame_height *= zoom
    cues: list[tuple[float, str]] = []

    def cue(words):
        cues.append((round(film.time, 3), str(words)[:200]))

    space = names_for(colors, cue)
    exec(program, space)  # noqa: S102 - this is the job, behind check.py and lockdown.py
    scene = next(v for v in space.values() if isinstance(v, type) and v.__module__ == "film")(renderer=film)
    spill = 1.0
    critic = Critic()
    if not sink:
        play, add_frame = film.play, film.add_frame

        def watched_play(*args, **kwargs):
            nonlocal spill
            play(*args, **kwargs)
            if base == "Scene":
                spill = max(spill, text_spill(scene))
            critic.look(scene, base == "Scene")

        def watched_frame(frame, num_frames=1):
            add_frame(frame, num_frames)
            if base != "ThreeDScene" and num_frames == 1:
                critic.glance(scene)

        film.play, film.add_frame = watched_play, watched_frame
    scene.setup()
    scene.construct()
    return film.time, cues, spill, critic.verdict()


def text_spill(scene) -> float:
    worst = 1.0
    for mobject in scene.mobjects:
        for part in mobject.get_family():
            if isinstance(part, manim.Text) and len(part.submobjects) and part.submobjects[0].get_fill_opacity() > 0:
                x = max(abs(part.get_left()[0]), abs(part.get_right()[0])) + 0.2
                y = max(abs(part.get_top()[1]), abs(part.get_bottom()[1])) + 0.2
                worst = max(worst, x / (manim.config.frame_width / 2), y / (manim.config.frame_height / 2))
    return worst


def explain(error: BaseException) -> str:
    """One line for the model: what went wrong and on which line of its script."""
    lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == "<film>"]
    where = f"Line {lines[-1]}: " if lines else ""
    hint = " Give a new VMobject its points with set_points_as_corners(points)." if "has no points" in str(error) else ""
    return f"{where}{type(error).__name__}: {error}"[:500] + hint


def main() -> None:
    job_dir, cpu_seconds, memory_mb = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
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
    # One throwaway film loads fonts, codecs and lazy imports while the process still can.
    warm = {"event": "ready"}
    try:
        manim.Text("a")
        manim.Union(manim.Circle(), manim.Square())
        Encoder(os.path.join(job_dir, "warm.mp4"), 1, lambda **_: None)(np.zeros((HEIGHT, WIDTH, 4), np.uint8), 1)
        readable = ["/usr", "/lib", "/lib64", "/etc", sys.prefix, sys.base_prefix, os.path.dirname(os.path.abspath(__file__))]
        warm |= lock_down(job_dir, readable, cpu_seconds, memory_mb)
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
        manim.Text.set_default(font="Recursive")
        manim.DecimalNumber.set_default(mob_class=manim.Text)
        manim.NumberLine.set_default(label_constructor=manim.Text)

        started = time.monotonic()
        seconds, cues, spill, verdict = perform(program, base, colors)
        if seconds < MIN_SECONDS:
            raise Rejected("Nothing moves for long enough. Use self.play(...) so the film lasts a few seconds.")
        if verdict and job.get("strict"):
            emit(event="flawed", message=verdict)
            return
        total = int(seconds * FPS)
        emit(event="rehearsed", seconds=round(seconds, 2), frames=total, cues=cues, took=round(time.monotonic() - started, 2))
        encoder = Encoder(os.path.join(job_dir, "film.mp4"), total, emit)
        seconds, cues, _, _ = perform(program, base, colors, encoder, zoom=min(spill, 1.4))
        encoder.close()
        emit(event="done", seconds=round(encoder.count / FPS, 2), cues=cues)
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
