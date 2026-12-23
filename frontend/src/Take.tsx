import { useEffect, useRef, useState } from "react";
import type { Ground, Job, Problem } from "./api.ts";
import { Icon } from "./icons.tsx";
import { clock, fileName, wordAt } from "./timing.ts";
import type { Film } from "./useStudio.ts";

const FPS = 30;

interface Props {
  prompt: string;
  film?: Film;
  making?: { since: number; job?: Job; still?: string } | null;
  asleep: boolean;
  problem?: Problem | null;
  ground: Ground;
  latest: boolean;
  still: boolean;
  onRetry: () => void;
}

/** One exchange: the sentence, and the film it became. The words brighten as their part plays. */
export function Take({ prompt, film, making, asleep, problem, ground, latest, still, onRetry }: Props) {
  const [time, setTime] = useState(0);
  const job = making?.job;
  const word = film ? wordAt(film.beats, time) : job?.state === "drawing" ? wordAt(job.beats, job.frame / FPS) : problem ? Infinity : -1;

  return (
    <article className="take" data-ground={film?.ground ?? job?.ground ?? ground}>
      <p className="bubble">
        {prompt.split(" ").map((text, i) => (
          <span key={i} data-lit={i <= word || undefined}>
            {text}{" "}
          </span>
        ))}
      </p>
      {film ? (
        <Player film={film} ground={ground} latest={latest} still={still} word={word} time={time} onTime={setTime} />
      ) : problem ? (
        <Trouble problem={problem} onRetry={onRetry} />
      ) : (
        making && <Making since={making.since} job={job} image={making.still} asleep={asleep} />
      )}
    </article>
  );
}

interface PlayerProps {
  film: Film;
  ground: Ground;
  latest: boolean;
  still: boolean;
  word: number;
  time: number;
  onTime: (time: number) => void;
}

function Player({ film, ground, latest, still, word, time, onTime }: PlayerProps) {
  const video = useRef<HTMLVideoElement>(null);
  const resume = useRef(false);
  const place = useRef(0);
  const [playing, setPlaying] = useState(false);
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState("");
  const src = film.slug ? `${film.video}-${ground}.mp4` : film.video;

  useEffect(() => {
    const el = video.current!;
    if (latest && !still) el.play().catch(() => {});
    else el.pause();
  }, [latest, still, src]);

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const follow = () => {
      place.current = video.current?.currentTime ?? 0;
      onTime(place.current);
      frame = requestAnimationFrame(follow);
    };
    follow();
    return () => cancelAnimationFrame(frame);
  }, [playing, onTime]);

  const toggle = () => (video.current!.paused ? video.current!.play().catch(() => {}) : video.current!.pause());

  async function share() {
    if (window.matchMedia("(pointer: coarse)").matches && navigator.canShare) {
      const blob = await fetch(src).then((r) => r.blob());
      const files = [new File([blob], fileName(film.prompt), { type: "video/mp4" })];
      if (navigator.canShare({ files })) {
        await navigator.share({ files, text: film.prompt }).catch(() => {});
        return;
      }
    }
    const hash = film.slug ? `show=${film.slug}` : `film=${film.id}&s=${encodeURIComponent(film.prompt)}`;
    await navigator.clipboard.writeText(`${window.location.origin}${window.location.pathname}#${hash}`).then(
      () => setCopied(film.slug ? "Link copied." : "Link copied. It works for a day."),
      () => setCopied("Could not copy. The link is in the address bar."),
    );
    setTimeout(() => setCopied(""), 3000);
  }

  return (
    <>
      <div className="frame">
        <video
          ref={video}
          src={src}
          poster={film.poster && `${film.poster}-${ground}.webp`}
          muted
          loop
          playsInline
          preload="auto"
          disableRemotePlayback
          aria-label={`Animation: ${film.prompt}`}
          onClick={toggle}
          // Changing the theme swaps the file, so the place in the film is put back.
          onLoadedMetadata={(e) => (e.currentTarget.currentTime = place.current)}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
        />
      </div>
      <div className="controls">
        <button type="button" className="tool" onClick={toggle} aria-label={playing ? "Pause" : "Play"}>
          <Icon name={playing ? "pause" : "play"} />
        </button>
        <input
          type="range"
          min={0}
          max={film.seconds}
          step={0.01}
          value={time}
          style={{ "--at": `${(time / film.seconds) * 100}%` } as React.CSSProperties}
          aria-label="Position in the film"
          aria-valuetext={`${time.toFixed(1)} seconds, at the word ${film.prompt.split(" ")[Math.max(word, 0)]}`}
          onPointerDown={() => {
            resume.current = playing;
            video.current!.pause();
          }}
          onPointerUp={() => resume.current && video.current!.play().catch(() => {})}
          onChange={(e) => {
            place.current = video.current!.currentTime = Number(e.target.value);
            onTime(place.current);
          }}
        />
        <a className="tool" href={src} download={fileName(film.prompt)} aria-label="Download" title="Download">
          <Icon name="download" />
        </a>
        <button type="button" className="tool" onClick={share} aria-label="Share" title="Share">
          <Icon name={copied.startsWith("Link") ? "check" : "share"} />
        </button>
        {film.script && (
          <button type="button" className="tool" onClick={() => setOpen(!open)} aria-expanded={open} aria-label="Script" title="See the script">
            <Icon name="script" />
          </button>
        )}
      </div>
      <p className="faint note" role="status">
        {copied}
      </p>
      {open && <pre tabIndex={0}>{film.script}</pre>}
    </>
  );
}

