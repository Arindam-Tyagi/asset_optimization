# Multi-stage backend Dockerfile
# Stage 1: base — shared system dependencies
FROM python:3.12-slim AS base

# WeasyPrint system dependencies (Pango, Cairo, etc.)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libcairo2 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN curl -Ls https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.cargo/bin:$PATH"

WORKDIR /app

# ── Stage 2: development ─────────────────────────────────────────────────
FROM base AS development

# Install all dependencies (including dev extras)
COPY pyproject.toml ./
RUN uv pip install --system -e ".[dev]"

# Source is mounted as volume — no COPY needed for dev
EXPOSE 8000

# ── Stage 3: production ──────────────────────────────────────────────────
FROM base AS production

COPY pyproject.toml ./
RUN uv pip install --system --no-cache "."

COPY . .

# Non-root user for production
RUN addgroup --system app && adduser --system --group app
RUN chown -R app:app /app
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
