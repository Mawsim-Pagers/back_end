# Optional: host the API on any small VM / container service.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
# Default only: on Render, HF_DB_URL is set to the Postgres connection string (see render.yaml).
ENV HF_DB_URL=sqlite:////app/harvestflow.db
EXPOSE 8000
# Render injects $PORT; fall back to 8000 locally.
CMD ["sh", "-c", "uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
