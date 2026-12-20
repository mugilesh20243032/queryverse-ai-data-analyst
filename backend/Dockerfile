# Build context: repository root (the dataset loader in datasets/ is copied in).
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LITELLM_LOCAL_MODEL_COST_MAP=True DATASETS_DIR=/datasets DATASET_CACHE=/cache

WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-install-project --group dev

COPY backend/ ./
COPY datasets/load_retail.py datasets/load_samples.py datasets/load_bird.py datasets/describe.py /datasets/
RUN useradd -m -u 10001 app && mkdir -p /cache && chown -R app /app /cache
USER app

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --start-period=30s --retries=6 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3).status == 200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
