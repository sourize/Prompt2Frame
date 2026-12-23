// A film knows when each word of its sentence begins. This turns time into words.

/** Index of the word being shown at a time, or -1 before the first. */
export function wordAt(beats: number[], time: number): number {
  let at = -1;
  for (let i = 0; i < beats.length && beats[i]! <= time + 0.001; i++) at = i;
  return at;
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
