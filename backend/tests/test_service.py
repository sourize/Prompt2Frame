"""The API and the job states, with a scripted model. Renders are real where a test is marked so."""

import asyncio
import json
import sys
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from src import jobs, writer
from src.app import Limiter, create_app
from src.jobs import Broken, Flawed, Studio, align

GOOD = """from manim import *
class Film(Scene):
    def construct(self):
        cue("a red dot")
        d = Dot(color=RED, radius=1)
        self.play(GrowFromCenter(d), run_time=0.6)
        cue("slides right")
        self.play(d.animate.shift(RIGHT * 3), run_time=0.6)
        self.wait(0.3)
"""


class FakeWriter:
    calls_left = 100

    def __init__(self, *answers):
        self.answers, self.chats = list(answers), []
        self.verdicts, self.seen = [], []

    async def write(self, chat):
        self.chats.append(chat)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def review(self, prompt, sheet):
        self.seen.append(sheet)
        return self.verdicts.pop(0) if self.verdicts else ""


class FakePerformer:
    walls = {"seccomp": True, "landlock": True}
    failures: list[Exception] = []
    strict: list[bool] = []
    gate: asyncio.Event | None = None

    async def start(self): ...

    async def close(self): ...

    async def perform(self, job, code, strict=False):
        FakePerformer.strict.append(strict)
        job.state, job.frames, job.frame = "drawing", 60, 12
        job.stills.append((12, "abcd"))
        if FakePerformer.failures:
            raise FakePerformer.failures.pop(0)
        if FakePerformer.gate:
            await FakePerformer.gate.wait()
        job.film.write_bytes(b"0000ftyp")
        job.seconds, job.beats, job.sheet = 2.0, align(job.prompt, [], 2), "sheet"


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "FILMS", tmp_path)
    monkeypatch.setenv("GROQ_API_KEY", "test")
    FakePerformer.failures, FakePerformer.strict, FakePerformer.gate = [], [], None


def serve(*answers, performer=FakePerformer, limits=((100, 60),)):
    fake = FakeWriter(*answers)
    return TestClient(create_app(Studio(fake, performer), list(limits))), fake


def finish(client, job_id, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        view = client.get(f"/jobs/{job_id}").json()
        if view["state"] in ("done", "failed"):
            return view
        time.sleep(0.02)
    raise AssertionError(view)


def test_a_sentence_becomes_a_film():
    client, _ = serve(GOOD)
    with client:
        r = client.post("/jobs", json={"prompt": " a red dot  slides right "})
        assert r.status_code == 202 and r.json()["prompt"] == "a red dot slides right"
        view = finish(client, r.json()["id"])
        assert view["state"] == "done" and view["script"] == GOOD and len(view["beats"]) == 5
        film = client.get(f"/jobs/{view['id']}/film.mp4")
        assert film.headers["content-type"] == "video/mp4"
        assert client.get(f"/jobs/{view['id']}/film.mp4", headers={"Range": "bytes=0-3"}).status_code == 206


def test_the_error_goes_back_to_the_model():
    FakePerformer.failures = [Broken("Line 5: NameError: oops")]
    client, fake = serve("from manim import *\nimport os", GOOD, GOOD)
    with client:
        view = finish(client, client.post("/jobs", json={"prompt": "a dot"}).json()["id"])
    assert view["state"] == "done" and view["attempt"] == 3
    assert "Only 'from manim import *'" in fake.chats[1][1]["content"]
    assert "NameError: oops" in fake.chats[2][1]["content"]


def test_a_plain_looking_film_beats_no_film():
    FakePerformer.failures = [Flawed("Two labels overlap."), Broken("worse"), Broken("worse still")]
    first, second = GOOD, GOOD + "# second"
    client, _ = serve(first, second, second)
    with client:
        view = finish(client, client.post("/jobs", json={"prompt": "a dot"}).json()["id"])
    assert view["state"] == "done" and view["script"] == first
    assert FakePerformer.strict == [True, True, False, False]


def test_a_film_that_looks_wrong_is_made_again_once():
    second = GOOD + "# second"
    client, fake = serve(GOOD, second)
    fake.verdicts = ["The dot is upside down.", "Still not great."]
    with client:
        view = finish(client, client.post("/jobs", json={"prompt": "a dot"}).json()["id"])
    assert (view["state"], view["attempt"], view["script"]) == ("done", 2, second)
    assert view["note"] == "The dot is upside down." and view["note"] in fake.chats[1][1]["content"]
    assert fake.seen == ["sheet"]


@pytest.mark.parametrize("next_answer", ["import os", writer.Busy(90)])
def test_the_first_cut_is_kept_if_the_second_fails(next_answer):
    client, fake = serve(GOOD, next_answer)
    fake.verdicts = ["The dot is missing."]
    with client:
        view = finish(client, client.post("/jobs", json={"prompt": "a dot"}).json()["id"])
        assert (view["state"], view["script"], view["error"]) == ("done", GOOD, None)
        assert client.get(f"/jobs/{view['id']}/film.mp4").status_code == 200


@pytest.mark.parametrize(
    ("status", "said", "verdict"),
    [(200, "OK", ""), (200, "REDO: The rocket points down.", "The rocket points down."), (200, "", ""), (429, "", ""), (500, "", "")],
)
def test_the_review_only_speaks_up_about_faults(status, said, verdict):
    w, calls = groq((status, said))
    assert asyncio.run(w.review("a rocket", "abcd")) == verdict
    assert calls == [writer.EYES]


def test_no_picture_no_review():
    w, calls = groq((200, "REDO: x"))
    assert asyncio.run(w.review("a rocket", "")) == "" and calls == []


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        ("import os", "script"),
        (writer.Declined("That is a question."), "declined"),
        (writer.Busy(90), "busy"),
        (writer.Unavailable("x"), "unavailable"),
        (RuntimeError("secret detail"), "internal"),
    ],
)
def test_failures_say_what_happened(answer, code):
    client, _ = serve(answer)
    with client:
        view = finish(client, client.post("/jobs", json={"prompt": "a dot"}).json()["id"])
    assert view["error"]["code"] == code and "secret" not in json.dumps(view)


