# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir uv==0.11.33
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY packages/speech/pyproject.toml packages/speech/pyproject.toml
COPY services/transcription/pyproject.toml services/transcription/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --package meetmind-transcription --no-install-workspace
COPY packages/speech/src packages/speech/src
COPY services/transcription/src services/transcription/src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --package meetmind-transcription --no-editable
# CUDA=1 adds the NVIDIA libraries that CTranslate2 loads (infra/compose/worker-transcription.gpu.yaml).
ARG CUDA=0
RUN --mount=type=cache,target=/root/.cache/uv if [ "$CUDA" = 1 ]; then uv pip install "nvidia-cublas-cu12>=12,<13" "nvidia-cudnn-cu12>=9,<10"; fi

FROM python:3.12-slim-bookworm AS runtime
ARG APP_UID=1000
ARG APP_GID=1000
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/models \
    LD_LIBRARY_PATH=/app/.venv/lib/python3.12/site-packages/nvidia/cublas/lib:/app/.venv/lib/python3.12/site-packages/nvidia/cudnn/lib
RUN groupadd --gid ${APP_GID} app && useradd --uid ${APP_UID} --gid ${APP_GID} --create-home app \
 && mkdir -p /models && chown app:app /models
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
USER app
EXPOSE 8178
HEALTHCHECK --interval=15s --timeout=5s --start-period=600s --retries=3 \
 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8178/health', timeout=3)"
CMD ["python", "-m", "uvicorn", "meetmind_transcription.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8178", "--loop", "asyncio"]
