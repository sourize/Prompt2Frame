import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { handle } from "../api/studio.js";

const realFetch = globalThis.fetch;
afterEach(() => (globalThis.fetch = realFetch));

function backend(status, type, body = "{}") {
  const seen = [];
  globalThis.fetch = async (url, init) => {
    seen.push({ url, ...init });
    return new Response(body, { status, headers: { "content-type": type } });
  };
  return seen;
}
const get = (path, headers) => new Request(`https://site.test/api/studio?path=${path}`, { headers });
const code = async (response) => (await response.json()).error.code;

test("only the four routes are forwarded", async () => {
  const seen = backend(200, "application/json");
  for (const path of ["metrics", "docs", "..%2Fhealth", "jobs%2F..%2F..%2Fetc", "%2F%2Fevil.test", "jobs%2Fabcdefgh%2Fother", "health%3Fx=1", "https:%2F%2Fevil.test"]) {
    assert.equal((await handle(get(path), {})).status, 404, path);
  }
  assert.equal((await handle(new Request("https://site.test/api/health", { method: "POST", body: "{}" }), {})).status, 404);
  assert.equal(seen.length, 0);
  assert.equal((await handle(new Request("https://site.test/api/jobs/abcdefgh1234?since=7"), {})).status, 200);
  assert.match(seen[0].url, /\/jobs\/abcdefgh1234\?since=7$/);
});

test("tokens go to the backend and never to the browser", async () => {
  const seen = backend(200, "application/json");
  const env = { HF_TOKEN: "hf", PROXY_SECRET: "ps", BACKEND_URL: "https://b.test/" };
  const response = await handle(get("health", { "x-real-ip": "1.2.3.4", "x-visitor-ip": "9.9.9.9" }), env);
  assert.deepEqual(
    [seen[0].url, seen[0].headers.Authorization, seen[0].headers["X-Proxy-Secret"], seen[0].headers["X-Visitor-IP"]],
    ["https://b.test/health", "Bearer hf", "ps", "1.2.3.4"],
  );
  assert.ok(![...response.headers.values()].some((v) => v.includes("hf") || v.includes("ps")));
});

test("host pages become plain states", async () => {
  backend(404, "text/html", "<html>");
  assert.equal(await code(await handle(get("health"), {})), "offline");
  backend(503, "text/html", "<html>");
  assert.equal(await code(await handle(get("health"), {})), "asleep");
  backend(200, "text/html", "<html>");
  assert.equal(await code(await handle(get("jobs%2Fabcdefgh%2Ffilm.mp4"), {})), "asleep");
  globalThis.fetch = async () => {
    throw new Error("secret address");
  };
  assert.equal(await code(await handle(get("health"), {})), "asleep");
});

test("other sites and big bodies are refused", async () => {
  const seen = backend(202, "application/json");
  const post = (body, origin) =>
    new Request("https://site.test/api/studio?path=jobs", { method: "POST", body, headers: { origin } });
  assert.equal((await handle(post("{}", "https://evil.test"), {})).status, 403);
  assert.equal((await handle(post("x".repeat(5000), "https://site.test"), {})).status, 413);
  assert.equal((await handle(post("{}", "https://site.test"), {})).status, 202);
  assert.equal(seen.length, 1);
});
