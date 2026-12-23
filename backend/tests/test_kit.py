"""The kit is drawn for real, because its whole job is to look right."""

import sys
from pathlib import Path

import numpy as np
import pytest

manim = pytest.importorskip("manim")
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))
import check  # noqa: E402
import kit  # noqa: E402
import stage  # noqa: E402

manim.config.media_dir = "/tmp/kit"
manim.config.verbosity = "CRITICAL"
manim.config.background_color = "#222225"


def play(body: str, scene: str = "Scene"):
    code = f"class Film({scene}):\n    def construct(self):\n" + "".join(f"        {line}\n" for line in body.strip().splitlines())
    tree = check.check(code)
    base = tree.body[0].bases[0].id
    return stage.perform(compile(tree, "<film>", "exec"), base, stage.palette("night"))


def test_the_kit_and_the_allowlist_agree():
    assert set(kit.NAMES) == check.KIT
    assert all(callable(getattr(kit, name)) for name in kit.NAMES)


def test_every_icon_draws():
    for name in kit.ICONS:
        assert kit.icon(name, manim.RED, 2).height <= 2.01
    assert all(target in kit.ICONS for target in kit.ALIASES.values())


def test_icons_by_other_names():
    assert kit.icon("server").width > 0
    assert kit.icon("Magnifying Glass").width > 0
    with pytest.raises(ValueError, match="no icon"):
        kit.icon("zebra crossing")


def test_colouring_a_part_leaves_its_text_readable():
    cell = kit.cells([7])[0]
    before = cell.label.get_fill_color()
    for change in (lambda: cell.set_color(manim.YELLOW), lambda: cell.set_fill(manim.RED, 1), lambda: kit.cells([1, 2]).set_color(manim.RED)):
        change()
        assert cell.label.get_fill_color() == before
    assert cell.box.get_stroke_color() == manim.YELLOW
    cell.set_opacity(0.3)
    assert cell.label.get_fill_opacity() == pytest.approx(0.3)


def test_tint_moves_the_whole_part_so_its_text_stays_on_top():
    cell = kit.cells([7])[0]
    assert kit.tint(cell, manim.RED).mobject is cell


def test_a_wide_row_closes_its_gaps_first():
    cards = [kit.card(name, icon="server") for name in ("One", "Two", "Three")]
    height = cards[0].height
    assert kit.row(*cards, gap=5).width <= 12.41 and cards[0].height == pytest.approx(height)


def test_an_icon_keeps_two_tones():
    sun = kit.icon("sun", manim.YELLOW).set_color(manim.RED)
    assert len({part.get_fill_color().to_hex() for part in sun}) == 2


def test_arrows_stop_at_the_edges():
    a, b = kit.row(kit.card("One"), kit.card("Two"), gap=3)
    arrow = kit.connect(a, b)
    assert a.get_right()[0] < arrow.get_left()[0] < arrow.get_right()[0] < b.get_left()[0]
    assert kit.connect(a, a).width >= 0


def test_a_search_tree_reads_left_to_right():
    t = kit.tree([(8, 3), (8, 10), (3, 1), (3, 6)])
    assert sorted(t.vertices, key=lambda n: t.vertices[n].get_x()) == [1, 3, 6, 8, 10]
    assert t.edges[(8, 3)] is t.edges[(3, 8)]


@pytest.mark.parametrize("edges", [[("a", "b"), ("a", "c"), ("a", "d")], [("a", "b"), ("b", "a")], [(1, 2)], []])
def test_odd_trees_still_draw(edges):
    assert np.isfinite(kit.tree(edges).get_center()).all()


def test_day_turns_into_night():
    seconds, _, critic = play('''
back = scenery("day")
self.add(back)
houses = [stand(icon("house", ORANGE, 1.6), x) for x in (-4, 0, 4)]
self.play(LaggedStart(*[FadeIn(h, shift=0.3 * UP) for h in houses]))
say(self, "Night falls")
self.play(Transform(back, scenery("night")), run_time=2)
''')
    assert seconds > 3 and not critic.notes and critic.framing() == (1.0, 0.0, 0.0)
    assert {len(kit.scenery(k).get_family()) for k in kit.SCENES} == {64}


def test_things_fit():
    wide = kit.row([kit.card("A rather long label", icon="gear") for _ in range(9)])
    assert wide.width <= 12.41
    assert kit.place(kit.bars(range(1, 30)), "left").width <= 5.81
    with pytest.raises(ValueError, match="knows these spots"):
        kit.place(manim.Circle(), "over there")


