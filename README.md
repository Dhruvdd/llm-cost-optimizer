# 💸 LLM Cost Optimizer

**Track, analyze, and optimize your LLM API spend across providers.**

![Python](https://img.shields.io/badge/python-3.9+-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Tests](https://img.shields.io/badge/tests-passing-brightgreen)
![Status](https://img.shields.io/badge/status-beta-orange)

A drop-in Python SDK that wraps your OpenAI / Anthropic clients and logs every
call — tokens, cost, latency, errors — to a self-hosted FastAPI backend with a
built-in analytics **dashboard** and **cost-optimization suggestions**.

> **Why?** LLM bills are opaque. You rarely know which projects, models, or
> prompts are burning money — or that a call could run on a model 95% cheaper.
> This gives you that visibility in a few lines of code.

---

## ✨ Features

- **Drop-in SDK** — wrap your existing client; tracking is automatic and
  fire-and-forget (a logging failure never breaks your real call).
- **Multi-provider** — OpenAI and Anthropic, with accurate per-model pricing
  (longest-prefix matching so dated model variants resolve correctly).
- **Analytics dashboard** — spend over time, by provider, by model, success
  rate, and top expensive calls. Served straight from the backend, no build step.
- **Optimization engine** — suggests cheaper model alternatives, projects future
  cost, and flags inefficient calls.
- **Self-hosted** — SQLite out of the box, PostgreSQL for production. Dockerized.

## 📸 Dashboard

The dashboard is served at `/` and reads from the analytics API:

```
 Total Spend (30d)   API Calls    Avg Latency    Success Rate
   $21.36              800           858 ms          97.5%
 ┌──────────────────────────────┐  ┌─────────────────────────┐
 │  cost over time (line)        │  │  spend by provider      │
 └──────────────────────────────┘  └─────────────────────────┘
 ┌──────────────────────────────┐  ┌─────────────────────────┐
 │  cost by model (bar)          │  │  💡 suggestions         │
 └──────────────────────────────┘  └─────────────────────────┘
```

---

## 🚀 Quick start

### 1. Install the SDK

```bash
pip install llm-cost-optimizer
```

### 2. Wrap your client

```python
from openai import OpenAI
from llm_cost_optimizer import LLMTracker

tracker = LLMTracker(project_name="support-agent", environment="production")
client = tracker.wrap(OpenAI())

# Use the client exactly as normal — every call is tracked automatically.
response = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Hello!"}],
)
```

That's it. Calls are logged to the backend at `http://localhost:8000` by default
(configurable via `api_url`).

### 3. Run the dashboard + API

The backend lives in this repo. Clone it and start the server:

```bash
git clone https://github.com/Dhruvdd/llm-cost-optimizer
cd llm-cost-optimizer
pip install -e ".[server]"

llm-optimizer seed       # optional: load demo data to explore the dashboard
llm-optimizer serve      # http://localhost:8000  (dashboard at /, docs at /docs)
```

Or with Docker (Postgres + API):

```bash
docker compose up
```

---

## 🧩 How it works

```
┌──────────────┐   wrap()    ┌──────────────┐   POST /logs   ┌──────────────┐
│   Your app   │ ──────────► │     SDK      │ ─────────────► │  FastAPI API │
│  LLM calls   │             │ (intercept,  │   (async,      │  + Dashboard │
└──────────────┘             │  price, log) │  background)   └──────┬───────┘
                             └──────────────┘                       │
                                                              ┌──────▼───────┐
                                                              │  SQLite /    │
                                                              │  PostgreSQL  │
                                                              └──────────────┘
```

## 📡 API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/` | Analytics dashboard |
| `GET`  | `/health` | Health check |
| `POST` | `/api/v1/logs` | Ingest a tracked call (used by the SDK) |
| `GET`  | `/api/v1/logs` | Query logs (filterable, paginated) |
| `GET`  | `/api/v1/stats` | Aggregated totals + by-provider/model |
| `GET`  | `/api/v1/stats/timeline` | Time-series (hour/day/week/month) |
| `GET`  | `/api/v1/stats/top-expensive` | Most expensive calls |
| `GET`  | `/api/v1/analytics/optimization-suggestions` | Cheaper-model suggestions |
| `GET`  | `/api/v1/analytics/cost-projection` | Projected future spend |
| `GET`  | `/api/v1/analytics/inefficient-calls` | Flagged inefficient calls |

Interactive docs at `/docs`.

## 📦 Install options

```bash
pip install llm-cost-optimizer              # SDK only (lean)
pip install 'llm-cost-optimizer[server]'    # + FastAPI backend & dashboard
pip install 'llm-cost-optimizer[openai]'    # + OpenAI SDK
pip install 'llm-cost-optimizer[anthropic]' # + Anthropic SDK
pip install 'llm-cost-optimizer[all]'       # everything
```

## 🛠️ Tech stack

- **SDK:** Python, `httpx`, `tiktoken`
- **Backend:** FastAPI, SQLAlchemy, Pydantic v2
- **Dashboard:** vanilla JS + Chart.js (no build step)
- **DB:** SQLite (dev) / PostgreSQL (prod)
- **Tooling:** Poetry, pytest, Docker

## 🧪 Tests

```bash
pip install -e ".[server]" pytest
pytest
```

## 🗺️ Roadmap

- [x] SDK core (tracker, OpenAI + Anthropic providers)
- [x] Token counting & accurate pricing
- [x] FastAPI backend (logs, stats, analytics)
- [x] Analytics dashboard
- [x] Optimization suggestions & cost projection
- [x] Demo seed data + CLI
- [x] Unit & API tests
- [ ] API authentication (JWT) & rate limiting
- [ ] SQL-side aggregation for scale
- [ ] Streaming-response tracking
- [ ] More providers (Vertex AI, Bedrock, Together)
- [ ] Alerts (Slack / email) & budgets

## 🤝 Contributing

Contributions welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License

MIT — see [LICENSE](LICENSE).

---

Built by [Dhruv Dasadia](https://github.com/Dhruvdd). Star ⭐ if it's useful!
