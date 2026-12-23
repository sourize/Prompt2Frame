import { type KeyboardEvent, type PointerEvent, useRef } from "react";
import { timeIn } from "./timing.ts";

interface Props {
  prompt: string;
  beats: number[];
  seconds: number;
  /** The word being shown. Words up to it are inked in. */
  word: number;
  /** Left out while a film is being made, when there is nothing to scrub. */
  onScrub?: (time: number, phase: "start" | "move" | "end") => void;
}

/** The sentence is the timeline: it lights up as the film plays, and dragging along it scrubs. */
export function Sentence({ prompt, beats, seconds, word, onScrub }: Props) {
  const line = useRef<HTMLDivElement>(null);
  const words = prompt.split(" ");

  function timeUnder(event: PointerEvent): number {
    let best = 0;
    let part = 0;
    let nearest = Infinity;
    const spans = [...line.current!.querySelectorAll("span")];
    for (const [i, span] of spans.entries()) {
      const box = span.getBoundingClientRect();
      const dx = Math.max(box.left - event.clientX, 0, event.clientX - box.right);
      const dy = Math.max(box.top - event.clientY, 0, event.clientY - box.bottom);
      // Being on the right line matters more than being near a word on another one.
      const away = dx + dy * 20;
      if (away < nearest) [nearest, best, part] = [away, i, (event.clientX - box.left) / box.width];
    }
    return timeIn(beats, seconds, best, part);
  }

  function drag(event: PointerEvent, phase: "start" | "move" | "end") {
    if (!onScrub || (phase === "start" ? event.button !== 0 : !line.current!.hasPointerCapture(event.pointerId))) return;
    if (phase === "start") line.current!.setPointerCapture(event.pointerId);
    onScrub(timeUnder(event), phase);
  }

  function key(event: KeyboardEvent) {
    if (!onScrub) return;
    const last = words.length - 1;
    const to = { ArrowRight: word + 1, ArrowUp: word + 1, ArrowLeft: word - 1, ArrowDown: word - 1, Home: 0, End: last }[event.key];
    if (to === undefined) return;
    event.preventDefault();
    onScrub(timeIn(beats, seconds, Math.min(Math.max(to, 0), last), 0.02), "start");
  }

  return (
    <div
      ref={line}
      className="sentence"
      data-scrub={onScrub ? "" : undefined}
      onPointerDown={(e) => drag(e, "start")}
      onPointerMove={(e) => drag(e, "move")}
      onPointerUp={(e) => drag(e, "end")}
      onPointerCancel={(e) => drag(e, "end")}
      onKeyDown={key}
      {...(onScrub && {
        role: "slider",
        tabIndex: 0,
        "aria-label": "Position in the film, by word",
        "aria-valuemin": 1,
        "aria-valuemax": words.length,
        "aria-valuenow": Math.max(word, 0) + 1,
        "aria-valuetext": words[Math.max(word, 0)],
      })}
    >
      {words.map((text, i) => (
        <span key={i} data-when={i < word ? "past" : i === word ? "now" : "next"}>
          {text}{" "}
        </span>
      ))}
    </div>
  );
}
