"""Ready-made parts for scripts: they look right, and place themselves.

Models are good at saying what a film shows and poor at coordinates, so the kit
does the coordinates. Everything here runs inside the locked-down process.
"""

import difflib
import json
from pathlib import Path

import manim as m
import numpy as np

ICONS = json.loads(Path(__file__).with_name("icons.json").read_text())
ALIASES = {
    "server": "hard-drives", "phone": "device-mobile", "call": "phone", "email": "envelope", "earth": "globe", "computer": "desktop", "water": "drop", "carbon dioxide": "cloud", "mail": "envelope",
    "mobile": "device-mobile", "smartphone": "device-mobile", "chip": "cpu", "wifi": "wifi-high", "world": "globe",
    "shop": "storefront", "store": "storefront", "plane": "airplane-tilt", "airplane": "airplane-tilt", "search": "magnifying-glass",
    "message": "chat-circle", "document": "file-text", "file": "file-text", "money bag": "coin", "cart": "shopping-cart", "ball": "soccer-ball",
    "check": "check-circle", "cross": "x-circle", "running": "person-simple-run", "book": "book-open", "building": "buildings", "food": "pizza",
    "rain": "cloud-rain", "storm": "cloud-lightning", "bolt": "lightning", "energy": "lightning", "battery": "battery-full", "bulb": "lightbulb",
    "seedling": "plant", "sprout": "plant", "router": "wifi-high", "shield": "shield-check", "mountain": "mountains", "wave": "waves",
    "bike": "bicycle", "chart": "chart-line-up", "pin": "map-pin", "box": "package", "people": "users", "virus particle": "virus",
}  # fmt: skip

# What a symbol is painted when a script leaves the colour out, or leaves it in the ink colour.
NATURAL = {
    "YELLOW": "sun star lightbulb lightning crown trophy key smiley cloud-lightning bank",
    "GREEN": "leaf plant tree tree-evergreen money check-circle battery-full recycle shield-check thumbs-up",
    "ORANGE": "fire cat carrot hard-drives storefront basketball package flame dog",
    "RED": "rocket heart heartbeat bomb x-circle warning battery-low target apple-logo parachute magnet",
    "PINK": "flower brain butterfly gift",
    "TEAL": "fish wind database cpu globe",
    "GRAY": "mountains gear factory wrench hammer anchor engine trash skull",
}
PALE = "cloud cloud-rain moon star snowflake ghost tooth egg soccer-ball dice-five skull bird envelope".split()

# Where place() can put things, as centre and room. The bands above and below belong to title and say.
SPOTS = {
    "center": (0, 0, 12.4, 5.2), "left": (-3.4, 0, 5.8, 5.2), "right": (3.4, 0, 5.8, 5.2), "top": (0, 1.5, 12.4, 2.3), "bottom": (0, -1.5, 12.4, 2.3),
    "top left": (-3.4, 1.5, 5.8, 2.3), "top right": (3.4, 1.5, 5.8, 2.3), "bottom left": (-3.4, -1.5, 5.8, 2.3),
    "bottom right": (3.4, -1.5, 5.8, 2.3), "far left": (-5, 0, 2.6, 5.2), "far right": (5, 0, 2.6, 5.2),
}  # fmt: skip

NAMES = "title say icon card cells bars swap row column place connect send network tree chart square_on scenery stand tint glow".split()


_seen: dict = {"cards": 0, "routes": {}}


def reset() -> None:
    """Forget the last run. The rehearsal and the take must come out the same."""
    _seen.update(cards=0, routes={})


def _hue(color, turn: int = 0):
    """Models often leave parts in the ink colour. Those take the next house colour instead."""
    if color is not None and m.ManimColor(color) != m.WHITE:
        return color
    return (m.BLUE, m.ORANGE, m.TEAL, m.PURPLE, m.GREEN, m.PINK)[turn % 6]


def _mix(color, amount: float):
    """The colour as a tint of the paper. Solid, so nothing behind it shows through."""
    return m.ManimColor(m.config.background_color).interpolate(m.ManimColor(color), amount)


