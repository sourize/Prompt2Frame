import { useCallback, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { Ground, Problem } from "./api.ts";
import { Backdrop } from "./Backdrop.tsx";
import { Composer } from "./Composer.tsx";
import { Examples } from "./Examples.tsx";
import gallery from "./gallery.json";
import { GitHub, Icon } from "./icons.tsx";
import { Take } from "./Take.tsx";
import { type Film, reopen, useStudio } from "./useStudio.ts";

const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const SHOWS: Film[] = gallery.map((g) => ({ ...g, video: `/films/${g.slug}`, poster: `/films/${g.slug}` }));
const IDEAS = [
  "A rocket lifts off and reaches orbit around the Earth",
  "Four waves add up to make a square wave",
  "A neural network lights up layer by layer",
  "Night falls on a city and the windows light up",
];

interface Turn {
  key: number;
  prompt: string;
  film?: Film;
  problem?: Problem;
}

const address = () => new URLSearchParams(window.location.hash.slice(1));

/** The title and the box glide between the home page and the conversation, where the browser can do that. */
function glide(change: () => void) {
  if (still || !document.startViewTransition) change();
  // A second glide cancels the first, which rejects.
  else document.startViewTransition(() => flushSync(change)).ready.catch(() => {});
}

export function App() {
  const [ground, setGround] = useState<Ground>(() => (document.documentElement.dataset.ground === "day" ? "day" : "night"));
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [ready, setReady] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  const nextKey = useRef(0);

  const remember = (hash: string) => {
    if (window.location.hash) window.history.replaceState(null, "", hash);
    else window.history.pushState(null, "", hash);
  };

  const onDone = useCallback((film: Film) => {
    setTurns((was) => was.map((t, i) => (i === was.length - 1 ? { ...t, film } : t)));
    setReady("Your film is ready.");
    remember(`#film=${film.id}&s=${encodeURIComponent(film.prompt)}`);
  }, []);
  const { server, making, problem, make, stop } = useStudio(onDone);

  const add = (turn: Omit<Turn, "key">) => setTurns((was) => [...was, { ...turn, key: nextKey.current++ }]);
  const open = (turn: Omit<Turn, "key">) => setTurns([{ ...turn, key: nextKey.current++ }]);

  const home = useCallback(() => {
    stop();
    glide(() => {
      setTurns([]);
      setDraft("");
    });
    window.scrollTo(0, 0);
    if (window.matchMedia("(pointer: fine)").matches) box.current?.focus();
  }, [stop]);

  // A shared link opens its film, or offers to make it again if it has been cleared.
  useEffect(() => {
    const show = SHOWS.find((s) => s.slug === address().get("show"));
    const id = address().get("film");
    const sentence = address().get("s")?.slice(0, 300) ?? "";
    if (show) open({ prompt: show.prompt, film: show });
    else if (id) {
      reopen(id).then((film) => {
        if (film) open({ prompt: film.prompt, film });
        else if (sentence) {
          open({ prompt: sentence, problem: { code: "gone", message: "Films are kept for a day. Its sentence is still here.", retryAfter: 0 } });
        }
      });
    }
  }, []);

  useEffect(() => {
    const onBack = () => !window.location.hash && home();
    window.addEventListener("popstate", onBack);
    return () => window.removeEventListener("popstate", onBack);
  }, [home]);

  // A new exchange comes into view. The first one already is.
  useEffect(() => {
    if (turns.length > 1) thread.current?.lastElementChild?.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
  }, [turns.length]);

  function send(prompt: string, replace = false) {
    const text = prompt.trim().replace(/\s+/g, " ");
    // A follow-up changes the last film that was made here.
    const from = turns.findLast((t) => t.film?.id)?.film?.id;
    setReady("");
    if (!turns.length) remember("#new");
    glide(() => {
      if (replace) setTurns((was) => [...was.slice(0, -1), { key: nextKey.current++, prompt: text }]);
      else add({ prompt: text });
      setDraft("");
    });
    if (window.matchMedia("(pointer: coarse)").matches) box.current?.blur();
    make(text, ground, from);
  }

  function cancel() {
    const last = turns.at(-1)!;
    stop();
    setDraft(last.prompt);
    box.current?.focus();
    if (turns.length > 1) setTurns(turns.slice(0, -1));
    else {
      glide(() => setTurns([]));
      window.history.replaceState(null, "", window.location.pathname);
    }
  }

  function openExample(film: Film) {
    remember(`#show=${film.slug}`);
    glide(() => {
      open({ prompt: film.prompt, film });
      setDraft(film.prompt);
    });
    window.scrollTo(0, 0);
  }

  function goHome() {
    window.history.replaceState(null, "", window.location.pathname);
    home();
  }

  function paint() {
    const to = ground === "day" ? "night" : "day";
    document.documentElement.dataset.ground = to;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", to === "day" ? "#fbfbfb" : "#1a1a1a");
    localStorage.setItem("ground", to);
    setGround(to);
  }

  const talking = turns.length > 0;
  const own = turns.some((t) => t.film?.id);

  return (
    <>
      <Backdrop quiet={talking} />
      <header>
        {talking ? (
          <button type="button" className="mark" translate="no" onClick={goHome} title="Home">
            Prompt2Frame
          </button>
        ) : null}
        <nav>
          {talking && (
            <button type="button" className="tool" onClick={goHome} aria-label="New film" title="New film">
              <Icon name="compose" />
            </button>
          )}
          <button type="button" className="tool" onClick={paint} aria-label={`Switch to ${ground === "day" ? "dark" : "light"}`} title="Theme">
            <Icon name={ground === "day" ? "sun" : "moon"} />
          </button>
          <a className="tool" href="https://github.com/sourize/Prompt2Frame" aria-label="Code on GitHub" title="Code">
            <GitHub />
          </a>
        </nav>
      </header>

      <main data-talking={talking || undefined}>
        {talking ? (
          <div className="thread" ref={thread}>
            {turns.map((turn, i) => {
              const latest = i === turns.length - 1;
              return (
                <Take
                  key={turn.key}
                  prompt={turn.prompt}
                  film={turn.film}
                  making={latest ? making : null}
                  problem={latest ? (problem ?? turn.problem) : null}
                  asleep={server === "asleep"}
                  ground={ground}
                  latest={latest}
                  still={still}
                  onRetry={() => send(turn.prompt, true)}
                />
              );
            })}
          </div>
        ) : (
          <div className="hero">
            <h1 className="mark" translate="no">Prompt2Frame</h1>
            <p>Describe an animation in a sentence, get a video.</p>
          </div>
        )}

        <div className="dock">
          <Composer
            box={box}
            value={draft}
            placeholder={own ? "Ask for a change, or describe a new one" : "Describe an animation"}
            busy={!!making}
            onChange={setDraft}
            onSend={() => send(draft)}
            onStop={cancel}
          />
        </div>

        {!talking && (
          <>
            <ul className="ideas" aria-label="Ideas">
              {IDEAS.map((idea) => (
                <li key={idea}>
                  <button
                    type="button"
                    className="pill"
                    onClick={() => {
                      setDraft(idea);
                      box.current?.focus();
                    }}
                  >
                    {idea}
                  </button>
                </li>
              ))}
            </ul>
            <p className="faint server" role="status">
              {server === "asleep" && "The server is waking up. You can write while it does."}
              {server === "offline" && "The drawing server is offline right now. The examples still play."}
            </p>
            <Examples films={SHOWS} ground={ground} still={still} onOpen={openExample} />
            <footer>
              <details>
                <summary>How it works</summary>
                <p>
                  A language model writes a <a href="https://www.manim.community">Manim</a> script for your sentence. The script is rehearsed first,
                  and mistakes go back for a rewrite. Then every frame is drawn on the server.
                </p>
                <p>Nobody has read that script, so it runs locked in: no network, no keys and no other programs.</p>
              </details>
              <p>
                Made by <a href="https://sourish.vercel.app">Sourish</a>. Films are kept for a day.
              </p>
            </footer>
          </>
        )}
      </main>
      <p className="sr" role="status">
        {ready}
      </p>
    </>
  );
}