// A 3:4 Lissajous curve, for a pen to trace until there is a real frame to show.
const CURVE = `M${Array.from({ length: 181 }, (_, i) => {
  const t = (i / 180) * 2 * Math.PI;
  return `${(320 + 84 * Math.sin(3 * t + Math.PI / 2)).toFixed(1)} ${(180 + 62 * Math.sin(4 * t)).toFixed(1)}`;
}).join("L")}Z`;

function stage(job: Job | undefined, asleep: boolean): string {
  if (!job) return asleep ? "Waking the server" : "Sending";
  switch (job.state) {
    case "queued":
      return job.ahead ? `${job.ahead} ${job.ahead === 1 ? "film" : "films"} ahead of yours` : "Next up";
    case "writing":
      return job.attempt > 1 ? `Rewriting the script, try ${job.attempt}` : "Writing the script";
    case "checking":
      return "Checking how it looks";
    case "rehearsing":
      return "Rehearsing, to catch mistakes";
    default:
      return "Drawing";
  }
}

function Making({ since, job, image, asleep }: { since: number; job?: Job; image?: string; asleep: boolean }) {
  const [now, setNow] = useState(since);
  useEffect(() => {
    const tick = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(tick);
  }, []);
  const elapsed = (now - since) / 1000;
  const share = job?.state === "checking" ? 1 : job?.state === "drawing" && job.frames ? job.frame / job.frames : 0;

  return (
    <>
      <div className="frame">
        {image ? (
          <img src={image} alt="The newest frame of your film" />
        ) : (
          <svg className="pen" viewBox="0 0 640 360" aria-hidden="true">
            <path d={CURVE} pathLength={1} />
            <circle r="7" style={{ offsetPath: `path("${CURVE}")` }} />
          </svg>
        )}
        <span className="progress" style={{ scale: `${share} 1` }} />
      </div>
      <p className="status">
        <span role="status">{stage(job, asleep)}</span>
        <span className="faint">{elapsed >= 1 && clock(elapsed)}</span>
      </p>
      {!job && asleep && elapsed > 5 && <p className="faint note">It sleeps when nobody is around. This can take a couple of minutes.</p>}
      {job && job.attempt > 1 && job.note && (
        <p className="faint note">
          Try {job.attempt - 1} did not work: {job.note}
        </p>
      )}
    </>
  );
}

const TITLES: Record<string, string> = {
  declined: "That one isn't an animation",
  script: "This one didn't come together",
  too_heavy: "Too much to draw",
  busy: "Out of model time",
  rate_limited: "Time for a short break",
  full: "The queue is full",
  offline: "The drawing server is offline",
  asleep: "The server didn't wake up",
  gone: "This film has been cleared",
};
const HELP: Record<string, string> = {
  offline: "Your prompt is safe here. The examples on the home page still play.",
  asleep: "Your prompt is safe here. Try again in a minute.",
  rate_limited: "You have made a lot of films in a row.",
};

function Trouble({ problem, onRetry }: { problem: Problem; onRetry: () => void }) {
  const wait = problem.retryAfter;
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
        <h2>{TITLES[problem.code] ?? "Something broke"}</h2>
        <p>{HELP[problem.code] ?? problem.message}</p>
      </div>
      {left > 0 ? (
        <p className="faint">You can try again in {clock(left)}.</p>
      ) : (
        <button type="button" className="pill" onClick={onRetry}>
          {problem.code === "gone" ? "Make it again" : "Try again"}
        </button>
      )}
    </div>
  );
}
