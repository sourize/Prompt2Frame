import { useCallback, useEffect, useRef, useState } from "react";
import type { Ground } from "./api.ts";
import { Editor } from "./Editor.tsx";
import gallery from "./gallery.json";
import { Making, Pen } from "./Making.tsx";
import { Sentence } from "./Sentence.tsx";
import { clock, fileName, wordAt } from "./timing.ts";
import { type Film, reopen, useStudio } from "./useStudio.ts";

const FPS = 30;
const still = window.matchMedia("(prefers-reduced-motion: reduce)");

const SHOWS: Film[] = gallery.map((g) => ({ ...g, video: `/films/${g.slug}`, poster: `/films/${g.slug}` }));
const source = (film: Film, ground: Ground) => (film.slug ? `${film.video}-${ground}.mp4` : film.video);
const same = (a: Film, b: Film) => (a.id ?? a.slug) === (b.id ?? b.slug);

function address(): URLSearchParams {
  return new URLSearchParams(window.location.hash.slice(1));
}

export function App() {
  const [ground, setGround] = useState<Ground>(() => (document.documentElement.dataset.ground === "night" ? "night" : "day"));
  const [film, setFilm] = useState<Film>(() => SHOWS.find((s) => s.slug === address().get("show")) ?? SHOWS[0]!);
  const [takes, setTakes] = useState<Film[]>([]);
  const [draft, setDraft] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [word, setWord] = useState(-1);
  const [playing, setPlaying] = useState(false);
  const [copied, setCopied] = useState("");
  const video = useRef<HTMLVideoElement>(null);
  const resume = useRef(false);
  const top = useRef<HTMLElement>(null);

  const paint = useCallback((to: Ground) => {
    document.documentElement.dataset.ground = to;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", to === "day" ? "#e7edf3" : "#0e132f");
    setGround(to);
  }, []);

  const show = useCallback(
    (next: Film) => {
      setFilm(next);
      setWord(-1);
      setDraft(null);
      setNotice("");
      if (next.ground) paint(next.ground);
      const hash = next.slug ? `show=${next.slug}` : `film=${next.id}&s=${encodeURIComponent(next.prompt)}`;
      window.history.replaceState(null, "", `#${hash}`);
    },
    [paint],
  );

  const onDone = useCallback(
    (made: Film) => {
      setTakes((was) => [made, ...was.filter((t) => !same(t, made))]);
      show(made);
      requestAnimationFrame(() => top.current?.querySelector<HTMLElement>(".sentence")?.focus({ preventScroll: true }));
    },
    [show],
  );
  const { server, making, problem, make, stop } = useStudio(onDone);

  // A shared link opens its film, or keeps the sentence if the film has been cleared.
  useEffect(() => {
    const id = address().get("film");
    const sentence = address().get("s")?.slice(0, 300) ?? "";
    if (!id) return;
    reopen(id).then((found) => {
      if (found) onDone(found);
      else if (sentence) {
        setDraft(sentence);
        setNotice("That film has been cleared. Films are kept for a day. You can draw it again.");
      }
    });
  }, [onDone]);

  // The page takes the ground of the film being made, so the frames belong on it.
  const madeOn = making?.job?.ground;
  useEffect(() => {
    if (madeOn) paint(madeOn);
  }, [madeOn, paint]);

  const src = source(film, ground);
  const watching = !making && draft === null;

  useEffect(() => {
    const el = video.current;
    if (!el || !watching) return;
    let frame = 0;
    const follow = () => {
      setWord(wordAt(film.beats, el.currentTime));
      frame = requestAnimationFrame(follow);
    };
    follow();
    if (!still.matches) el.play().catch(() => setPlaying(false));
    return () => cancelAnimationFrame(frame);
  }, [src, watching, film]);

  // Swapping day for night keeps the place in the film.
  const place = useRef(0);
  function turn() {
    place.current = video.current?.currentTime ?? 0;
    paint(ground === "day" ? "night" : "day");
    localStorage.setItem("ground", ground === "day" ? "night" : "day");
  }

  const toggle = useCallback(() => {
    const el = video.current;
    if (el?.paused) el.play().catch(() => setPlaying(false));
    else el?.pause();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const busy = (e.target as HTMLElement).closest("button, textarea, a, summary, pre");
      if (e.key !== " " || busy || !watching) return;
      e.preventDefault();
      toggle();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [toggle, watching]);

  function scrub(time: number, phase: "start" | "move" | "end") {
    const el = video.current;
    if (!el) return;
    if (phase === "start") {
      resume.current = !el.paused;
      el.pause();
    }
    el.currentTime = time;
    if (phase === "end" && resume.current) el.play().catch(() => {});
  }

  function choose(next: Film) {
    stop();
    show(next);
    top.current?.scrollIntoView({ behavior: still.matches ? "auto" : "smooth" });
  }

  function edit(text: string) {
    stop();
    setNotice("");
    setDraft(text);
    top.current?.scrollIntoView({ behavior: still.matches ? "auto" : "smooth" });
  }

  function draw() {
    const prompt = draft!.trim().replace(/\s+/g, " ");
    setDraft(prompt);
    setNotice("");
    make(prompt, ground, film.id);
  }

  async function share() {
    const url = window.location.href;
    if (window.matchMedia("(pointer: coarse)").matches && navigator.canShare) {
      const blob = await fetch(src).then((r) => r.blob());
      const files = [new File([blob], fileName(film.prompt), { type: "video/mp4" })];
      if (navigator.canShare({ files })) {
        await navigator.share({ files, text: film.prompt }).catch(() => {});
        return;
      }
    }
    await navigator.clipboard.writeText(url).then(
      () => setCopied("Copied"),
      () => setCopied("Copy the address bar"),
    );
    setTimeout(() => setCopied(""), 2500);
  }

  const job = making?.job;
  const inked = job?.state === "drawing" ? wordAt(job.beats, job.frame / FPS) : -1;
  const sentence = making?.prompt ?? film.prompt;
  const length = sentence.length > 130 ? "long" : sentence.length > 60 ? "medium" : "short";
  const list = [...takes, ...SHOWS];

  return (
    <>
      <header>
        <h1>
          <b>Prompt2Frame</b> <span>Write a sentence, get a film.</span>
        </h1>
        <nav>
          <button type="button" onClick={turn} aria-label={`Switch to ${ground === "day" ? "night" : "day"}`} disabled={!!making}>
            {ground === "day" ? "Night" : "Day"}
          </button>
          <a href="https://github.com/sourize/Prompt2Frame">Code</a>
        </nav>
      </header>

      <main ref={top}>
        <div className="stage" data-card={watching && film.ground && film.ground !== ground ? "" : undefined}>
          {making ? (
            making.still ? <img src={making.still} alt="The newest frame of your film" /> : <Pen />
          ) : problem || notice ? (
            <Trouble key={problem?.message} message={problem?.message ?? notice} code={problem?.code} wait={problem?.retryAfter ?? 0} />
          ) : (
            <video
              key={src}
              ref={video}
              src={src}
              poster={film.poster && `${film.poster}-${ground}.webp`}
              muted
              loop
              playsInline
              preload="auto"
              disableRemotePlayback
              aria-label={`Animation: ${film.prompt}`}
              onLoadedMetadata={(e) => {
                e.currentTarget.currentTime = place.current;
                place.current = 0;
              }}
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
            />
          )}
        </div>

        <div className="desk" data-length={draft !== null && !making ? (draft.length > 130 ? "long" : draft.length > 60 ? "medium" : "short") : length}>
          {making ? (
            <>
              <Sentence prompt={sentence} beats={job?.beats ?? []} seconds={job?.seconds ?? 0} word={inked} />
              <Making job={job} since={making.since} asleep={server === "asleep"} onStop={stop} />
            </>
          ) : draft !== null ? (
            <Editor
              value={draft}
              action={problem ? "Try again" : "Draw it"}
              onChange={setDraft}
              onSubmit={draw}
              onCancel={() => {
                stop();
                setNotice("");
                setDraft(null);
              }}
            />
          ) : (
            <>
              <Sentence prompt={film.prompt} beats={film.beats} seconds={film.seconds} word={word} onScrub={scrub} />
              <div className="row">
                <button className="main" type="button" onClick={() => edit("")}>
                  Write your own
                </button>
                <button type="button" onClick={toggle}>
                  {playing ? "Pause" : "Play"}
                </button>
                <button type="button" onClick={() => edit(film.prompt)}>
                  Change this one
                </button>
                <a className="button" href={src} download={fileName(film.prompt)}>
                  Download
                </a>
                <button type="button" onClick={share}>
                  {copied || "Share"}
                </button>
              </div>
              <p className="hint">
                Drag along the sentence to move through the film.{film.id && " Its link works for a day."}
                {server === "offline" && " The drawing server is offline right now, but every film here still plays."}
              </p>
            </>
          )}
        </div>
      </main>

      <section aria-labelledby="more">
        <h2 id="more">{takes.length ? "Yours, and a few of ours" : "Each of these began as one sentence"}</h2>
        <ul className="films">
          {list.map((f) => (
            <li key={f.id ?? f.slug}>
              <button type="button" onClick={() => choose(f)} aria-current={watching && same(f, film) ? "true" : undefined}>
                {f.poster ? (
                  <img src={`${f.poster}-${ground}.webp`} alt="" width={320} height={180} loading="lazy" />
                ) : (
                  <video
                    src={f.video}
                    muted
                    playsInline
                    preload="auto"
                    width={320}
                    height={180}
                    onLoadedMetadata={(e) => (e.currentTarget.currentTime = f.seconds * 0.6)}
                  />
                )}
                <span>{f.prompt}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className="how" aria-labelledby="how">
        <h2 id="how">What happens to a sentence</h2>
        <ol>
          <li>
            <h3>Written</h3>
            <p>A language model turns it into a Manim script and marks which words belong to which moment.</p>
          </li>
          <li>
            <h3>Rehearsed</h3>
            <p>The script plays once without drawing. Crashes, frozen pictures and overlapping labels go back for a rewrite.</p>
          </li>
          <li>
            <h3>Drawn</h3>
            <p>Every frame is drawn on the server. While you wait, you see the newest one.</p>
          </li>
          <li>
            <h3>Never trusted</h3>
            <p>Nobody has read that script, so it runs locked in: no network, no keys, no other programs, two minutes at most.</p>
          </li>
        </ol>
        {film.script && (
          <details>
            <summary>Read the script behind this film</summary>
            <pre tabIndex={0}>{film.script}</pre>
          </details>
        )}
      </section>

      <footer>
        <p>
          Made by <a href="https://sourish.vercel.app">Sourish Chatterjee</a> with{" "}
          <a href="https://www.manim.community">Manim</a>. Films you make are kept for a day.
        </p>
      </footer>
      <p className="sr" role="status">
        {watching && takes[0] === film ? "Your film is ready." : ""}
      </p>
    </>
  );
}

const TITLES: Record<string, string> = {
  declined: "Not a film",
  script: "It would not come together",
  too_heavy: "Too much to draw",
  busy: "Out of model time",
  rate_limited: "Short break",
  full: "The queue is full",
  offline: "The drawing server is offline",
  asleep: "The server did not wake up",
  invalid: "That needs another look",
};
const HELP: Record<string, string> = {
  offline: "Your sentence is safe below, and the films further down still play.",
  asleep: "Your sentence is safe below. Try again in a minute.",
};

function Trouble({ message, code = "", wait }: { message: string; code?: string; wait: number }) {
  const [left, setLeft] = useState(wait);
  useEffect(() => {
    if (!wait) return;
    const until = Date.now() + wait * 1000;
    const tick = setInterval(() => setLeft(Math.max(0, (until - Date.now()) / 1000)), 1000);
    return () => clearInterval(tick);
  }, [wait]);
  return (
    <div className="trouble">
      <div role="alert">
        <h2>{TITLES[code] ?? (code ? "Something broke" : "This one is gone")}</h2>
        <p>{HELP[code] ?? message}</p>
      </div>
      {wait > 0 && <p>{left > 0 ? `You can try again in ${clock(left)}.` : "You can try again now."}</p>}
    </div>
  );
}
