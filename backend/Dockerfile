FROM ghcr.io/astral-sh/uv:0.11 AS uv
FROM python:3.14-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev
COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic
CMD [".venv/bin/uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0"]
