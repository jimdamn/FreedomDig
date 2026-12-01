# FreedomDig website

A lean Cloudflare Worker that serves the project page and two forms: an updates sign-up and a petition. It has no runtime dependencies. Wrangler is the only dev dependency.

```
site/
  wrangler.jsonc        Worker config: assets, D1, rate limit, vars
  src/index.js          Worker: security headers, /api routes, validation
  public/               index.html, privacy.html, 404.html, app.js, styles.css, robots.txt
  migrations/           D1 schema
```

## API

| Route | Purpose |
|---|---|
| `GET /api/config` | Public Turnstile site key |
| `GET /api/rulebook` | `CLAUDE.md` from `RULEBOOK_URL` (GitHub raw), edge-cached 10 min, 64 KB cap |
| `GET /api/petition/count` | Signature count (cached 60 s) |
| `POST /api/subscribe` | `{email, consent, turnstile}` |
| `POST /api/sign` | `{email, first_initial, last_name, city, state, updates, turnstile}` |

## Security measures

**In code**
- **Turnstile:** verified server-side on every form submission. Checks the action, and the hostname once `EXPECTED_HOSTNAME` is set. Fails closed if the secret is missing.
- **Rate limiting:** Workers Rate Limiting binding, 5 form posts per minute per IP per route.
- **Request checks:** same-origin `Origin` check (CSRF), JSON-only, 4 KB body cap, GET/HEAD only for pages.
- **Database:** parameterized D1 queries only, and the schema has length and `CHECK` constraints.
- **Strict validation:** email format, one-letter initial, letters-only names and towns, U.S. state from a fixed list (50 states + DC).
- **No email enumeration:** duplicate sign-ups and signatures get the same reply as new ones.
- **Security headers on every response:** strict CSP (no inline script or style), HSTS, `nosniff`, `X-Frame-Options: DENY`, Referrer-Policy, Permissions-Policy, COOP, CORP.
- **Logging:** structured logs that never contain personal data.
- **Secrets:** stored only via `wrangler secret`, never in files.

**In the Cloudflare dashboard (do these after attaching a custom domain; `workers.dev` has no zone settings)**
- SSL/TLS: Full (strict), Always Use HTTPS, minimum TLS 1.2, HSTS.
- DNSSEC on.
- WAF: Cloudflare Managed Ruleset on (free plan: the Free Managed Ruleset).
- Security → Bots: Bot Fight Mode on.
- Optional WAF rate limiting rule on `/api/*` as a second layer.
- Turnstile widget restricted to your domain.
- Disable the `workers.dev` route once the custom domain works, so traffic can't bypass the zone's protections.

## Setup

```
cd site
npm install
npx wrangler login
npx wrangler d1 create freedomdig          # copy database_id into wrangler.jsonc
npm run db:migrate:local
cp .dev.vars.example .dev.vars             # Turnstile test secret
npm test                                   # smoke tests, mocked bindings
npm run dev                                # http://localhost:8787
```

## Deploy

1. In the Cloudflare dashboard, create a Turnstile widget for your domain. Put the **site key** in `wrangler.jsonc` (`TURNSTILE_SITE_KEY`) and set `EXPECTED_HOSTNAME`.
2. `npx wrangler secret put TURNSTILE_SECRET` and paste the **secret key**.
3. Apply the schema to the live database: `npm run db:migrate:remote`.
4. Publish the Worker: `npm run deploy`.
5. Attach a custom domain and apply the dashboard settings above.

## Before launch

- **Petition wording:** replace the placeholder petition text in `public/index.html`.
- **Privacy policy:** have `public/privacy.html` reviewed.
- **Email sending:** not built yet. Before sending any updates, add unsubscribe handling (required by CAN-SPAM) and consider double opt-in.

## Exporting data

`npx wrangler d1 execute freedomdig --remote --command "SELECT ..."`. Never commit exports; they contain personal data.
