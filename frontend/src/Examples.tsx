import { useEffect, useRef, useState } from "react";
import type { Ground } from "./api.ts";
import type { Film } from "./useStudio.ts";

interface Props {
  films: Film[];
  ground: Ground;
  still: boolean;
  onOpen: (film: Film) => void;
}

/** The films play one at a time, each handing over to the next. Pointing at one plays it. */
export function Examples({ films, ground, still, onOpen }: Props) {
  const [active, setActive] = useState(still ? -1 : 0);
  const [running, setRunning] = useState(false);
  const list = useRef<HTMLUListElement>(null);

  // Nobody is watching once the list is out of view.
  useEffect(() => {
    const watcher = new IntersectionObserver(([entry]) => {
      const video = list.current?.querySelector("video");
      if (entry!.isIntersecting) video?.play().catch(() => {});
      else video?.pause();
    });
    watcher.observe(list.current!);
    return () => watcher.disconnect();
  }, []);

  const pick = (i: number) => {
    if (i === active) return;
    setRunning(false);
    setActive(i);
  };

  return (
    <ul className="examples" ref={list}>
      {films.map((film, i) => (
        <li key={film.slug}>
          <button type="button" onClick={() => onOpen(film)} onPointerEnter={(e) => e.pointerType === "mouse" && pick(i)} onFocus={() => pick(i)}>
            <span className="frame">
              <img src={`${film.poster}-${ground}.webp`} alt="" width={640} height={360} loading={i > 1 ? "lazy" : undefined} />
              {i === active && (
                <video
                  key={ground}
                  src={`${film.video}-${ground}.mp4`}
                  data-running={running || undefined}
                  muted
                  playsInline
                  autoPlay
                  onPlaying={() => setRunning(true)}
                  onEnded={() => pick((i + 1) % films.length)}
                />
              )}
            </span>
            <span className="caption">{film.prompt}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