def test_a_repeat_is_free_and_an_edit_builds_on_the_last_script():
    client, fake = serve(GOOD, limits=((2, 60),))
    with client:
        first = finish(client, client.post("/jobs", json={"prompt": "a red dot"}).json()["id"])
        again = client.post("/jobs", json={"prompt": "A red  dot"})
        assert again.status_code == 200 and again.json()["id"] == first["id"]
        edit = client.post("/jobs", json={"prompt": "a blue dot", "from": first["id"]})
        finish(client, edit.json()["id"])
        assert "a red dot" in fake.chats[1][1]["content"] and GOOD in fake.chats[1][1]["content"]
        r = client.post("/jobs", json={"prompt": "a green dot"})
        assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_the_queue_shows_places_and_fills_up():
    client, _ = serve(GOOD)
    with client:
        FakePerformer.gate = client.portal.call(asyncio.Event)
        ids = [client.post("/jobs", json={"prompt": f"dot number {i}"}).json()["id"] for i in range(1)]
        while client.get(f"/jobs/{ids[0]}").json()["state"] != "drawing":
            time.sleep(0.01)
        ids += [client.post("/jobs", json={"prompt": f"another dot {i}"}).json()["id"] for i in range(jobs.MAX_QUEUE)]
        assert client.get(f"/jobs/{ids[-1]}").json()["ahead"] == jobs.MAX_QUEUE
        assert client.post("/jobs", json={"prompt": "one too many"}).status_code == 503
        first = client.get(f"/jobs/{ids[0]}").json()
        assert first["stills"] == [{"frame": 12, "jpeg": "abcd"}] and first["script"] == ""
        assert client.get(f"/jobs/{ids[0]}?since=12").json()["stills"] == []
        client.portal.call(FakePerformer.gate.set)
        assert finish(client, ids[-1])["state"] == "done"


def test_bad_requests():
    client, _ = serve(GOOD)
    with client:
        assert client.post("/jobs", json={"prompt": "x" * 301}).status_code == 422
        assert client.post("/jobs", json={"prompt": " \x00 "}).status_code == 422
        assert client.post("/jobs", content=b"{" + b" " * 9000).status_code == 413
        assert client.get("/jobs/..%2f..%2fetc%2fpasswd/film.mp4").status_code == 404
        assert client.get("/jobs/nope/film.mp4").status_code == 404
        assert client.get("/docs").status_code == 404
        assert "access-control-allow-origin" not in client.get("/health", headers={"Origin": "https://evil.test"}).headers


def test_visitors_cannot_pretend_to_be_someone_else(monkeypatch):
    monkeypatch.setenv("PROXY_SECRET", "s3")
    client, _ = serve(GOOD, limits=((1, 60),))

    def ask(n, **headers):
        return client.post("/jobs", json={"prompt": f"dot {n}"}, headers=headers).status_code

    with client:
        assert ask(1, **{"x-forwarded-for": "9.9.9.1, 5.5.5.5"}) == 202
        assert ask(2, **{"x-forwarded-for": "9.9.9.2, 5.5.5.5"}) == 429
        assert ask(3, **{"x-forwarded-for": "5.5.5.5", "x-visitor-ip": "7.7.7.7", "x-proxy-secret": "wrong"}) == 429
        assert ask(4, **{"x-forwarded-for": "5.5.5.5", "x-visitor-ip": "7.7.7.7", "x-proxy-secret": "s3"}) == 202


def test_night_words_choose_the_dark_ground():
    client, _ = serve(GOOD)
    with client:
        assert client.post("/jobs", json={"prompt": "a white moon rises"}).json()["ground"] == "night"
        assert client.post("/jobs", json={"prompt": "a sun rises"}).json()["ground"] == "day"


def test_limiter_windows():
    limiter = Limiter([(2, 60)])
    assert [limiter.wait("a"), limiter.wait("a"), limiter.wait("b")] == [0, 0, 0]
    assert 0 < limiter.wait("a") <= 61