def _text(words, size: float, color=None, width: float | None = None):
    text = m.Text(str(words) or "-", font_size=size, color=m.WHITE if color is None else color)
    if width and text.width > width:
        text.scale_to_fit_width(width)
    return text


def _flat(items) -> list:
    if len(items) == 1 and isinstance(items[0], (list, tuple, m.VGroup, m.Group)) and not isinstance(items[0], (Part, Icon)):
        return list(items[0])
    return list(items)


class Part(m.VGroup):
    """A box or circle with something on it. box takes the colour, label is the text.

    Plain set_color, set_fill and Indicate would paint over the text, and they are
    what models reach for first, so here they colour the box only.
    """

    def __init__(self, box=None, *rest, label=None, **kwargs):
        # Before super(), which already sets colours.
        self.box, self.label = None, label
        super().__init__(*([box] if box else []), *rest, **kwargs)
        self.box = box

    def set_fill(self, color=None, opacity=None, family=True):
        if color is None or self.box is None:
            return super().set_fill(color, opacity, family)
        solid = self.box.get_stroke_width() == 0
        self.box.set_fill(color if solid else _mix(color, 0.45), 1)
        return self

    def set_stroke(self, color=None, *args, **kwargs):
        if color is None or self.box is None:
            return super().set_stroke(color, *args, **kwargs)
        if self.box.get_stroke_width() > 0:
            self.box.set_stroke(color, *args, **kwargs)
        return self


class Icon(m.VGroup):
    """A symbol in two tones of one colour. A new colour keeps both tones."""

    def __init__(self, layers=(), tones=(), **kwargs):
        self.tones = []
        super().__init__(*layers, **kwargs)
        self.tones = list(tones)

    def set_fill(self, color=None, opacity=None, family=True):
        if color is None or not self.tones:
            return super().set_fill(color, opacity, family)
        for layer, tone in zip(self.submobjects, self.tones, strict=False):
            layer.set_fill(_mix(color, tone), opacity)
        return self


def _paint(box, color):
    return box.set_fill(_mix(color, 0.28), 1).set_stroke(color, 4)


def title(words):
    return _text(words, 40, width=12).move_to([0, 3.35, 0])


def say(scene, words):
    """Swap the caption under the picture. An empty string clears it."""
    old = getattr(scene, "caption", None)
    new = None
    if str(words).strip():
        text = _text(words, 30, width=12)
        # On its own plate and above everything, so nothing can cover it. On plain paper the plate does not show.
        plate = m.RoundedRectangle(width=text.width + 0.6, height=text.height + 0.35, corner_radius=0.2, stroke_width=0)
        new = m.VGroup(plate.set_fill(m.config.background_color, 1), text).move_to([0, -3.35, 0]).set_z_index(50)
    scene.caption = new
    # One after the other: two captions fading through each other cannot be read.
    if old is not None and old in scene.mobjects:
        scene.play(m.FadeOut(old), run_time=0.2)
    if new:
        scene.play(m.FadeIn(new, shift=0.12 * m.UP), run_time=0.35)


def icon(name, color=None, size=1.8):
    key = str(name).lower().strip().replace("_", "-")
    key = ALIASES.get(key, key.replace(" ", "-"))
    if key not in ICONS:
        close = difflib.get_close_matches(key, ICONS, 1, 0.75)
        if not close:
            raise ValueError(f"There is no icon '{name}'. Draw it from shapes instead.")
        key = close[0]
    if color is None or (m.ManimColor(color) == m.WHITE and key not in PALE):
        color = getattr(m, next((hue for hue, names in NATURAL.items() if key in names.split()), "BLUE"))
    layers, tones = [], []
    for opacity, points in ICONS[key]:
        flat = np.array(points).reshape(-1, 2)
        tones.append(1 if opacity == 1 else 0.4)
        shape = m.VMobject(stroke_width=0, fill_opacity=1, fill_color=_mix(color, tones[-1]))
        shape.points = np.column_stack([flat, np.zeros(len(flat))])
        layers.append(shape)
    return Icon(layers, tones).scale(size)


