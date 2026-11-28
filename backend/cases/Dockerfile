FROM ghcr.io/astral-sh/uv:0.13.9 AS uv
FROM python:3.12.14-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv/backend/cases
COPY contracts ../contracts
COPY cases/pyproject.toml cases/uv.lock cases/.python-version ./
RUN --mount=type=secret,id=build_ca if [ -f /run/secrets/build_ca ]; then export SSL_CERT_FILE=/run/secrets/build_ca; fi; uv sync --frozen --no-dev
COPY cases/app app
COPY cases/alembic.ini ./
COPY cases/migrations migrations
ENV PATH="/srv/backend/cases/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
CMD ["uvicorn", "app.main:app", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
