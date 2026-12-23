import pytest

from src.check import Rejected, check

SCRIPT = """
from manim import *
import numpy as np

class Film(Scene):
    def dot(self, x):
        return Dot([x, 0, 0], color=RED)

    def construct(self):
        self.t = ValueTracker(0)
        dots = VGroup(*[self.dot(i) for i in range(5)])
        line = always_redraw(lambda: Line(ORIGIN, UP * self.t.get_value()))
        curve = ParametricFunction(lambda u: np.array([u, np.sin(u), 0]), t_range=[-PI, PI])
        label = Text(f"n = {len(dots)}")
        cue("five dots")
        self.play(LaggedStart(*[GrowFromCenter(d) for d in dots]), rate_func=rate_functions.ease_out_bounce)
        self.play(self.t.animate.set_value(2), Create(curve), Write(label))
        self.wait(1)
"""


def body(*lines: str) -> str:
    inner = "\n".join("        " + line for line in lines)
    return f"from manim import *\nclass Film(Scene):\n    def construct(self):\n{inner}\n"


GRAB = """
class Film(Scene):
    def load(self, p):
        return p

    def grab(self, p):
        return self.load(p)
"""


@pytest.mark.parametrize(
    "rest",
    [
        "    def construct(self):\n        Film.grab(np, 'x.npy')",
        "    def wait(self, p):\n        self.load(p)\n    def construct(self):\n        Film.wait(np, 'x.npy')",
        "    def construct(self):\n        Kept = Film",
        "    def take(x, /, self, p):\n        self.load(p)\n    def construct(self):\n        self.take(np, 'x.npy')",
        "    def take(x, self, p):\n        self.load(p)\n    def construct(self):\n        self.take(np, 'x.npy')",
        "    def take(x, *, self):\n        self.load(1)\n    def construct(self):\n        self.take(self=np)",
        "    def take(x, *self):\n        self.load(1)\n    def construct(self):\n        self.take(np)",
        "    x = grab(np, 'x.npy')\n    def construct(self):\n        pass",
        "    x = [grab]\n    def construct(self):\n        pass",
        "    def construct(self, g=grab):\n        g(np, 'x.npy')",
        "    def construct(self, g=lambda: grab):\n        pass",
        "    def construct(self) -> grab(np, 'x.npy'):\n        pass",
        "    def construct(self, x: grab(np, 'x.npy') = 1):\n        pass",
    ],
)
def test_a_method_never_gets_another_self(rest):
    check(GRAB + "    def construct(self):\n        grab = self.grab(1)\n        self.add(Dot(), Text(str(grab)))")
    with pytest.raises(Rejected):
        check(GRAB + rest)


@pytest.mark.parametrize(
    "line",
    [
        "self.renderer = 1",
        "self.renderer: int = 1",
        "for self.queue in [1]:\n            pass",
        "Circle().set(**{'__class__': 1})",
        "Circle(**{'color': RED})",
        "x = {**{'a': 1}}",
        "Circle().set(file_name=1)",
        "f = Circle().set\n        f(file_name=1)",
        "self.play(ApplyMethod(Circle().set, 1))",
    ],
)
def test_hidden_names_are_refused(line):
    with pytest.raises(Rejected):
        check(body(line))
    check(body("Circle().set(width=2, color=RED)", "self.speed = 2", "self.add(Dot([self.speed, 0, 0]))"))


def test_a_normal_script_passes():
    check(SCRIPT)


@pytest.mark.parametrize(
    "line",
    [
        "open('/etc/passwd')",
        "eval('1')",
        "exec('1')",
        "__import__('os')",
        "getattr(self, 'renderer')",
        "np.load('/proc/self/environ')",
        "np.fromfile('/proc/self/environ')",
        "np.savetxt('x', [1])",
        "f = np\n        f.lib",
        "().__class__.__bases__",
        "Circle.__init__.__globals__",
        "Text('{0.__init__.__globals__}'.format(Circle()))",
        "str.format('{0}', 1)",
        "self.renderer.file_writer",
        "self.renderer = 1",
        "config.media_dir",
        "ImageMobject('/etc/passwd')",
        "SVGMobject('/etc/passwd')",
        "Code('/etc/passwd')",
        "self.add_sound('x')",
        "Circle().get_image().save('x')",
        "import os",
        "from os import system",
        "global x",
        "__x = 1",
        "x = _y",
        "Circle()._y",
        "Circle(_y=1)",
        "x = 10 ** 9999999",
        "f = lambda self: self.anything",
        "self = Circle()",
        "try:\n            pass\n        except Exception as e:\n            pass",
        "with Circle() as c:\n            pass",
        "assert False",
        "del self",
        "x = (yield)",
        "x = b'1'",
    ],
)
def test_escapes_are_refused(line):
    if line == "self.renderer = 1":
        line += "\n        Circle().renderer"  # defining a name on self must not open it on other objects
    with pytest.raises(Rejected):
        check(body(line))


@pytest.mark.parametrize(
    "code",
    [
        "import math, ctypes\n" + SCRIPT,  # the old allowlist matched substrings, so this passed
        "from manim import *, os\n" + SCRIPT,
        "import numpy as math\n" + SCRIPT,
        "from manim.utils import *\n" + SCRIPT,
        SCRIPT + "\nclass Second(Scene):\n    pass",
        SCRIPT.replace("(Scene)", "(Scene, Circle)"),
        SCRIPT.replace("(Scene)", "(Circle)"),
        SCRIPT.replace("(Scene)", "(Scene, metaclass=type)"),
        SCRIPT.replace("def dot", "@staticmethod\n    def dot"),
        SCRIPT.replace("construct", "build"),
        "x = 1",
        "class Film(Scene:",
        "-" * 7000 + "1",
        "#" * 9000,
    ],
)
def test_bad_shapes_are_refused(code):
    with pytest.raises(Rejected):
        check(code)
