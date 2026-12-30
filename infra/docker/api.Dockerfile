# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir uv==0.11.33
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY packages/speech/pyproject.toml packages/speech/pyproject.toml
COPY services/transcription/pyproject.toml services/transcription/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --package meetmind-api --extra postgres --no-install-workspace
COPY apps/api/src apps/api/src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --package meetmind-api --extra postgres --no-editable

FROM python:3.12-slim-bookworm AS runtime
ARG APP_UID=1000
ARG APP_GID=1000
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    XDG_CACHE_HOME=/tmp/cache XDG_CONFIG_HOME=/tmp/config \
    API_HOST=0.0.0.0 API_PORT=8000
RUN apt-get update \
 && apt-get install -y --no-install-recommends libreoffice-writer libreoffice-impress ffmpeg fonts-dejavu fonts-noto-core \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --gid ${APP_GID} app && useradd --uid ${APP_UID} --gid ${APP_GID} --create-home app \
 && mkdir -p /data && chown app:app /data
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
 CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['API_PORT'] + '/api/health', timeout=3)"
CMD ["sh", "-c", "exec python -m uvicorn meetmind.app.main:create_app --factory --host \"$API_HOST\" --port \"$API_PORT\" --loop asyncio --timeout-graceful-shutdown 10"]
