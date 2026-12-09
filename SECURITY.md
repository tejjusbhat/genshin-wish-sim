# Security

## Reporting a problem

Please report vulnerabilities privately, using GitHub's "Report a vulnerability" (Security tab
of the repository), not in a public issue. Include what you found and how to reproduce it.

## How the hosted app is protected

- **Access keys.** With `WISHSIM_API_KEYS` set, every `/api/*` route except `/api/health` needs
  a key (`Authorization: Bearer` or `X-API-Key`). The server stores only SHA-256 hashes of keys
  and compares them in constant time. Keys are 32 random bytes (`python -m api.keys new`).
  `WISHSIM_ENV=production` (the Docker default) refuses to start without keys.
- **Abuse limits.** Per-key rate limit on simulations (default 30/min), throttling of failed key
  attempts per address (20/min), at most 2 simulations at once, a work cap that lowers the trial
  count of very large requests, request bodies capped at 16 KB, and strict input validation
  (pydantic) on every field. The rate limiter is in memory, so it applies per process.
- **Browser hardening.** Content-Security-Policy without inline scripts or styles, no framing
  (`frame-ancestors 'none'`, `X-Frame-Options: DENY`), `nosniff`, `no-referrer`, HSTS in
  production. No CORS headers are sent, so other sites cannot call the API from a browser.
  Text from responses is HTML-escaped before it is shown.
- **Smaller surface.** API docs and the OpenAPI schema are off when keys are on; no server header.
  The container runs as an unprivileged user; dependencies are pinned and checked with
  `pip-audit -r requirements.txt`.
- **Caches.** Result-cache file names are SHA-256 hashes of the validated request, the cache is
  bounded by file count, and cached data is never executed.

## Things to know when you host it

- Serve it over HTTPS only; the key is sent with every request.
- The key is kept in the browser's localStorage (or sessionStorage if "Remember" is off). Anyone
  with access to that browser profile can read it. Use "Access key" > "Forget key" on shared
  machines, and revoke a leaked key by deleting its entry from `WISHSIM_API_KEYS`.
- Never commit `.env` or real keys. `.env` is git- and docker-ignored; use `.env.example` as the
  template.
- Behind a reverse proxy, set `FORWARDED_ALLOW_IPS` so rate limits see client addresses, and
  `WISHSIM_ALLOWED_HOSTS` to your domain.
