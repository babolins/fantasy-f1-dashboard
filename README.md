# Fantasy F1 Dashboard

A personal decision-support dashboard for the [Official Formula 1 Fantasy game](https://fantasy.formula1.com). Built with a FastAPI backend serving a React frontend as static assets, deployed as a single Docker container.

---

## Strategy Overview

The core strategy is to maximise team value by cycling budget assets (Tier B, ≤$18.5M) through price appreciation cycles, then reinvesting the surplus into premium assets (Tier A, >$18.5M). Because Tier B assets gain and lose value at twice the rate of Tier A assets, holding the right budget picks at the right time is the primary lever for growing the cost cap.

This means:
- **Premium slots** (Tier A): fill with consistently high-scoring drivers and hold.
- **Budget slots** (Tier B): actively managed — buy assets trending toward Good/Great performance ratings, sell before they regress to Poor/Terrible.
- **Key risk**: a Tier B asset dropping one full performance band costs $0.2M; dropping two costs $0.6M. Avoiding these drops is more valuable than chasing marginal scoring upside.

The dashboard surfaces the analytics needed to act on this strategy each week, including recent performance data from FastF1 to help identify drivers and constructors with strong recent form.

---

## Scoring Rules (2026)

> Source: [Official F1 Fantasy Game Rules](https://fantasy.formula1.com/en/game-rules)

### Qualifying — Drivers

| Position | Points |
|---|---|
| P1 (Pole) | +10 |
| P2 | +9 |
| P3 | +8 |
| P4 | +7 |
| P5 | +6 |
| P6 | +5 |
| P7 | +4 |
| P8 | +3 |
| P9 | +2 |
| P10 | +1 |
| P11–P20 | 0 |
| NC / DSQ / No time set | −5 |

### Qualifying — Constructors

Combined driver qualifying points, plus:

| Outcome | Points |
|---|---|
| Neither driver reaches Q2 | −1 |
| One driver reaches Q2 | +1 |
| Both drivers reach Q2 | +3 |
| One driver reaches Q3 | +5 |
| Both drivers reach Q3 | +10 |
| Disqualified driver | −5 per driver |

### Sprint — Drivers

| Category | Points |
|---|---|
| P1 | +8 |
| P2 | +7 |
| P3 | +6 |
| P4 | +5 |
| P5 | +4 |
| P6 | +3 |
| P7 | +2 |
| P8 | +1 |
| P9–P20 | 0 |
| DNF / DSQ / NC | −10 |
| Positions gained | +1 per position |
| Positions lost | −1 per position (max −10) |
| Overtakes made | +1 per overtake |
| Fastest Lap | +5 |

### Sprint — Constructors

Combined driver sprint points. DSQ: −10 per driver.

### Race — Drivers

| Position | Points |
|---|---|
| P1 | +25 |
| P2 | +18 |
| P3 | +15 |
| P4 | +12 |
| P5 | +10 |
| P6 | +8 |
| P7 | +6 |
| P8 | +4 |
| P9 | +2 |
| P10 | +1 |
| P11–P20 | 0 |
| DNF / DSQ / NC | −20 |
| Positions gained | +1 per position |
| Positions lost | −1 per position |
| Overtakes made | +1 per overtake |
| Fastest Lap | +10 |
| Driver of the Day | +10 (driver only) |

### Race — Constructors

Combined driver race points (excluding DOTD), plus pitstop bonuses:

| Pitstop time | Points |
|---|---|
| > 3.0s | 0 |
| 2.50 – 2.99s | +2 |
| 2.20 – 2.49s | +5 |
| 2.00 – 2.19s | +10 |
| < 2.0s | +20 |
| Fastest pitstop of race | +5 |
| New world record (< 1.8s) | +15 |
| Disqualified driver | −20 per driver |

Pitstop bonuses apply per stop. The world record bonus is awarded in addition to the sub-2.0s bonus.

### Team Management

| Action | Points |
|---|---|
| Extra transfer (beyond free allowance) | −10 per transfer |

---

## Price Change Mechanics

> Source: [F1 Fantasy Cost Caps Explained (FanAmp, 2026)](https://www.fanamp.com/articles/f1-fantasy-cost-caps-explained)

### Pricing Tiers

All assets fall into one of two tiers based on their current price:

| Tier | Price threshold | Price deltas |
|---|---|---|
| **Tier A** | > $18.5M | −$0.3M / −$0.1M / +$0.1M / +$0.3M |
| **Tier B** | ≤ $18.5M | −$0.6M / −$0.2M / +$0.2M / +$0.6M |

The tier is determined by the asset's price **entering** the weekend. Tier B assets move at twice the magnitude of Tier A, making them both the primary opportunity and the primary risk for budget management.

### Performance Rating

At the end of each race weekend, each asset receives a **performance rating** — Terrible, Poor, Good, or Great — which maps directly to their price delta for that round.

The rating is determined by the asset's **3-race rolling average PPM** (Points Per Million). To handle the start of the season, the game pads missing prior races with PPM = 0:

| Round | Prior padding | Effective avg formula |
|---|---|---|
| Race 1 | 2 × PPM = 0 | `PPM_r1 / 3` |
| Race 2 | 1 × PPM = 0 | `(0 + PPM_r1 + PPM_r2) / 3` |
| Race 3+ | None | `(PPM_{r-2} + PPM_{r-1} + PPM_r) / 3` |

The thresholds applied to the rolling average are:

| Round | Terrible | Poor | Good | Great |
|---|---|---|---|---|
| Race 1 | avg < 0.6 | 0.6 – 0.9 | 0.9 – 1.2 | ≥ 1.2 |
| Race 2 | avg < 0.4 | 0.4 – 0.6 | 0.6 – 0.8 | ≥ 0.8 |
| Race 3+ | avg < 0.2 | 0.2 – 0.3 | 0.3 – 0.4 | ≥ 0.4 |

> **Note:** The thresholds scale exactly 3× / 2× / 1× the base values (0.2 / 0.3 / 0.4). This means the effective per-race PPM requirement to hit a given rating is **constant throughout the season** — the scaling simply compensates for the zero-padded entries diluting the early averages.

### Price Change Matrix

| Rating | Tier A delta | Tier B delta |
|---|---|---|
| Terrible | −$0.3M | −$0.6M |
| Poor | −$0.1M | −$0.2M |
| Good | +$0.1M | +$0.2M |
| Great | +$0.3M | +$0.6M |

---

## Analytics Framework

### 1. Points Per Million (PPM)

PPM measures the fantasy scoring efficiency of an asset relative to its cost. It is the foundational metric for all price change calculations.

```
PPM_r = fantasy_points_r / price_million_r
```

Where `price_million_r` is the asset's price entering round `r`.

### 2. 3-Race Rolling Average PPM

```
avg_PPM_r = (PPM_{r-2} + PPM_{r-1} + PPM_r) / 3
```

For rounds 1 and 2, missing prior entries are substituted with `PPM = 0` (the game's zero-padding rule). This means:

- After Race 1: `avg_PPM = PPM_r1 / 3`
- After Race 2: `avg_PPM = (PPM_r1 + PPM_r2) / 3`
- After Race 3+: standard 3-race average

### 3. Performance Rating Lookup

Given `avg_PPM` and `round_number`, the performance rating is:

```python
def get_rating(avg_ppm: float, round_number: int) -> str:
    if round_number == 1:
        thresholds = (0.6, 0.9, 1.2)
    elif round_number == 2:
        thresholds = (0.4, 0.6, 0.8)
    else:
        thresholds = (0.2, 0.3, 0.4)

    terrible, poor, good = thresholds
    if avg_ppm < terrible:
        return "Terrible"
    elif avg_ppm < poor:
        return "Poor"
    elif avg_ppm < good:
        return "Good"
    else:
        return "Great"
```

### 4. Predicted Price Change

```
predicted_delta = PRICE_CHANGE_TABLE[tier][rating]
```

Where `tier` is `"A"` if `current_price > 18.5` else `"B"`, and `rating` is one of Terrible / Poor / Good / Great.

### 5. FastF1 Supplementary Statistics

In addition to fantasy scoring data, the dashboard integrates real race data from FastF1 to provide recent performance context:

**Drivers:**
- **Last 3 Finishes**: Recent race/sprint results (most recent first). Shows "—" for rounds where the driver didn't participate.
- **Last 3 Quali**: Recent qualifying positions. Shows "—" for rounds where the driver missed qualifying.
- **Incidents**: Season DNF/DNS/DSQ counts.

**Constructors:**
- **Pit Stop Delta**: Average pit stop transit time relative to field average (negative = faster, positive = slower).
- **Q2+ / Q3**: Total Q2+ appearances (both drivers) and Q3 appearances.
- **Incidents**: Season DNF/DNS/DSQ counts across both drivers.

All FastF1 columns are sortable, with appropriate sort directions (ascending for performance metrics, descending for incidents).

### 6. Points Target for the Next Race

This is the most actionable pre-race metric. Because the rolling average weighs the last three races equally, **two-thirds of the next price change is already determined** by the previous two results. Only one-third — the upcoming race — remains open.

Given:
- `p1` = PPM two races ago (or 0 if within first two rounds)
- `p2` = PPM last race (or 0 if round 1)
- `price` = asset price entering the next race
- `T` = the avg PPM threshold for a given rating boundary

The minimum fantasy points needed to reach threshold `T` next race:

```
avg_PPM ≥ T
(p1 + p2 + ppm_next) / 3 ≥ T
ppm_next ≥ 3T − p1 − p2
points_next / price ≥ 3T − p1 − p2
points_next ≥ price × (3T − p1 − p2)
```

**Target formula:**

```
target_pts(T) = price × max(0, 3T − p1 − p2)
```

Applied to each of the three rating boundaries (Poor/Good/Great threshold), this produces three targets per asset per round:

| Target label | Threshold `T` | Meaning |
|---|---|---|
| Hold floor | 0.2 (race 3+) | Points to avoid Terrible rating (avoid max price drop) |
| Gain floor | 0.3 (race 3+) | Points to achieve Good rating (secure price increase) |
| Max gain floor | 0.4 (race 3+) | Points to achieve Great rating (secure max price increase) |

If `3T − p1 − p2 ≤ 0`, the target is already locked in regardless of the upcoming result (clamp to 0).

### 6. Value-at-Risk and Hold/Sell Signals

| Signal | Condition | Meaning |
|---|---|---|
| **Hold** | Tier B, rating = Good or Great | Asset is appreciating; hold to accumulate value |
| **Sell Warning** | Tier B, rating = Poor or Terrible | Price drop incoming; sell before it compounds |
| **Watch** | Tier B, rating = Good but trailing PPM trend declining | At risk of slipping to Poor next round |
| **Neutral** | Tier A asset | Premium asset; price movement is low-magnitude and not the primary lever |

The **trailing PPM trend** is the direction of change across the last 3 individual PPM values (not the rolling average). A declining trend on a currently Good-rated asset is an early warning signal even before the rating itself degrades.

---

## Data Sources

| Source | Data | Update cadence |
|---|---|---|
| User-uploaded `values.csv` | Asset prices per round | After each race weekend |
| User-uploaded `points.csv` | Fantasy points per round | After each race weekend |
| FastF1 (ingestion script) | Session results, overtakes, pitstop times, qualifying positions | Run via cron after each race weekend |

### CSV Formats

**`values.csv`**
```
season,round_number,event_name,entity_type,entity_key,entity_name,price_million
```

**`points.csv`**
```
season,round_number,event_name,entity_type,entity_key,entity_name,fantasy_points
```

`entity_type` is either `driver` or `constructor`. `entity_key` is a stable identifier (e.g. driver code or constructor slug) used to join across tables and seasons.

---

## Development Setup

**Prerequisites:** Python 3.12+, Node.js 24+, [uv](https://docs.astral.sh/uv/)

```bash
git clone <repo>
cd fantasy-f1-dashboard
```

**Backend**

```bash
cd backend
uv sync          # installs deps + creates .venv
uv run uvicorn app.main:app --reload
# API running at http://localhost:8000
```

**Frontend** (separate terminal)

```bash
cd frontend
npm install
npm run dev
# Dev server at http://localhost:5173
# /api requests are proxied to http://localhost:8000
```

**Tests**

```bash
cd backend
uv run pytest
```

---

## Docker Deployment

```bash
docker compose up --build
# Dashboard at http://localhost:8000
```

The SQLite database and FastF1 cache are stored in an external named Docker volume (mounted at `/data`), so data persists across container restarts and rebuilds. The volume name can be configured via the `F1_DATA_VOLUME_NAME` environment variable (defaults to `f1_data`). The network name can be configured via `COMPOSE_NETWORK` (defaults to `f1_dashboard_network`).

To rebuild the image after a code change:

```bash
docker compose up --build --force-recreate
```

---

## Weekly Workflow

Run this after each race weekend:

### 1 — Upload prices

Export `values.csv` from the game and upload:

```bash
curl -X POST http://localhost:8000/api/upload/values \
  -F "file=@values.csv"
# {"upserted": N}
```

### 2 — Upload fantasy points

Export `points.csv` from the game and upload:

```bash
curl -X POST http://localhost:8000/api/upload/points \
  -F "file=@points.csv"
```

### 3 — Ingest FastF1 session data

**Development:**

```bash
cd backend
uv run python -m ingestion.fastf1_ingest --season 2026
```

**Docker (run inside the container):**

```bash
docker compose exec dashboard \
  uv run python -m ingestion.fastf1_ingest --season 2026
```

The script loads Qualifying, Race, and Sprint (when present) from the FastF1 API, caches the results under `data/fastf1_cache/`, and writes session results, pitstop data, and qualifying positions to the database.

### 4 — Refresh the dashboard

Reload `http://localhost:8000` (or `:5173` in dev mode). The Drivers and Constructors tabs will reflect the new ratings, predicted price deltas, and recent FastF1 performance data. The Next Round tab will populate once next round's prices are uploaded and shows separate Drivers and Constructors sub-tables.

---

## API Reference

All endpoints are prefixed `/api`. The full OpenAPI schema is available at `/docs`.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/assets` | All asset analytics. Optional `?entity_type=driver\|constructor` and `?season=` filters. |
| `GET` | `/api/assets/{entity_key}/analytics` | Full analytics for one asset. |
| `GET` | `/api/analytics/targets` | Assets with next-round points targets for a given `?round=` and `?season=`. |
| `GET` | `/api/events` | Distinct rounds in the pricing calendar for a `?season=`. |
| `POST` | `/api/upload/values` | Upload `values.csv` (multipart). Returns `{"upserted": N}`. |
| `POST` | `/api/upload/points` | Upload `points.csv` (multipart). Returns `{"upserted": N}`. |
| `GET` | `/api/health` | Health check. Returns `{"status": "ok"}`. |

---

## Project Structure

```
fantasy-f1-dashboard/
├── backend/
│   ├── app/
│   │   ├── analytics/
│   │   │   └── ppm.py          # Pure PPM / rating / target functions
│   │   ├── routers/
│   │   │   ├── assets.py       # GET /assets, GET /assets/{key}/analytics
│   │   │   ├── analytics.py    # GET /analytics/targets
│   │   │   ├── events.py       # GET /events
│   │   │   └── upload.py       # POST /upload/values, POST /upload/points
│   │   ├── services/
│   │   │   ├── analytics.py    # DB → analytics dataclass bridge
│   │   │   └── upload.py       # CSV upsert service
│   │   ├── database.py         # Engine, session factory, init_db
│   │   ├── main.py             # FastAPI app + static file mount
│   │   ├── models.py           # SQLAlchemy ORM models
│   │   └── schemas.py          # Pydantic request/response schemas
│   ├── ingestion/
│   │   ├── fastf1_ingest.py    # CLI ingestion script
│   │   └── writer.py           # DB-write functions (no FastF1 imports)
│   └── tests/
│       ├── conftest.py
│       ├── test_analytics_ppm.py
│       ├── test_analytics_service.py
│       ├── test_api_routes.py
│       ├── test_health.py
│       ├── test_ingestion_writer.py
│       └── test_upload.py
├── frontend/
│   ├── public/
│   │   ├── favicon.svg
│   │   └── icons.svg           # Social media icons (unused)
│   └── src/
│       ├── api/client.ts       # fetchAssets()
│       ├── components/
│       │   ├── AssetLegend.tsx
│       │   ├── AssetTable.tsx  # Sortable table with FastF1 stats
│       │   ├── DataTab.tsx
│       │   ├── PpmSparkline.tsx
│       │   ├── RatingBadge.tsx
│       │   ├── SignalBadge.tsx
│       │   ├── TargetsLegend.tsx
│       │   └── TargetsView.tsx # Split Drivers/Constructors tables
│       ├── types/api.ts        # TS interfaces mirroring backend schemas
│       ├── App.css
│       ├── App.tsx
│       ├── index.css
│       └── main.tsx
├── data/                       # Gitignored; mirrors /data Docker volume
│   ├── f1fantasy.db            # SQLite database
│   └── fastf1_cache/           # FastF1 API cache
├── .dockerignore               # Docker build exclusions
├── .gitignore                  # Git exclusions
├── docker-compose.yml          # Docker deployment
├── Dockerfile                  # Multi-stage build
├── LICENSE
├── pyrightconfig.json
├── README.md
└── tsconfig.json
```
