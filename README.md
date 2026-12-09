# Wish Simulator

How many wishes will C2 cost you? Roughly 246, but anywhere from 163 to 323 depending on luck.

This is a Monte Carlo simulator for Genshin Impact wishes. It plays out every pull, one at a
time and tens of thousands of times over, following the banner rules: soft and hard pity, the 50/50,
Capturing Radiance, Epitomized Path and starglitter refunds. Then it reports what usually happens
and how far good and bad luck can move that. It comes with a JSON API and a small web UI.

![Recommendations page: lucky, typical and unlucky primogem costs for C0-C6, R1-R5 and combinations](docs/recommendations.png)

<sub>The Recommendations page. Each row is 50,000 simulated accounts starting from zero pity.
Lucky is the best 10% of runs, typical the median, unlucky the worst 10%.</sub>

## What it answers

- **I have this many primogems. What do I get?** Give it your fates, primogems, pity and
  guarantee, and it returns the copies you can expect: lucky, typical and unlucky.
- **I want C2 (or R1, or C6 R5). What will it cost?** It returns the primogem cost as a
  distribution, from the 10th to the 99th percentile.
- **Two characters and both signature weapons on one budget?** Whale mode plans the whole
  sequence, carrying pity, the weapon path and one shared starglitter pool from step to step.

Every run is simulated twice, with and without starglitter, so you can see what the refunds are
worth.

## Quick start

```bash
pip install -r requirements.txt
uvicorn api.main:app --reload
```

Open <http://localhost:8000> for the simulator and `/recommendations.html` for the table above.
Interactive API docs are at `/api/docs`.

There is also a command line:

```bash
python -m wishsim character --primogems 16000 --pity5 30 --guaranteed5
python -m wishsim weapon --goal 1 --intertwined 20
```

Tests:

```bash
pip install -r requirements-dev.txt
pytest
```

## How it works

```
wishsim/          the simulator (numpy only)
  config.py         banners, fate types, pity curves
  models.py         SimRequest, Resources, PlayerState, Assumptions
  banners/          one rules class per banner: character, weapon, standard
  engine.py         the vectorised wish loop
  plan.py           whale mode: several banners on one budget
  starglitter.py    refund table
  analysis.py       the summaries the API returns
  precompute.py     builds data/
api/              FastAPI app: validation, routes, caching, access keys
web/              static UI, vanilla JS and hand-drawn SVG charts, no build step
data/             precomputed goal costs and the recommendations table
tests/            pytest
```

All trials advance together as numpy arrays, so 50,000 accounts cost about as much as a
handful of Python loops. A live run takes 1 to 20 seconds, depending on its size.

Most "reach a goal" questions don't need a live run. `python -m wishsim.precompute` simulates every
5-star start state (pity, guarantee, 50/50 history or fate point, copies owned) for every goal,
50,000 trials each, and stores the percentiles in `data/goal_cache.npz`. Matching requests are
answered from that table in under a millisecond. Everything else is cached after its first run,
in memory and on disk. Both caches carry a fingerprint of the simulator code and are ignored
when the model changes.

## Model

The numbers are only as good as the assumptions, so here they are:

| | Source / assumption |
|---|---|
| Pity curves | genshin-wishes.com (25M wishes), the same model hutaobot.moe uses |
| Capturing Radiance | OneBST's counter model (4M wishes). The chance at counter 2 is unmeasured; the default 10% gives a long-run 50/50 win rate of about 55%, and it is adjustable |
| Weapon banner | One fate point guarantees the chosen weapon (5.0 and later). Every non-chosen 5-star counts toward it |
| Off-rate 4-stars | About 15% characters on the character banner, 92.5% on the weapon banner |
| Starglitter | Two of the three featured 4-stars are C6, the third is whatever you enter; other characters are owned but not maxed |
| Caps | Results stop at C6 and R5. Copies beyond that count as `excess_copies` (starglitter only) |

Known gaps: whether a standard 5-star weapon grants a fate point is disputed. The standard
banner reports totals only. Whale mode assumes both signature weapons share one banner.

## API

| Route | |
|---|---|
| `POST /api/simulate` | one banner: expected haul for a budget, or cost of a goal |
| `POST /api/plan` | whale mode: one or two characters and their weapons on one budget |
| `GET /api/recommendations` | the table behind the Recommendations page |
| `GET /api/meta` | banners, fate types, per-tab wish limits |
| `GET /api/cache` | whether the precomputed table is loaded and current |
| `GET /api/health` | health check, no key needed |

<details>
<summary><code>POST /api/simulate</code></summary>

