#!/usr/bin/env bash
# =============================================================================
# setup.sh — One-shot local development environment bootstrap
#
# Usage:
#   chmod +x scripts/setup.sh
#   ./scripts/setup.sh
#
# What it does:
#   1. Checks prerequisites (Docker, Python 3.12+, uv)
#   2. Creates .env from .env.example if missing
#   3. Starts Docker services (postgres, redis)
#   4. Installs Python dependencies
#   5. Runs Alembic migrations
#   6. Runs Phase 0 smoke tests
# =============================================================================
set -euo pipefail
RESET="\033[0m"; BOLD="\033[1m"; GREEN="\033[32m"; YELLOW="\033[33m"; RED="\033[31m"

log()    { echo -e "${BOLD}[setup]${RESET} $*"; }
ok()     { echo -e "${GREEN}[  OK  ]${RESET} $*"; }
warn()   { echo -e "${YELLOW}[ WARN ]${RESET} $*"; }
error()  { echo -e "${RED}[ERROR ]${RESET} $*"; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
BACKEND_DIR="$ROOT_DIR/backend"

log "AI Wealth Management Platform — Development Setup"
log "=================================================="

# ── 1. Check prerequisites ───────────────────────────────────────────────
log "Checking prerequisites..."

command -v docker  >/dev/null 2>&1 || error "Docker not found. Install Docker Desktop."
command -v python3 >/dev/null 2>&1 || error "Python 3 not found."

PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
REQUIRED_MINOR=12
PYTHON_MINOR=$(python3 -c "import sys; print(sys.version_info.minor)")
PYTHON_MAJOR=$(python3 -c "import sys; print(sys.version_info.major)")

if [[ "$PYTHON_MAJOR" -lt 3 ]] || [[ "$PYTHON_MAJOR" -eq 3 && "$PYTHON_MINOR" -lt "$REQUIRED_MINOR" ]]; then
    error "Python 3.12+ required, found Python $PYTHON_VERSION"
fi
ok "Python $PYTHON_VERSION"

if ! command -v uv >/dev/null 2>&1; then
    warn "uv not found — installing..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
fi
ok "uv $(uv --version)"

# ── 2. Create .env if missing ────────────────────────────────────────────
log "Checking environment configuration..."
if [[ ! -f "$ROOT_DIR/.env" ]]; then
    cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
    warn ".env created from .env.example"
    warn "→ Edit $ROOT_DIR/.env and set JWT_SECRET_KEY before production use."
else
    ok ".env already exists"
fi

# ── 3. Start Docker services ─────────────────────────────────────────────
log "Starting Docker services (postgres + redis)..."
cd "$ROOT_DIR"
docker compose up -d postgres redis

log "Waiting for PostgreSQL to be healthy..."
for i in $(seq 1 30); do
    if docker compose exec postgres pg_isready -U wealth -d wealthdb >/dev/null 2>&1; then
        ok "PostgreSQL ready"
        break
    fi
    if [[ $i -eq 30 ]]; then
        error "PostgreSQL did not become healthy after 30 seconds"
    fi
    sleep 1
done

log "Waiting for Redis to be healthy..."
for i in $(seq 1 15); do
    if docker compose exec redis redis-cli ping >/dev/null 2>&1; then
        ok "Redis ready"
        break
    fi
    if [[ $i -eq 15 ]]; then
        error "Redis did not become healthy after 15 seconds"
    fi
    sleep 1
done

# ── 4. Install Python dependencies ───────────────────────────────────────
log "Installing Python dependencies..."
cd "$BACKEND_DIR"
uv pip install --system -e ".[dev]"
ok "Dependencies installed"

# ── 5. Run Alembic migrations ────────────────────────────────────────────
log "Running database migrations..."
cd "$BACKEND_DIR"
uv run alembic upgrade head
ok "Migrations applied"

# ── 6. Run smoke tests ───────────────────────────────────────────────────
log "Running Phase 0 smoke tests..."
cd "$BACKEND_DIR"
uv run pytest tests/unit/test_phase0_smoke.py -v --no-cov
ok "All smoke tests passed"

echo ""
echo -e "${GREEN}${BOLD}============================================${RESET}"
echo -e "${GREEN}${BOLD}  Setup complete! Start the API with:      ${RESET}"
echo -e "${GREEN}${BOLD}                                            ${RESET}"
echo -e "${GREEN}${BOLD}  cd backend                                ${RESET}"
echo -e "${GREEN}${BOLD}  uvicorn app.main:app --reload             ${RESET}"
echo -e "${GREEN}${BOLD}                                            ${RESET}"
echo -e "${GREEN}${BOLD}  Or start everything with Docker:          ${RESET}"
echo -e "${GREEN}${BOLD}  docker compose up                         ${RESET}"
echo -e "${GREEN}${BOLD}============================================${RESET}"
