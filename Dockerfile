# ── Stage 1: build the React frontend ────────────────────────────────────────
FROM node:24-slim AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
# Vite outputs directly into ../backend/app/static per vite.config.ts
RUN npm run build

# ── Stage 2: backend runtime ──────────────────────────────────────────────────
FROM python:3.12-slim AS backend

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app/backend

# Install Python dependencies via uv (no venv inside container — use system)
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-editable

# Copy application source
COPY backend/ ./

# Copy the built frontend assets from stage 1
COPY --from=frontend-builder /app/backend/app/static ./app/static

# Both the SQLite DB and the FastF1 cache live on a named volume mounted at /data.
ENV DATABASE_URL=sqlite:////data/f1fantasy.db
ENV FASTF1_CACHE_PATH=/data/fastf1_cache

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
