export type Ground = "day" | "night";

export interface Problem {
  code: string;
  message: string;
  retryAfter: number;
}

export interface Job {
  id: string;
  prompt: string;
  ground: Ground;
  state: "queued" | "writing" | "rehearsing" | "drawing" | "checking" | "done" | "failed";
  ahead: number;
  attempt: number;
  note: string;
  frame: number;
  frames: number;
  seconds: number;
  beats: number[];
  script: string;
  took: number;
  error: Problem | null;
  stills: { frame: number; jpeg: string }[];
}

export class Failure extends Error {
  readonly problem: Problem;
  constructor(problem: Problem) {
    super(problem.message);
    this.problem = problem;
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/${path}`, { signal: AbortSignal.timeout(30_000), ...init });
  } catch {
    throw new Failure({ code: "asleep", message: "No answer from the server.", retryAfter: 0 });
  }
  const body = await response.json().catch(() => null);
  if (response.ok && body) return body as T;
  throw new Failure(body?.error ?? { code: "asleep", message: "The server is not answering yet.", retryAfter: 0 });
}

export const health = () => call<{ ok: boolean }>("health");

export const ask = (prompt: string, ground: Ground, from?: string) =>
  call<Job>("jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt, ground, from }),
  });

export const look = (id: string, since = -1) => call<Job>(`jobs/${encodeURIComponent(id)}?since=${since}`);

export async function film(id: string): Promise<Blob> {
  const response = await fetch(`/api/jobs/${encodeURIComponent(id)}/film.mp4`).catch(() => null);
  if (!response?.ok) throw new Failure({ code: "gone", message: "The film did not arrive.", retryAfter: 0 });
  return response.blob();
}
