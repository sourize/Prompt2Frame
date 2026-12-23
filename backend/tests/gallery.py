"""Draws the films that ship with the site, by day and by night, from saved benchmark scripts.

    python tests/gallery.py picks.json /out

picks.json is a list of {"slug", "prompt", "script", "poster"}, with poster as a share of the film (0 to 1).
"""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from src import jobs  # noqa: E402


async def draw(pick: dict, ground: str, out: Path) -> dict:
    performer, job = jobs.Performer(), jobs.Job(pick["prompt"], ground, "")
    try:
        await performer.start()
        await performer.perform(job, pick["script"])
    finally:
        await performer.close()
    name = f"{pick['slug']}-{ground}"
    job.film.replace(out / f"{name}.mp4")
    poster = f"""
import av, sys
frames = list(av.open(sys.argv[1]).decode(video=0))
frames[int((len(frames) - 1) * {pick.get("poster", 0.9)})].to_image().resize((640, 360)).save(sys.argv[2], quality=82)
"""
    subprocess.run([sys.executable, "-c", poster, out / f"{name}.mp4", out / f"{name}.webp"], check=True)
    return {"slug": pick["slug"], "prompt": pick["prompt"], "seconds": job.seconds, "beats": job.beats, "script": pick["script"]}


async def main(picks: Path, out: Path) -> None:
    jobs.FILMS = out
    films = []
    for pick in json.loads(picks.read_text(encoding="utf-8")):
        night, day = await asyncio.gather(draw(pick, "night", out), draw(pick, "day", out))
        assert day["beats"] == night["beats"], pick["slug"]
        films.append(day)
        print(pick["slug"], day["seconds"], flush=True)
    (out / "gallery.json").write_text(json.dumps(films, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), Path(sys.argv[2])))