```json
{
  "banner": "character",
  "resources": {"primogems": 16000, "intertwined_fates": 10, "acquaint_fates": 0},
  "pity": {"five_star": 30, "four_star": 0, "guaranteed_five_star": true,
           "guaranteed_four_star": false, "radiance_counter": 1,
           "fate_point": 0, "epitomized_path": true},
  "collection": {"featured_copies": 0, "third_banner_four_star_copies": 0},
  "goal_copies": null,
  "advanced": {"trials": 50000, "seed": null, "win_rate_5050": 0.5, "radiance_chance_at_2": 0.10}
}
```

- `goal_copies: null` spends the available wishes and returns the expected haul in
  `target.outcomes` (lucky / typical / unlucky = 90th / 50th / 10th percentile of new copies).
- `goal_copies: 3` (C2, or R3 for a weapon) returns the cost distribution, `p10` to `p99`.
- `featured_copies` is what you own now: 0 = none, 1 = C0, 7 = C6; for weapons 5 = R5.
- `radiance_counter` is the hidden Capturing Radiance counter (0-3). The UI asks for "50/50s
  lost since your last win" instead: a new account is 1, and a Radiance win counts as 1 loss.
- Only the banner's own fate type counts (Intertwined for event banners, Acquaint for standard).
  Primogems convert at 160 each, and starglitter refunds come back in the same fate type.
- One request is capped at 500 wishes; use `/api/plan` for more.

</details>

<details>
<summary><code>POST /api/plan</code> (whale mode)</summary>

```json
{
  "resources": {"primogems": 160000, "intertwined_fates": 0},
  "character_pity": {"five_star": 0, "four_star": 0, "guaranteed_five_star": false,
                     "guaranteed_four_star": false, "radiance_counter": 1},
  "weapon_pity": {"five_star": 0, "four_star": 0, "guaranteed_five_star": false,
                  "guaranteed_four_star": false, "fate_point": 0},
  "units": [{"char_owned": 0, "char_goal": 7, "weapon_owned": 0, "weapon_goal": 5},
            {"char_owned": 0, "char_goal": 7, "weapon_owned": 0, "weapon_goal": 5}],
  "advanced": {"trials": 50000, "seed": null}
}
```

Pull order: character A to C0, weapon A to R1, then B and weapon B, then each one up to its goal
in the same order. Character pity carries over. The weapon path switches to the next weapon, and
the other featured weapon counts toward its own goal. Up to 1,730 wishes, the average cost of
C6 R5 on two characters.

The response lists `milestones` with cumulative `primogems_needed` and `p_within_budget`, and
`reached.outcomes` for how far the budget gets.

</details>

## Deploying

The simulation runs on the server, so this needs a Python host. Static hosting won't do.

**1. Make an access key.**

```bash
python -m api.keys new <name>
```

This prints a random key once (keep it somewhere safe) and a line like
`WISHSIM_API_KEYS=<name>:<sha256>`. Only the hash goes on the server. For more users, add more
entries separated by commas; delete an entry to revoke it.

**2. Run it.** With Docker (Fly.io, Railway, Cloud Run, any VPS):

```bash
docker build -t wish-sim .
docker run -p 8000:8000 --env-file .env wish-sim     # start from .env.example
```

The image runs as a non-root user and won't start without keys. On Render or Heroku-style hosts,
build with `pip install -r requirements.txt` and start with
`uvicorn api.main:app --host 0.0.0.0 --port $PORT --proxy-headers --no-server-header`.

**3. Serve it over HTTPS only**, because the key travels in a header. Managed platforms handle
this for you. On a VPS, put Caddy or similar in front, and set `FORWARDED_ALLOW_IPS` and
`WISHSIM_ALLOWED_HOSTS`.

The browser asks for the key once and remembers it. Scripts send `Authorization: Bearer <key>`
or `X-API-Key: <key>`. Without `WISHSIM_API_KEYS` the app is open, which is meant for local use.

<details>
<summary>Environment variables</summary>

| Variable | Default | |
|---|---|---|
| `WISHSIM_API_KEYS` | none | `name:sha256,...`; unset means open dev mode |
| `WISHSIM_ENV` | none (`production` in Docker) | `production` requires keys and sends HSTS |
| `WISHSIM_ALLOWED_HOSTS` | any | comma-separated host names |
| `WISHSIM_RATE_PER_MIN` | 30 | simulations per minute per key |
| `WISHSIM_MAX_CONCURRENT` | 2 | simulations at once; extra requests get a 503 |
| `WISHSIM_MAX_WORK` | 250000000 | simulated pulls per request before trials are lowered |
| `WISHSIM_CACHE_DIR` | `cache/` | on-disk result cache |
| `WISHSIM_CACHE_MAX_FILES` | 5000 | oldest results are dropped past this |
| `FORWARDED_ALLOW_IPS` | 127.0.0.1 | reverse proxy address, for real client IPs |

</details>

Security details are in [SECURITY.md](SECURITY.md).

## License

MIT, see [LICENSE](LICENSE).

A fan-made tool, not affiliated with HoYoverse. Rates are community-measured estimates.
