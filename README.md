# TrueSignal — Predictive Maintenance Intelligence

Maintenance teams lose hours every week chasing false alarms and reacting to unexpected failures. TrueSignal connects to your CMMS, analyzes work order history, and scores equipment failure risk and suggests preventive-maintenance schedules.

I designed the architecture and product and directed Claude Code to implement it.

**[→ Try the live demo](https://truesignalapp.com)** — opens directly in demo mode

> **Note:** This is a portfolio demo. There is no signup or login: every visitor gets the same read-only account with sample hospital maintenance data. The backend runs on Render's free tier, which sleeps after 15 minutes of inactivity, so the first visit can take up to a minute.

---

[![TrueSignal Overview — click to try the live demo](docs/screenshots/overview.png)](https://truesignalapp.com)

---

## The Problem

Most CMMS tools are good at recording what happened. None of them tell you what's about to happen. Maintenance managers run on gut feel and reactive schedules, missing early failure signals buried in thousands of work orders.

## What TrueSignal Does

- **Failure predictions:** rules-based risk scoring (time between failures, recent corrective work, PM gaps) with a risk level and a confidence score
- **CMMS adapters:** FaciliWorks (tested against a mock server built from its API docs) and MaintainX
- **PM optimization:** suggests longer or shorter preventive maintenance intervals per asset
- **KPIs:** shows raw values beside adjusted ones, so distortions are visible
- **Insights and alert rules:** plain-language patterns, and a preview of which alerts would fire

## See It Work

### 1. Run a demo sync

Press **Run demo sync**. The real adapter fetches assets and work orders over HTTP from a mock FaciliWorks server, maps them to TrueSignal's schema, scores each asset and reviews PM schedules. Each step is shown with its record count and timing. Nothing is saved, and because the mock data is generated fresh, the results differ from the dashboard's.

![Demo sync](docs/screenshots/sync.png)

### 2. Overview

Fleet health, key metrics, recent work and insights.

### 3. Asset Health

Every asset ranked by failure risk, with the urgent ones listed first.

![Asset health](docs/screenshots/asset-health.png)

### 4. PM Planner

Schedule suggestions with their reasons. In the demo, accepting one lasts for your visit only. The adapter can also create FaciliWorks work orders from suggestions, which the read-only demo does not do.

![PM Planner](docs/screenshots/pm-planner.png)

---

## Stack

| Layer | Tech | Why |
|---|---|---|
| Frontend | React, Vite, Tailwind, Recharts (newer components in TypeScript) | Fast iteration |
| Backend | FastAPI (Python) | Good fit for data-heavy endpoints |
| Database | Neon PostgreSQL | Serverless Postgres |
| Auth | Short-lived JWT for the demo | Every data route still checks who may see what |
| Hosting | Vercel (frontend), Render (backend) | Free tiers |

## Architecture

```
Browser (Vercel)
    |  HTTPS
FastAPI (Render)
    |-- /auth/demo     token for the read-only demo
    |-- /predictions   risk scores, PM suggestions, insights
    |-- /kpis          daily, weekly and monthly metrics
    |-- /settings      CMMS connection, sync, demo sync
    |-- /alerts        rules and preview
    |-- /mock-fw       mock FaciliWorks API
    |
Neon PostgreSQL        data scoped by location_id

GitHub Actions         weekly: moves demo dates forward in one transaction
```

## Key Technical Decisions

**The server decides access.** Routes read the user from the token and check the requested location. A location ID in the URL is only a request.

**Precompute, then read.** Scoring runs on sync and pages read stored results.

**A mock CMMS instead of fixtures.** It exercises the whole chain, from HTTP adapter to dashboard, without a FaciliWorks license.

**Refresh by shifting dates.** Moving all demo dates by the same amount keeps the gaps between events, so nothing has to be recalculated. It runs directly against the database, not through the web server.

**Guard outbound requests.** CMMS addresses must be public HTTPS servers, redirects are refused, and stored API keys are encrypted.

## Local Setup

```bash
# .env needs DATABASE_URL (Postgres) and SECRET_KEY (any long random string)
pip install -r requirements.txt
python -m backend.create_schema_neon   # new database only
uvicorn backend.api:app --reload       # http://localhost:8000

cd frontend && npm install && npm run dev   # http://localhost:5173
```

A new database also needs the demo account and its data, which this repo does not seed.

Tests (they need `DATABASE_URL`, and roll back any changes):

```bash
python -m backend.tests.test_access
python -m backend.tests.test_fixes
python -m backend.tests.test_refresh_demo_dates
python -m backend.tests.test_kpi_isolation
python -m pytest backend/tests/test_adapter_faciliworks.py
```

---

## What I'd Do Next

- **Webhook sync** — add FaciliWorks webhooks so predictions update as work happens; the sync pipeline is already idempotent so it could safely run on every incoming event
- **More CMMS adapters** — MaintainX and Limble share similar schemas; the HTTP adapter pattern is already in place so adding a new source is mostly a field-mapping exercise
- **Anomaly detection** — replace the heuristic failure scoring (frequency + MTBF thresholds) with a lightweight model trained on historical breakdown patterns; the labeled work order history is already in the DB
- **Tenant-level dashboards** — the multi-tenant schema supports multiple locations per org, but the UI only shows one at a time; adding a fleet-wide rollup view would serve enterprise buyers without schema changes
