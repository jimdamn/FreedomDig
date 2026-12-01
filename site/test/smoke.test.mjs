// Smoke tests for the Worker with mocked bindings. Run: node --test site/test/
import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

const ORIGIN = "https://example.org";

function makeEnv({ limited = false, turnstileOk = true, rulebookOk = true } = {}) {
  const rows = { subscribers: new Set(), signatures: new Map() };
  const stmt = (sql) => ({
    bind(...args) { this.args = args; return this; },
    async run() { exec(sql, this.args); return { success: true }; },
    async first() { return { n: rows.signatures.size }; },
  });
  function exec(sql, args) {
    if (sql.includes("INTO subscribers")) rows.subscribers.add(args[0]);
    else if (sql.includes("INTO signatures") && !rows.signatures.has(args[0])) rows.signatures.set(args[0], args);
  }
  globalThis.fetch = async (url) => {
    if (String(url).includes("raw.githubusercontent.com")) {
      return rulebookOk ? new Response("# Rules\n1. Read-only.") : new Response("nope", { status: 404 });
    }
    return new Response(JSON.stringify({ success: turnstileOk, hostname: "example.org" }));
  };
  return {
    rows,
    env: {
      RULEBOOK_URL: "https://raw.githubusercontent.com/example/repo/main/CLAUDE.md",
      TURNSTILE_SECRET: "test",
      TURNSTILE_SITE_KEY: "site",
      EXPECTED_HOSTNAME: "",
      FORM_LIMITER: { limit: async () => ({ success: !limited }) },
      ASSETS: { fetch: async () => new Response("<html></html>", { headers: { "Content-Type": "text/html" } }) },
      DB: {
        prepare: (sql) => stmt(sql),
        batch: async (stmts) => { for (const s of stmts) await s.run(); return []; },
      },
    },
  };
}

function post(path, body, headers = {}) {
  const text = JSON.stringify(body);
  return new Request(ORIGIN + path, {
    method: "POST",
    body: text,
    headers: { Origin: ORIGIN, "Content-Type": "application/json", "Content-Length": String(text.length), ...headers },
  });
}

const good = { email: "A@Example.com", first_initial: "j", last_name: "O'Neil-Smith", city: "St. Louis", state: "mo", updates: true, turnstile: "tok" };

test("pages carry security headers", async () => {
  const { env } = makeEnv();
  const r = await worker.fetch(new Request(ORIGIN + "/"), env, {});
  assert.equal(r.status, 200);
  assert.match(r.headers.get("Content-Security-Policy"), /frame-ancestors 'none'/);
  assert.ok(r.headers.get("Strict-Transport-Security"));
});

test("valid signature is stored normalized and subscribes when asked", async () => {
  const { env, rows } = makeEnv();
  const r = await worker.fetch(post("/api/sign", good), env, {});
  assert.equal(r.status, 200);
  assert.deepEqual(rows.signatures.get("a@example.com"), ["a@example.com", "J", "O'Neil-Smith", "St. Louis", "MO"]);
  assert.ok(rows.subscribers.has("a@example.com"));
});

test("duplicate signature gets the same reply and is not double counted", async () => {
  const { env, rows } = makeEnv();
  const a = await (await worker.fetch(post("/api/sign", good), env, {})).json();
  const b = await (await worker.fetch(post("/api/sign", { ...good, last_name: "Other" }), env, {})).json();
  assert.deepEqual(a, b);
  assert.equal(rows.signatures.size, 1);
});

test("rejects non-U.S. state, bad names, bad email", async () => {
  const { env } = makeEnv();
  for (const bad of [{ state: "ON" }, { last_name: "<script>" }, { city: "123" }, { email: "nope" }, { first_initial: "JJ" }]) {
    const r = await worker.fetch(post("/api/sign", { ...good, ...bad }), env, {});
    assert.equal(r.status, 400, JSON.stringify(bad));
  }
});

test("blocks cross-origin, failed Turnstile, rate limit, oversize", async () => {
  assert.equal((await worker.fetch(post("/api/sign", good, { Origin: "https://evil.test" }), makeEnv().env, {})).status, 403);
  assert.equal((await worker.fetch(post("/api/sign", good), makeEnv({ turnstileOk: false }).env, {})).status, 403);
  assert.equal((await worker.fetch(post("/api/sign", good), makeEnv({ limited: true }).env, {})).status, 429);
  assert.equal((await worker.fetch(post("/api/sign", { ...good, pad: "x".repeat(5000) }), makeEnv().env, {})).status, 413);
});

test("subscribe requires consent", async () => {
  const { env, rows } = makeEnv();
  assert.equal((await worker.fetch(post("/api/subscribe", { email: "b@example.com", turnstile: "t" }), env, {})).status, 400);
  assert.equal((await worker.fetch(post("/api/subscribe", { email: "b@example.com", consent: true, turnstile: "t" }), env, {})).status, 200);
  assert.ok(rows.subscribers.has("b@example.com"));
});

test("rulebook is served as plain text with security headers, 502 when unavailable", async () => {
  const ok = await worker.fetch(new Request(ORIGIN + "/api/rulebook"), makeEnv().env, {});
  assert.equal(ok.status, 200);
  assert.match(ok.headers.get("Content-Type"), /^text\/plain/);
  assert.ok(ok.headers.get("Content-Security-Policy"));
  assert.equal(await ok.text(), "# Rules\n1. Read-only.");
  const bad = await worker.fetch(new Request(ORIGIN + "/api/rulebook"), makeEnv({ rulebookOk: false }).env, {});
  assert.equal(bad.status, 502);
});

test("home page has full state names with 51 two-letter values", async () => {
  const { readFile } = await import("node:fs/promises");
  const html = await readFile(new URL("../public/index.html", import.meta.url), "utf8");
  const values = [...html.matchAll(/<option value="([A-Z]{2})">([A-Za-z ]{4,})<\/option>/g)];
  assert.equal(values.length, 51);
  assert.ok(!/<script>/.test(html), "no inline scripts (CSP)");
});

test("count endpoint and unknown API route", async () => {
  const { env } = makeEnv();
  assert.deepEqual(await (await worker.fetch(new Request(ORIGIN + "/api/petition/count"), env, {})).json(), { count: 0 });
  assert.equal((await worker.fetch(new Request(ORIGIN + "/api/nope"), env, {})).status, 404);
});