def card(words="", color=None, icon=None, width=None, height=None):
    """A rounded box with a label, and an icon above it if one is named."""
    color = _hue(color, _seen["cards"])
    _seen["cards"] += 1
    label = _text(words, 30, width=(width - 0.5) if width else 3.4) if str(words).strip() else None
    parts = [globals()["icon"](icon, color, 1.1)] if icon else []
    inner = m.VGroup(*parts, *([label] if label else [])).arrange(m.DOWN, buff=0.22)
    w, h = max(width or 0, inner.width + 0.7, 1.6), max(height or 0, inner.height + 0.6, 1.0)
    box = _paint(m.RoundedRectangle(width=w, height=h, corner_radius=0.22), color)
    return Part(box, *inner.move_to(box), label=label)


def cells(values, color=None, size=None):
    """A row of joined squares, one per value."""
    values = list(values)
    size = size or min(1.25, 12 / max(len(values), 1))
    out = m.VGroup()
    for v in values:
        box = _paint(m.RoundedRectangle(width=size, height=size, corner_radius=0.12), _hue(color))
        label = _text(v, 34 * size / 1.25, width=size * 0.75).move_to(box)
        out.add(Part(box, label, label=label))
    return out.arrange(m.RIGHT, buff=0.1)


def bars(values, color=None, labels=None, height=3.8, width=None):
    """Bars on one floor, each with its value on top. bars[i] is a bar with its label."""
    values = [float(v) for v in values]
    names = [str(x) for x in labels] if labels else [f"{v:g}" for v in values]
    hues = [m.BLUE, m.TEAL, m.GREEN, m.YELLOW, m.ORANGE, m.RED, m.PURPLE, m.PINK]
    order = sorted(set(values))
    slot = min(1.5, (width or 11) / max(len(values), 1))
    top = max([abs(v) for v in values] + [1e-6])
    out = m.VGroup()
    for i, (v, name) in enumerate(zip(values, names, strict=False)):
        tall = max(abs(v) / top * height, 0.08)
        hue = color if color is not None else hues[order.index(v) * len(hues) // len(order)]
        box = m.RoundedRectangle(width=slot * 0.74, height=tall, corner_radius=min(0.1, tall / 2.1), stroke_width=0, fill_color=hue, fill_opacity=1)
        box.move_to([i * slot, tall / 2, 0])
        label = _text(name, 28, width=slot * 0.9).next_to(box, m.UP, buff=0.14)
        out.add(Part(box, label, label=label))
    return out.move_to(m.ORIGIN)


def swap(a, b):
    """The two trade places along the floor."""
    ax, bx = a.get_x(), b.get_x()
    return m.AnimationGroup(a.animate.set_x(bx), b.animate.set_x(ax))


def _lay(items, direction, gap):
    items = _flat(items)
    # Bars keep standing on one floor.
    standing = direction is m.RIGHT and items and all(isinstance(i, Part) and i.box and i.box.get_stroke_width() == 0 for i in items)
    group = m.VGroup(*items).arrange(direction, buff=gap, **({"aligned_edge": m.DOWN} if standing else {}))
    # Too long: close the gaps before shrinking the things themselves.
    if standing or len(items) < 2:
        spare = 0
    else:
        spare = (group.width - 12.4 if direction is m.RIGHT else group.height - 5.2) / (len(items) - 1)
    if 0 < spare:
        group.arrange(direction, buff=max(min(gap, 0.7), gap - spare))
    if group.width > 12.4 or group.height > 5.2:
        group.scale(min(12.4 / group.width, 5.2 / group.height))
    return group


def row(*items, gap=1.0):
    return _lay(items, m.RIGHT, gap)


def column(*items, gap=0.6):
    return _lay(items, m.DOWN, gap)


def place(thing, where="center", grow=False):
    """Move to a named part of the frame and shrink to fit it."""
    key = str(where).lower().replace("centre", "center").replace("-", " ").replace("_", " ").strip()
    if key not in SPOTS:
        raise ValueError(f"place() knows these spots: {', '.join(SPOTS)}.")
    x, y, w, h = SPOTS[key]
    fit = min(w / max(thing.width, 1e-6), h / max(thing.height, 1e-6))
    if fit < 1 or grow:
        thing.scale(fit)
    return thing.move_to([x, y, 0])


def _edge(thing, toward, gap: float):
    """The point on the outline of a thing that faces another point."""
    if not isinstance(thing, m.Mobject):
        return np.array(thing, dtype=float)
    body = getattr(thing, "box", None) or thing
    c = body.get_center()
    d = np.array(toward, dtype=float) - c
    d[2] = 0
    far = np.linalg.norm(d)
    if far < 1e-6:
        return c
    d /= far
    if isinstance(body, m.Circle):
        reach = body.width / 2
    else:
        reach = min(body.width / 2 / max(abs(d[0]), 1e-6), body.height / 2 / max(abs(d[1]), 1e-6))
    return c + d * min(reach + gap, far)


def _middle(thing):
    return thing.get_center() if isinstance(thing, m.Mobject) else np.array(thing, dtype=float)


def connect(a, b, words="", color=None, curve=0.0, gap=0.15, arrow=True):
    """An arrow from the edge of a to the edge of b, with an optional label beside it."""
    color = m.GRAY if color is None else color
    start, end = _edge(a, _middle(b), gap), _edge(b, _middle(a), gap)
    # A long curve back would cut through whatever stands between, so it leaves from the top or bottom and arches over.
    if curve and abs(end[0] - start[0]) > 4.5 and isinstance(a, m.Mobject) and isinstance(b, m.Mobject):
        up = m.UP if (end[0] < start[0]) == (curve > 0) else m.DOWN
        start, end = (x.get_critical_point(up) + gap * up for x in (a, b))
        curve = np.sign(curve) * max(abs(curve), 1.3 if up is m.UP else 1.1)
    if np.linalg.norm(end - start) < 0.05:
        end = start + np.array([0.05, 0, 0])
    line = m.ArcBetweenPoints(start, end, angle=curve or 1e-4, color=color, stroke_width=5)
    _seen["routes"][id(a), id(b)] = (a, b, line.copy())
    if arrow:
        line.add_tip(tip_length=0.24, tip_width=0.24)
    if not str(words).strip():
        return line
    along = end - start
    side = np.array([-along[1], along[0], 0]) / np.linalg.norm(along)
    # On the outside of a curve, or above a straight line.
    if curve > 0 or (not curve and (side[1] < 0 or (abs(side[1]) < 1e-6 and side[0] < 0))):
        side = -side
    label = _text(words, 24, width=max(np.linalg.norm(along) * 0.95, 1.2) if abs(along[0]) > abs(along[1]) else None)
    away = abs(side[0]) * label.width / 2 + abs(side[1]) * label.height / 2 + 0.15
    label.move_to(line.point_from_proportion(0.5) + side * away)
    return Part(line, label, label=label)


def send(scene, a, b, words="", color=None, run_time=1.0):
    """A glowing dot, or a small tag if there are words, travels from a to b."""
    color = m.ORANGE if color is None else color
    start, end = _edge(a, _middle(b), 0.1), _edge(b, _middle(a), 0.1)
    if str(words).strip():
        text = _text(words, 22)
        box = _paint(m.RoundedRectangle(width=text.width + 0.35, height=text.height + 0.3, corner_radius=0.14), color)
        dot = m.VGroup(box, text.move_to(box))
    else:
        dot = glow(m.Dot(radius=0.13, color=color), color)
    # Along the arrow, if there is one from a to b.
    _, _, path = _seen["routes"].get((id(a), id(b)), (a, b, m.Line(start, end)))
    dot.move_to(path.get_start()).set_z_index(5)
    scene.play(m.FadeIn(dot, scale=0.4), run_time=0.25)
    scene.play(m.MoveAlongPath(dot, path), run_time=run_time)
    scene.play(m.FadeOut(dot, scale=0.4), run_time=0.25)


class Network(m.VGroup):
    """Circles joined by lines. vertices[name] is a circle, edges[(a, b)] a line."""

    def __init__(self, points: dict, edges, color, radius: float, arrow: bool, **kwargs):
        super().__init__(**kwargs)
        self.vertices, self.edges = {}, {}
        for name, point in points.items():
            box = _paint(m.Circle(radius=radius), color)
            label = _text(name, 32 * radius / 0.5, width=radius * 1.5)
            self.vertices[name] = Part(box, label, label=label).move_to(point)
        for a, b in edges:
            line = connect(self.vertices[a], self.vertices[b], color=m.GRAY, gap=0.08 if arrow else 0, arrow=arrow)
            self.edges[(a, b)] = self.edges[(b, a)] = line
            self.add(line)
        self.add(*self.vertices.values())


def network(nodes, edges=(), layout="circle", color=None, arrow=False):
    nodes, edges = list(nodes), [tuple(e)[:2] for e in edges]
    for name in [n for e in edges for n in e]:
        if name not in nodes:
            nodes.append(name)
    radius = 0.5 if len(nodes) <= 9 else 0.38
    if isinstance(layout, dict):
        points = {n: np.array([*layout.get(n, (0, 0)), 0, 0], dtype=float)[:3] * [1, 1, 0] for n in nodes}
    elif layout == "row":
        gap = min(2.4, 11 / max(len(nodes) - 1, 1))
        points = {n: np.array([(i - (len(nodes) - 1) / 2) * gap, 0, 0]) for i, n in enumerate(nodes)}
    else:
        turn = [np.pi / 2 - 2 * np.pi * i / len(nodes) for i in range(len(nodes))]
        points = {n: np.array([2.9 * np.cos(t), 2.1 * np.sin(t), 0]) for n, t in zip(nodes, turn, strict=True)}
    return Network(points, edges, _hue(color), radius, arrow)


def tree(edges, color=None, root=None):
    """edges as (parent, child) pairs. A binary tree of numbers is laid out in sorted order, left to right."""
    edges = [tuple(e)[:2] for e in edges]
    children: dict = {}
    for a, b in edges:
        children.setdefault(a, []).append(b)
    if root is None:
        below = {b for _, b in edges}
        root = next((a for a, _ in edges if a not in below), edges[0][0] if edges else 0)
    depth, stack = {root: 0}, [root]
    while stack:
        node = stack.pop()
        for child in children.get(node, []):
            if child not in depth:
                depth[child] = depth[node] + 1
                stack.append(child)
    across: dict = {}
    if all(isinstance(n, (int, float)) for n in depth) and all(len(c) <= 2 for c in children.values()):
        across = {n: float(i) for i, n in enumerate(sorted(depth))}
    else:
        leaves = [0.0]

        def spread(node, seen):
            below = [c for c in children.get(node, []) if depth[c] == depth[node] + 1 and c not in seen]
            seen.update(below)
            for c in below:
                spread(c, seen)
            if below:
                across[node] = sum(across[c] for c in below) / len(below)
            else:
                across[node] = leaves[0]
                leaves[0] += 1

        spread(root, {root})
    wide, deep = max(across.values()) - min(across.values()), max(depth.values())
    dx, dy = min(1.9, 11.4 / max(wide, 1)), min(1.6, 4.4 / max(deep, 1))
    points = {n: np.array([across[n] * dx, -depth[n] * dy, 0]) for n in depth}
    middle = (np.max(list(points.values()), axis=0) + np.min(list(points.values()), axis=0)) / 2
    radius = min(0.5, dy * 0.36, max(dx * 0.44, 0.25))
    kept = [(a, b) for a, b in edges if a in points and b in points]
    return Network({n: p - middle for n, p in points.items()}, kept, _hue(color), radius, False)


def chart(x_range, y_range, x_label="", y_label="", width=10.0, height=4.6):
    """Quiet axes with names at their ends. Use axes.plot and axes.c2p on the result."""

    def steps(r):
        r = [float(v) for v in r]
        if len(r) > 2:
            return r[:3]
        rough = (r[1] - r[0]) / 6
        base = 10 ** np.floor(np.log10(max(rough, 1e-9)))
        return [*r, float(base * next(k for k in (1, 2, 5, 10) if k * base >= rough))]

    look = {"color": m.GRAY, "stroke_width": 3, "include_ticks": False, "tip_width": 0.18, "tip_height": 0.18}
    axes = m.Axes(x_range=steps(x_range), y_range=steps(y_range), x_length=width, y_length=height, axis_config=look)
    axes.num_sampled_graph_points_per_tick = 60  # The usual 10 makes a wave lopsided.
    if str(x_label).strip():
        axes.add(_text(x_label, 24, m.GRAY).next_to(axes.x_axis.get_end(), m.DOWN, buff=0.25).shift(0.3 * m.LEFT))
    if str(y_label).strip():
        axes.add(_text(y_label, 24, m.GRAY).next_to(axes.y_axis.get_end(), m.RIGHT, buff=0.25))
    return axes.move_to(m.ORIGIN)


def square_on(p, q, shape, words="", color=None):
    """A square on the side from p to q, on the outer side of a shape, with a label in it."""
    p, q = (np.array([*point, 0, 0], dtype=float)[:3] for point in (p, q))
    out = np.array([p[1] - q[1], q[0] - p[0], 0])
    if np.dot(out, shape.get_center_of_mass() - p) > 0:
        out = -out
    box = _paint(m.Polygon(p, q, q + out, p + out), m.BLUE if color is None else color)
    if not str(words).strip():
        return Part(box)
    label = _text(words, 36, width=np.linalg.norm(q - p) * 0.8).move_to(box)
    return Part(box, label, label=label)


SCENES = {  # sky, ground, how bright the stars are
    "day": ("#3F8FD9", "#3E8E5A", 0), "sunset": ("#D9663F", "#4A5A4A", 0), "night": ("#131A3A", "#1E3A34", 0.9),
    "sea": ("#3F8FD9", "#15588F", 0), "night sea": ("#131A3A", "#0E2C4D", 0.9), "space": ("#0C0D1A", "#0C0D1A", 1),
    "desert": ("#4C9BDB", "#C9924E", 0), "snow": ("#7FA6C9", "#DCE6EE", 0),
}  # fmt: skip
FLOOR = -1.7


def scenery(kind="day"):
    """A full backdrop with its ground at y = -1.7. All kinds share one build, so Transform turns day into night."""
    key = str(kind).lower().strip()
    if key not in SCENES:
        raise ValueError(f"scenery() knows: {', '.join(SCENES)}.")
    sky, ground, bright = SCENES[key]
    rng = np.random.default_rng(4)
    stars = m.VGroup(*[
        m.Dot([x, y, 0], radius=r, color="#FFFFFF", fill_opacity=bright * a)
        for x, y, r, a in zip(rng.uniform(-7, 7, 60), rng.uniform(-3.9 if key == "space" else -1.2, 3.9, 60), rng.uniform(0.012, 0.035, 60), rng.uniform(0.4, 1, 60), strict=True)
    ])  # fmt: skip
    back = m.Rectangle(width=14.4, height=8.2, stroke_width=0, fill_color=sky, fill_opacity=1)
    floor = m.Rectangle(width=14.4, height=4.1 + FLOOR, stroke_width=0, fill_color=ground, fill_opacity=1)
    floor.move_to([0, FLOOR, 0], aligned_edge=m.UP)
    return m.VGroup(back, stars, floor).set_z_index(-10)


def stand(thing, x=0.0):
    """Put a thing on the ground of the scenery."""
    return thing.move_to([float(x), FLOOR, 0], aligned_edge=m.DOWN)


def tint(thing, color, run_time=0.6):
    """Change the colour of a card, cell, bar or circle and leave its text alone."""
    if isinstance(thing, m.VGroup) and not isinstance(thing, Part) and any(isinstance(p, Part) for p in thing):
        return m.AnimationGroup(*[tint(p, color, run_time) for p in thing if isinstance(p, Part)])
    # The whole part, never its box alone: a scene redraws what moves on top, which would cover the text.
    return thing.animate(run_time=run_time).set_color(color)


def glow(thing, color=None):
    """The thing with a soft light around it. For suns, lamps and sparks."""
    color = thing.get_color() if color is None else color
    reach = max(thing.width, thing.height) / 2
    rings = [
        m.Circle(radius=reach * (1 + 0.16 * k), stroke_width=0, fill_color=color, fill_opacity=0.07).move_to(thing) for k in range(8, 0, -1)
    ]
    return m.VGroup(*rings, thing)
