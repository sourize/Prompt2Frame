"""Real films from a fixed set of sentences, using the real model. Not run in CI: it spends quota.

    docker run --rm --env-file .env -v ./bench:/out prompt2frame python tests/bench.py /out
"""

import asyncio
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from src import jobs  # noqa: E402

SENTENCES = """
Draw a red circle, then turn it into a blue square
A ball bounces across the floor and changes colour each time it lands
A pendulum swings back and forth, slowing down until it stops
Show why the area of a triangle is half of a rectangle
Plot a sine wave while a dot rides along it
Four planets circle the sun, each at its own speed
Sort five bars from shortest to tallest
Prove the Pythagorean theorem with a square on each side
A cube spins slowly, then opens into its six faces
Write "hello world" letter by letter, then make it wave
A small neural network with three layers lights up from left to right
A square splits into four smaller squares that fly to the corners
""".strip().splitlines()


logging.basicConfig(level=logging.INFO, format="    %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


async def main(out: Path) -> None:
    out.mkdir(exist_ok=True, parents=True)
    jobs.FILMS = out
    studio = jobs.Studio()
    worker = asyncio.create_task(studio.run())
    rows = []
    for i, sentence in enumerate(SENTENCES, 1):
        job = studio.add(sentence, "day", None, str(i))
        while not job.finished:
            await asyncio.sleep(0.2)
        while job.error and job.error["code"] == "busy" and job.error["retryAfter"] < 120:
            await asyncio.sleep(job.error["retryAfter"])
            job = studio.add(sentence, "day", None, str(i))
            while not job.finished:
                await asyncio.sleep(0.2)
        if job.film.exists():
            job.film.replace(out / f"{i:02}.mp4")
        row = {k: v for k, v in job.view().items() if k in ("prompt", "state", "attempt", "note", "seconds", "beats", "error", "took", "script")}
        rows.append(row)
        print(f"{i:2} {job.state:6} attempts {job.attempt}  {row['took']:5}s for {job.seconds:4}s  {sentence}  {job.note}", flush=True)
        (out / "results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    worker.cancel()
    good = [r for r in rows if r["state"] == "done"]
    first = sum(r["attempt"] == 1 for r in good)
    times = sorted(r["took"] for r in good)
    print(f"{len(good)} of {len(rows)} films, {first} on the first try, median wait {times[len(times) // 2] if times else 0}s")


asyncio.run(main(Path(sys.argv[1])))