@pytest.mark.parametrize(
    ("cues", "expected"),
    [
        ([(0, "Draw a circle,"), (2, "then spin it")], [0, 0.53, 1.07, 2, 2.53, 3.07]),
        ([], [0, 0.53, 1.07, 1.6, 2.13, 2.67]),
        ([(1, "nothing like the sentence at all")], [0, 0.53, 1.07, 1.6, 2.13, 2.67]),
    ],
)
def test_words_get_their_moments(cues, expected):
    assert align("Draw a circle, then spin it", cues, 4) == expected


def groq(*answers):
    calls = []

    def handle(request):
        calls.append(json.loads(request.content)["model"])
        status, content = answers[min(len(calls), len(answers)) - 1]
        body = {"choices": [{"message": {"content": content}}]}
        return httpx.Response(status, json=body, headers={"retry-after": "900"})

    return writer.Writer(httpx.AsyncClient(transport=httpx.MockTransport(handle))), calls


def test_a_retired_or_busy_model_falls_through_to_the_next():
    w, calls = groq((404, ""), (200, "```python\nx = 1\n```"))
    assert asyncio.run(w.write([])) == "x = 1"
    assert calls == writer.MODELS


def test_when_every_model_is_busy_we_say_for_how_long():
    w, _ = groq((429, ""))
    with pytest.raises(writer.Busy) as e:
        asyncio.run(w.write([]))
    assert e.value.retry_after > 800


def test_the_daily_budget_is_a_hard_stop(monkeypatch):
    monkeypatch.setattr(writer, "DAILY_CALLS", 1)
    w, calls = groq((200, "x"))

    async def twice():
        await w.write([])
        await w.write([])

    with pytest.raises(writer.Busy):
        asyncio.run(twice())
    assert len(calls) == 1


def test_a_refusal_is_not_a_script():
    with pytest.raises(writer.Declined, match="question"):
        writer.extract("NO: that is a question, not a film")
    assert writer.extract("```python\nText('Found \u2705 a → b')\n```") == "Text('Found  a → b')"


@pytest.mark.skipif(sys.platform != "linux", reason="the render process only runs on Linux")
def test_a_real_render():
    client, _ = serve(GOOD.replace("Dot(color=RED, radius=1)", "Dto()"), GOOD, performer=jobs.Performer)
    with client:
        view = finish(client, client.post("/jobs", json={"prompt": "a red dot slides right"}).json()["id"], 60)
        assert (view["state"], view["attempt"]) == ("done", 2), view
        assert "'Dto' is not available" in view["note"]
        assert view["beats"][0] == 0 and view["beats"][3] == 0.6
        assert client.get(f"/jobs/{view['id']}/film.mp4").content[4:8] == b"ftyp"
        assert client.get("/health").json()["walls"]["seccomp"] is True


@pytest.mark.skipif(sys.platform != "linux", reason="the render process only runs on Linux")
@pytest.mark.parametrize(
    ("lines", "complaint"),
    [
        ("t = ValueTracker(0)\n        self.add(Dot())\n        self.play(t.animate.set_value(1), run_time=3)", "stands still"),
        ("self.play(Write(Text('one')), Write(Text('two')), run_time=2)", "on top of each other"),
        ("self.play(Create(Square(12)), run_time=2)", "outside the frame"),
        ("s = VGroup(Square(), Dot())\n        self.play(LaggedStart(*[m.animate.shift(RIGHT * 9) for m in s]), run_time=2)", "outside the frame"),
        ("self.play(Write(VGroup(*[Text(c, font_size=200) for c in 'a b']).arrange(RIGHT)), run_time=2)", "Make the phrase one Text"),
    ],
)
def test_the_rehearsal_notices(tmp_path, lines, complaint):
    code = f"from manim import *\nclass Film(Scene):\n    def construct(self):\n        {lines}\n"

    async def go():
        performer = jobs.Performer()
        try:
            await performer.start()
            await performer.perform(jobs.Job("x", "day", "k"), code, strict=True)
        finally:
            await performer.close()

    with pytest.raises(Flawed, match=complaint):
        asyncio.run(go())


@pytest.mark.skipif(sys.platform != "linux", reason="the render process only runs on Linux")
def test_an_empty_path_error_says_what_to_do(tmp_path):
    code = "from manim import *\nclass Film(Scene):\n    def construct(self):\n        VMobject().add_points_as_corners([UP, DOWN])\n"

    async def go():
        performer = jobs.Performer()
        try:
            await performer.start()
            await performer.perform(jobs.Job("x", "day", "k"), code)
        finally:
            await performer.close()

    with pytest.raises(Broken, match="set_points_as_corners"):
        asyncio.run(go())


@pytest.mark.skipif(sys.platform != "linux", reason="the render process only runs on Linux")
def test_every_name_we_offer_exists():
    import manim
    from manim.utils import rate_functions

    from src import check

    assert not [n for n in check.MANIM if not hasattr(manim, n)]
    assert not [n for n in check.RATES if not hasattr(rate_functions, n)]
