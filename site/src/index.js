// FreedomDig site Worker: serves static pages and two form APIs (updates sign-up, petition).
// No dependencies. No request state at module level. Never logs personal data.

const STATES = new Set([
  "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA", "KS",
  "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC",
  "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
]);
const EMAIL_RE = /^[^\s@<>()[\]\\,;:"]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$/;
const NAME_RE = /^[\p{L}][\p{L}\p{M} .'’-]{0,49}$/u;
const CITY_RE = /^[\p{L}][\p{L}\p{M} .'’-]{0,59}$/u;
const MAX_BODY = 4096;

const SECURITY_HEADERS = {
  "Content-Security-Policy": [
    "default-src 'self'",
    "script-src 'self' https://challenges.cloudflare.com",
    "frame-src https://challenges.cloudflare.com",
    "connect-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "upgrade-insecure-requests",
  ].join("; "),
  "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()",
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Resource-Policy": "same-origin",
};

function withHeaders(resp, extra = {}) {
  const r = new Response(resp.body, resp);
  for (const [k, v] of Object.entries({ ...SECURITY_HEADERS, ...extra })) r.headers.set(k, v);
  return r;
}

function json(status, obj) {
  return withHeaders(new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" },
  }));
}

function log(event, fields = {}) {
  // Structured, PII-free logging.
  console.log(JSON.stringify({ event, ...fields }));
}

// Same-origin POST, JSON, small body, rate limited. Returns [body, errorResponse].
async function readForm(request, env) {
  const url = new URL(request.url);
  if (request.headers.get("Origin") !== url.origin) return [null, json(403, { error: "Bad origin." })];
  if (!(request.headers.get("Content-Type") || "").startsWith("application/json")) {
    return [null, json(415, { error: "Expected JSON." })];
  }
  const len = Number(request.headers.get("Content-Length") || 0);
  if (len > MAX_BODY) return [null, json(413, { error: "Request too large." })];

  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const { success } = await env.FORM_LIMITER.limit({ key: `${ip}:${url.pathname}` });
  if (!success) return [null, json(429, { error: "Too many requests. Try again in a minute." })];

  const text = await request.text(); // bounded: Content-Length checked above, re-checked here
  if (text.length > MAX_BODY) return [null, json(413, { error: "Request too large." })];
  try {
    const body = JSON.parse(text);
    if (!body || typeof body !== "object") throw new Error("not an object");
    return [body, null];
  } catch {
    return [null, json(400, { error: "Invalid JSON." })];
  }
}

async function verifyTurnstile(token, action, request, env) {
  if (typeof token !== "string" || !token || token.length > 2048) return false;
  if (!env.TURNSTILE_SECRET) {
    log("turnstile_secret_missing");
    return false; // fail closed
  }
  const form = new FormData();
  form.append("secret", env.TURNSTILE_SECRET);
  form.append("response", token);
  const ip = request.headers.get("CF-Connecting-IP");
  if (ip) form.append("remoteip", ip);
  const resp = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", { method: "POST", body: form });
  if (!resp.ok) return false;
  const out = await resp.json();
  if (!out.success) return false;
  if (env.EXPECTED_HOSTNAME && out.hostname !== env.EXPECTED_HOSTNAME) return false;
  if (out.action && out.action !== action) return false;
  return true;
}

function cleanEmail(v) {
  if (typeof v !== "string") return null;
  const e = v.trim().toLowerCase();
  return e.length <= 254 && EMAIL_RE.test(e) ? e : null;
}

function cleanText(v, re) {
  if (typeof v !== "string") return null;
  const t = v.normalize("NFC").trim().replace(/\s+/g, " ");
  return re.test(t) ? t : null;
}

async function subscribe(request, env) {
  const [body, err] = await readForm(request, env);
  if (err) return err;
  if (!(await verifyTurnstile(body.turnstile, "subscribe", request, env))) {
    return json(403, { error: "Verification failed. Please retry." });
  }
  const email = cleanEmail(body.email);
  if (!email) return json(400, { error: "Enter a valid email address." });
  if (body.consent !== true) return json(400, { error: "Please confirm you want to receive updates." });
  await env.DB.prepare("INSERT INTO subscribers (email) VALUES (?) ON CONFLICT(email) DO NOTHING").bind(email).run();
  log("subscribe_ok");
  // Same reply whether new or existing: does not reveal who is on the list.
  return json(200, { ok: true, message: "Thanks. You're on the updates list." });
}

async function sign(request, env) {
  const [body, err] = await readForm(request, env);
  if (err) return err;
  if (!(await verifyTurnstile(body.turnstile, "sign", request, env))) {
    return json(403, { error: "Verification failed. Please retry." });
  }
  const email = cleanEmail(body.email);
  const initial = typeof body.first_initial === "string" ? body.first_initial.trim().toUpperCase() : "";
  const last = cleanText(body.last_name, NAME_RE);
  const city = cleanText(body.city, CITY_RE);
  const state = typeof body.state === "string" ? body.state.trim().toUpperCase() : "";
  const errors = [];
  if (!email) errors.push("a valid email address");
  if (!/^\p{Lu}$/u.test(initial)) errors.push("your first initial (one letter)");
  if (!last) errors.push("your last name (letters, spaces, hyphens, apostrophes)");
  if (!city) errors.push("your U.S. city or town");
  if (!STATES.has(state)) errors.push("your U.S. state");
  if (errors.length) return json(400, { error: `Please provide ${errors.join(", ")}.` });

  const stmts = [
    env.DB.prepare(
      "INSERT INTO signatures (email, first_initial, last_name, city, state) VALUES (?, ?, ?, ?, ?) " +
      "ON CONFLICT(email) DO NOTHING"
    ).bind(email, initial, last, city, state),
  ];
  if (body.updates === true) {
    stmts.push(env.DB.prepare("INSERT INTO subscribers (email) VALUES (?) ON CONFLICT(email) DO NOTHING").bind(email));
  }
  await env.DB.batch(stmts);
  log("sign_ok", { updates: body.updates === true });
  // Same reply for new and duplicate signatures: does not reveal whether an email already signed.
  return json(200, { ok: true, message: "Thank you for signing. Each email address counts once." });
}

// The agents' rulebook, loaded live from the repository so the page always matches it. Cached at the edge.
const RULEBOOK_MAX = 65536;
async function rulebook(env) {
  const resp = await fetch(env.RULEBOOK_URL, { cf: { cacheTtl: 600, cacheEverything: true } });
  const len = Number(resp.headers.get("Content-Length") || 0);
  if (!resp.ok || len > RULEBOOK_MAX) {
    log("rulebook_fetch_failed", { status: resp.status, len });
    return json(502, { error: "Rulebook unavailable." });
  }
  const text = await resp.text(); // bounded: Content-Length checked above, re-checked here
  if (text.length > RULEBOOK_MAX) return json(502, { error: "Rulebook unavailable." });
  return withHeaders(new Response(text, {
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "public, max-age=300" },
  }));
}

async function petitionCount(env) {
  const row = await env.DB.prepare("SELECT COUNT(*) AS n FROM signatures").first();
  return withHeaders(new Response(JSON.stringify({ count: row ? row.n : 0 }), {
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=60" },
  }));
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    try {
      if (url.pathname.startsWith("/api/")) {
        const route = `${request.method} ${url.pathname}`;
        switch (route) {
          case "GET /api/config":
            return json(200, { turnstileSiteKey: env.TURNSTILE_SITE_KEY });
          case "GET /api/rulebook":
            return await rulebook(env);
          case "GET /api/petition/count":
            return await petitionCount(env);
          case "POST /api/subscribe":
            return await subscribe(request, env);
          case "POST /api/sign":
            return await sign(request, env);
          default:
            return json(404, { error: "Not found." });
        }
      }
      if (request.method !== "GET" && request.method !== "HEAD") {
        return withHeaders(new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } }));
      }
      return withHeaders(await env.ASSETS.fetch(request));
    } catch (e) {
      log("unhandled_error", { path: url.pathname, name: e && e.name, message: e && e.message });
      return json(500, { error: "Something went wrong. Please try again later." });
    }
  },
};
