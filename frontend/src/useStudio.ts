import { useCallback, useEffect, useRef, useState } from "react";
import { ask, Failure, film as fetchFilm, type Ground, health, type Job, look, type Problem } from "./api.ts";

export interface Film {
  /** Set for films made here, which live on the server for a day. */
  id?: string;
  /** Set for the films that ship with the site. */
  slug?: string;
  prompt: string;
  /** Set when the film exists on one ground only. */
  ground?: Ground;
  beats: number[];
  seconds: number;
  script: string;
  video: string;
  poster?: string;
}

export type Server = "unknown" | "up" | "asleep" | "offline";

const WAKE_LIMIT = 4 * 60_000;
const sleep = (ms: number) => new Promise((done) => setTimeout(done, ms));
const asProblem = (e: unknown): Problem =>
  e instanceof Failure ? e.problem : { code: "internal", message: "Something broke. Try again.", retryAfter: 0 };

async function finished(job: Job): Promise<Film> {
  const { id, prompt, ground, beats, seconds, script } = job;
  return { id, prompt, ground, beats, seconds, script, video: URL.createObjectURL(await fetchFilm(id)) };
}

/** Talks to the backend: wakes it, asks for films, and follows them until they are done. */
export function useStudio(onDone: (film: Film) => void) {
  const [server, setServer] = useState<Server>("unknown");
  const [making, setMaking] = useState<{ prompt: string; since: number; job?: Job; still?: string } | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const run = useRef(0);

  // The host puts the backend to sleep when nobody is around. Knock early, so it is up by the time a sentence is.
  useEffect(() => {
    let live = true;
    (async () => {
      const until = Date.now() + WAKE_LIMIT;
      while (live && Date.now() < until) {
        const state: Server = await health().then(
          (h) => (h.ok ? "up" : "asleep"),
          (e) => (asProblem(e).code === "offline" ? "offline" : "asleep"),
        );
        if (!live) return;
        setServer(state);
        if (state !== "asleep") return;
        await sleep(8000);
      }
      if (live) setServer("offline");
    })();
    return () => {
      live = false;
    };
  }, []);

  const stop = useCallback(() => {
    run.current++;
    setMaking(null);
    setProblem(null);
  }, []);

  const make = useCallback(
    async (prompt: string, ground: Ground, from?: string) => {
      const mine = ++run.current;
      const live = () => mine === run.current;
      const since = Date.now();
      setProblem(null);
      setMaking({ prompt, since });
      try {
        let job: Job | undefined;
        while (!job) {
          try {
            job = await ask(prompt, ground, from);
          } catch (e) {
            if (asProblem(e).code !== "asleep" || Date.now() - since > WAKE_LIMIT) throw e;
            if (!live()) return;
            setServer("asleep");
            await sleep(5000);
          }
          if (!live()) return;
        }
        setServer("up");
        let misses = 0;
        let newest = -1;
        while (job.state !== "done" && job.state !== "failed") {
          // A rewrite starts the picture again, so older frames must go.
          if (job.state === "writing") newest = -1;
          const still = job.stills.at(-1);
          if (still) newest = still.frame;
          const now = job;
          setMaking((was) => ({
            prompt: now.prompt,
            since,
            job: now,
            still: still ? `data:image/jpeg;base64,${still.jpeg}` : newest < 0 ? undefined : was?.still,
          }));
          await sleep(600);
          if (!live()) return;
          try {
            job = await look(job.id, newest);
            misses = 0;
          } catch (e) {
            if (asProblem(e).code !== "asleep" || ++misses > 8) throw e;
          }
          if (!live()) return;
        }
        if (job.error) throw new Failure(job.error);
        const film = await finished(job);
        if (!live()) return;
        setMaking(null);
        onDone(film);
      } catch (e) {
        if (!live()) return;
        const p = asProblem(e);
        if (p.code === "offline") setServer("offline");
        setMaking(null);
        setProblem(p);
      }
    },
    [onDone],
  );

  return { server, making, problem, make, stop };
}

/** Opens a shared link. Returns null when the film has been cleared. */
export async function reopen(id: string): Promise<Film | null> {
  try {
    const job = await look(id);
    return job.state === "done" ? await finished(job) : null;
  } catch {
    return null;
  }
}