def test_squares_point_away_from_the_triangle():
    a, b, c = [0, 0, 0], [2, 0, 0], [0, 1.5, 0]
    triangle = manim.Polygon(a, b, c)
    below, left, slope = (kit.square_on(p, q, triangle, "x²") for p, q in ((a, b), (c, a), (b, c)))
    assert below.get_top()[1] == pytest.approx(0) and left.get_right()[0] == pytest.approx(0)
    assert slope.box.get_center()[0] > 1 and slope.box.get_center()[1] > 0.75


def test_a_film_with_every_part():
    seconds, cues, critic = play('''
t = title("Everything")
a, b = card("Phone", BLUE, icon="phone"), card("Server", ORANGE, icon="server")
row(a, b, gap=5)
cue("all")
self.play(FadeIn(t), FadeIn(a), FadeIn(b))
say(self, "one")
say(self, "two")
send(self, a, b, "hello")
send(self, a, b)
self.play(Create(connect(a, b, "asks", curve=0.5)), tint(a, GREEN), Indicate(b))
self.play(*[FadeOut(x) for x in self.mobjects])
say(self, "")
c = cells([3, 1, 2])
self.play(FadeIn(c))
self.play(swap(c[0], c[2]))
self.play(tint(c, RED), c[1].animate.set_color(YELLOW))
self.remove(*self.mobjects)
axes = chart([0, 5], [0, 25], "time", "speed")
self.play(Create(axes), Create(axes.plot(lambda x: x * x, color=GREEN)), FadeIn(glow(Dot(color=YELLOW))))
''')
    assert seconds > 5 and cues == [(0, "all")] and not critic.notes


def test_only_numpy_may_look_itself_up():
    import numpy.linalg

    assert stage._import("numpy") is np and stage._import("numpy.linalg", fromlist=["norm"]) is numpy.linalg
    for name in ("os", "numpy_evil", "numpy.not_loaded", "manim"):
        with pytest.raises(ImportError):
            stage._import(name)


def test_play_forgives_common_slips():
    seconds, _, _ = play('''
c = Circle()
self.play(c)
self.play(c.shift(UP))
self.play(Create(Square()), Wait(0))
self.play(FadeIn(Dot(), run_time=0))
''')
    assert seconds > 2


def test_each_animation_keeps_its_own_speed():
    seconds, _, _ = play("self.play(Rotate(Square(), run_time=2), Rotate(Circle(), run_time=4), run_time=9)")
    assert seconds == pytest.approx(4)
    assert play("self.play(Create(Circle()), run_time=3)")[0] == pytest.approx(3)


def test_bars_share_a_floor():
    b = kit.row(kit.bars([3, 1, 4]), gap=0.8)
    assert len({round(x.get_bottom()[1], 3) for x in b}) == 1


def test_moving_the_camera_picks_the_right_scene():
    assert play("self.play(self.camera.frame.animate.scale(0.5))\nself.play(Create(Circle()))")[0] == 2


def test_the_camera_fits_the_picture():
    small = play("self.play(Create(Circle(radius=0.5).move_to([4, 0, 0])))")[2].framing()
    assert small[0] == pytest.approx(0.72) and small[1] == pytest.approx(4, abs=0.1)
    tall = play("self.play(Create(Rectangle(width=2, height=9.4)))")[2]
    assert tall.framing()[0] > 1.2 and not tall.notes
    swing = play("bob = Dot([3, 0, 0], radius=0.5)\nself.play(Rotate(bob, angle=PI, about_point=ORIGIN), run_time=2)")[2].framing()
    assert abs(swing[1]) < 0.1
    sky = play("self.play(FadeIn(Rectangle(width=14.3, height=8.1, fill_opacity=1)), FadeIn(Circle()))")[2]
    assert sky.framing() == (1.0, 0.0, 0.0)
    assert play("self.play(FadeIn(Circle().shift(9 * UP)))\nself.play(Create(Circle(radius=8)))")[2].notes


def test_key_moments():
    assert stage.key_moments([1, 2], 3) == [1, 2, 3]
    assert stage.key_moments([k / 2 for k in range(1, 40)], 20) == [1, 7.5, 13.5, 20]


def test_a_row_too_wide_for_its_backdrop_is_noticed():
    back = "self.play(FadeIn(Rectangle(width=14.3, height=8.1, fill_opacity=1)))\n"
    assert play(back + "self.play(FadeIn(cells(range(9)).arrange(RIGHT, buff=0.9)))")[2].notes
    assert not play(back + "self.play(FadeIn(cells(range(9))))")[2].notes
