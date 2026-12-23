// A film knows when each word of its sentence begins. These turn time into words and back.

/** Index of the word being shown at a time, or -1 before the first. */
export function wordAt(beats: number[], time: number): number {
  let at = -1;
  for (let i = 0; i < beats.length && beats[i]! <= time + 0.001; i++) at = i;
  return at;
}

/** The moment a fraction of the way through a word. */
export function timeIn(beats: number[], seconds: number, word: number, part: number): number {
  const from = beats[word] ?? 0;
  const to = beats[word + 1] ?? seconds;
  return Math.min(from + (to - from) * Math.min(Math.max(part, 0), 1), Math.max(seconds - 0.05, 0));
}

export function clock(seconds: number): string {
  if (seconds >= 5400) return `${Math.round(seconds / 3600)} hours`;
  if (seconds >= 120) return `${Math.ceil(seconds / 60)} minutes`;
  const whole = Math.max(1, Math.ceil(seconds));
  return whole === 1 ? "1 second" : `${whole} seconds`;
}

export function fileName(prompt: string): string {
  const words = prompt.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return `${words.slice(0, 48).replace(/-$/, "") || "film"}.mp4`;
}
