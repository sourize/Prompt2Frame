import { useEffect, useState } from "react";
import type { Job } from "./api.ts";
import { clock } from "./timing.ts";

// A 3:4 Lissajous curve, for the pen to trace until there is a real frame to show.
const CURVE = `M${Array.from({ length: 181 }, (_, i) => {
  const t = (i / 180) * 2 * Math.PI;
  return `${(320 + 150 * Math.sin(3 * t + Math.PI / 2)).toFixed(1)} ${(180 + 110 * Math.sin(4 * t)).toFixed(1)}`;
}).join("L")}Z`;

export function Pen() {
  return (
    <svg className="pen" viewBox="0 0 640 360" aria-hidden="true">
      <path d={CURVE} pathLength={1} />
      <circle r="9" style={{ offsetPath: `path("${CURVE}")` }} />
    </svg>
  );
}

function stage(job: Job | undefined, asleep: boolean): string {
  if (!job) return asleep ? "Waking the server. It sleeps when nobody is around." : "Sending your sentence.";
  switch (job.state) {
    case "queued":
      return job.ahead ? `${job.ahead} ${job.ahead === 1 ? "film" : "films"} ahead of yours.` : "Next up.";
    case "writing":
      return job.attempt > 1 ? `Rewriting the script, take ${job.attempt}.` : "Writing the script.";
    case "rehearsing":
      return "Rehearsing without drawing, to catch mistakes.";
    default:
      return "Drawing. This is the newest frame.";
  }
}

export function Making({ job, since, asleep, onStop }: { job?: Job; since: number; asleep: boolean; onStop: () => void }) {
  const [now, setNow] = useState(since);
  useEffect(() => {
    const tick = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(tick);
  }, []);
  const elapsed = (now - since) / 1000;
  const drawing = job?.state === "drawing" && job.frames > 0;

  return (
    <div className="row making">
      <button type="button" onClick={onStop}>
        Cancel
      </button>
      <div>
        <p role="status">{stage(job, asleep)}</p>
        <p className="hint">
          {drawing && `Frame ${job.frame} of ${job.frames}. `}
          {elapsed >= 1 && `${clock(elapsed)} so far.`}
          {!job && asleep && elapsed > 5 && " This can take a couple of minutes. Your sentence goes in as soon as it is up."}
        </p>
        {job && job.attempt > 1 && job.note && (
          <p className="hint">
            Take {job.attempt - 1} did not work: {job.note}
          </p>
        )}
      </div>
    </div>
  );
}
