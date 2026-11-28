# The hosted demo: one container, one origin. FastAPI serves the API under /api and the statically exported
# frontend for everything else. Built on Railway (`railway up`); not meant to be built on the owner's Mac.
# Secrets are never in the image: Railway passes them as environment variables at run time.

# --- 1. The frontend, exported as static files --------------------------------------------------------------
FROM node:22-slim AS web
WORKDIR /src
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml frontend/
RUN cd frontend && pnpm install --frozen-lockfile
COPY frontend/ frontend/
# sync-data (run before the build) copies the replays, eval results and synthetic CRM from backend/data.
COPY backend/data/ backend/data/
RUN cd frontend && STATIC_EXPORT=1 pnpm build

# --- 2. The backend, with the static site beside it ---------------------------------------------------------
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.7.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project && rm -rf /root/.cache
COPY backend/ ./
COPY --from=web /src/frontend/out /app/frontend/out
COPY deploy/entrypoint.sh /usr/local/bin/entrypoint.sh

# A non-root user runs the app and the Claude Code CLI the Agent SDK starts. It owns the data folder (System One
# writes its cache there on a cache miss) and needs a writable HOME for the CLI's own files.
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data \
    && chown -R app:app /app/backend/data /data \
    && chmod 755 /usr/local/bin/entrypoint.sh

# MATCHER_HOSTED=1: the server refuses to start without DEMO_PASSCODE, so the public link is never ungated.
ENV PATH=/app/backend/.venv/bin:$PATH \
    MATCHER_HOSTED=1 \
    STATIC_DIR=/app/frontend/out \
    RUNTIME_DIR=/data \
    DISABLE_AUTOUPDATER=1 \
    PORT=8080

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health', timeout=4)"

# Starts as root only to hand a mounted volume to the app user, then drops to that user (deploy/entrypoint.sh).
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
