FROM ghcr.io/astral-sh/uv:0.13.9 AS uv
FROM python:3.12.14-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv/backend/encounters
COPY contracts ../contracts
COPY encounters/pyproject.toml encounters/uv.lock encounters/.python-version ./
RUN --mount=type=secret,id=build_ca if [ -f /run/secrets/build_ca ]; then export SSL_CERT_FILE=/run/secrets/build_ca; fi; uv sync --frozen --no-dev
COPY encounters/app app
COPY encounters/alembic.ini ./
COPY encounters/migrations migrations
ENV PATH="/srv/backend/encounters/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
CMD ["uvicorn", "app.main:app", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
