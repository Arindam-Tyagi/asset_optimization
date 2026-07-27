# AI-Powered Wealth Management Platform

> **Educational / Demonstration Project** — Not financial advice.

A full-stack AI portfolio optimization system featuring Black-Litterman optimization, Monte Carlo simulation, ARIMA forecasting, VADER sentiment analysis, portfolio health scoring, and a multi-provider AI advisor.

---

## Architecture

```
asset_optimization/
├── backend/            # FastAPI + SQLAlchemy + ARQ
│   ├── app/
│   │   ├── api/        # Routes, middleware, error handlers
│   │   ├── core/       # Config, security, exceptions, logging
│   │   ├── domain/     # Business entities (Phase 1+)
│   │   ├── services/   # Application services (Phase 1+)
│   │   ├── infrastructure/  # DB engine, session, ORM models, Redis
│   │   ├── schemas/    # Pydantic request/response schemas
│   │   └── tasks/      # ARQ background worker
│   ├── alembic/        # Database migrations
│   └── tests/          # pytest unit + integration tests
├── frontend/           # React + TypeScript (Phase 3)
├── scripts/            # setup.sh, partition management
└── docker-compose.yml  # Local development stack
```

## Quick Start

```bash
# 1. Clone and enter directory
git clone <repo-url> asset_optimization
cd asset_optimization

# 2. Run the one-shot setup script
chmod +x scripts/setup.sh
./scripts/setup.sh

# 3. Start the API (live-reload)
cd backend
uvicorn app.main:app --reload
```

**Or with Docker (full stack):**
```bash
docker compose up
```

## Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI 0.115, Pydantic v2 |
| Database | PostgreSQL 15 + pgvector |
| ORM / Migrations | SQLAlchemy 2.0 (async) + Alembic |
| Cache / Queue | Redis 7.2 + ARQ |
| Quantitative | NumPy, SciPy, pandas, scikit-learn, statsmodels |
| Market Data | yfinance (free tier), FRED API |
| Sentiment | VADER (vaderSentiment), Finnhub free API |
| AI Providers | Ollama (local), OpenAI, Anthropic, Gemini |
| Reports | WeasyPrint + Jinja2 |
| Dev Tools | uv, Ruff, mypy (strict), pytest-asyncio |

## Environment Variables

Copy `.env.example` → `.env` and fill in:

| Variable | Required | Description |
|---|---|---|
| `JWT_SECRET_KEY` | **Yes** | 32-byte hex secret — `openssl rand -hex 32` |
| `FRED_API_KEY` | No | Free at fred.stlouisfed.org |
| `FINNHUB_API_KEY` | No | Free tier at finnhub.io |
| `OLLAMA_BASE_URL` | No | Default `http://localhost:11434` |
| `OPENAI_API_KEY` | No | Optional LLM provider |
| `ANTHROPIC_API_KEY` | No | Optional LLM provider |
| `GEMINI_API_KEY` | No | Optional LLM provider |

## Development Commands

```bash
# Install deps
uv pip install -e ".[dev]"

# Run API (dev)
uvicorn app.main:app --reload

# Run worker
python -m arq app.tasks.worker.WorkerSettings

# Run migrations
alembic upgrade head

# Generate new migration
alembic revision --autogenerate -m "description"

# Run all tests
pytest

# Run only unit tests (no DB needed)
pytest tests/unit/ --no-cov

# Lint + format
ruff check . --fix
ruff format .

# Type check
mypy app/
```

## Development Phases

| Phase | Focus | Status |
|---|---|---|
| 0 | Foundation (Docker, DB, app skeleton) | ✅ Complete |
| 1 | Authentication | Complete |
| 1b | Portfolios + Market Data | Next |
| 2 | Optimization Engine + Decision Engine | 📋 Planned |
| 3 | Frontend (React) | 📋 Planned |
| 4 | AI Advisor + RAG | 📋 Planned |
| 5 | Reports + Notifications + Polish | 📋 Planned |

## Important Rules (from CODING_STANDARDS.md)

- **No `float` for financial arithmetic** — use `Decimal`; serialize as `str`
- **No `print()`** — use `get_logger(__name__)`
- **No `HTTPException` in services/domain** — raise domain exceptions
- **No `extra="allow"` on Pydantic models** — always `extra="forbid"`
- **All DB queries must filter by `user_id`** — no cross-tenant data access

---

*See `ADR.md`, `SAD.md`, `DDD.md` in the design artifacts for full architectural decisions.*
