// The only way in from the browser. It forwards four exact routes and nothing else,
// so the backend address and its tokens stay on the server.

const BACKEND = "https://sourize-prompt2frame-backend.hf.space";
const ID = "[\\w-]{8,32}";
const ROUTES = [
  ["GET", /^health$/],
  ["POST", /^jobs$/],
  ["GET", new RegExp(`^jobs/${ID}$`)],
  ["GET", new RegExp(`^jobs/${ID}/film\\.mp4$`)],
];
const MAX_BODY = 4096;

export function problem(status, code, message) {
  return Response.json({ error: { code, message, retryAfter: 0 } }, { status, headers: { "Cache-Control": "no-store" } });
}

export async function handle(request, env = process.env) {
  const url = new URL(request.url);
  const path = url.searchParams.get("path") ?? url.pathname.replace(/^\/api\//, "");
  if (!ROUTES.some(([method, route]) => method === request.method && route.test(path))) {
    return problem(404, "not_found", "Nothing here.");
  }

  const headers = {};
  if (env.HF_TOKEN) headers.Authorization = `Bearer ${env.HF_TOKEN}`;
  if (env.PROXY_SECRET) {
    headers["X-Proxy-Secret"] = env.PROXY_SECRET;
    // Vercel sets x-real-ip itself and drops any value the visitor sends.
    headers["X-Visitor-IP"] = request.headers.get("x-real-ip") ?? "unknown";
  }

  let body;
  if (request.method === "POST") {
    // Sites elsewhere must not spend a visitor's quota from their browser.
    const origin = request.headers.get("origin");
    if (origin && new URL(origin).host !== (request.headers.get("x-forwarded-host") ?? url.host)) {
      return problem(403, "forbidden", "Not from here.");
    }
    body = await request.text();
    if (body.length > MAX_BODY) return problem(413, "too_long", "That is too long.");
    headers["Content-Type"] = "application/json";
  }

  const since = url.searchParams.get("since");
  const query = since && /^-?\d{1,6}$/.test(since) ? `?since=${since}` : "";
  const backend = (env.BACKEND_URL || env.VITE_BACKEND_URL || BACKEND).replace(/\/$/, "");
  let answer;
  try {
    answer = await fetch(`${backend}/${path}${query}`, {
      method: request.method,
      headers,
      body,
      redirect: "manual",
      signal: AbortSignal.timeout(25_000),
    });
  } catch {
    return problem(503, "asleep", "The server is not answering yet.");
  }

  // The host answers with its own HTML pages when the backend is asleep, building, private or gone.
  const type = answer.headers.get("content-type") ?? "";
  const film = path.endsWith(".mp4") && answer.ok;
  if (film ? !type.startsWith("video/mp4") : !type.startsWith("application/json")) {
    return answer.status === 404 || answer.status === 401
      ? problem(503, "offline", "The drawing server is offline.")
      : problem(503, "asleep", "The server is waking up.");
  }
  const out = new Headers({ "Content-Type": type, "X-Content-Type-Options": "nosniff" });
  for (const name of ["content-length", "cache-control", "retry-after"]) {
    const value = answer.headers.get(name);
    if (value) out.set(name, value);
  }
  return new Response(answer.body, { status: answer.status, headers: out });
}

export const GET = (request) => handle(request);
export const POST = (request) => handle(request);
