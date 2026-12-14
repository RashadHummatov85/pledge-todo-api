# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src \
    PLEDGE_PORT=8000 \
    PLEDGE_DB_PATH=/data/pledge.db

WORKDIR /app

# Dependencies first, so code changes do not reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY src ./src

# Run as an unprivileged user; the database lives on a volume it owns.
RUN useradd --system --uid 10001 --no-create-home pledge \
    && mkdir -p /data && chown pledge /data
USER pledge
VOLUME ["/data"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PLEDGE_PORT\"]}/v1/health', timeout=2)"

# PLEDGE_KEY_PEPPER has no default on purpose: pass it at run time.
CMD ["sh", "-c", "exec uvicorn --factory pledge.main:create_app_from_env --host 0.0.0.0 --port ${PLEDGE_PORT} --no-access-log --timeout-graceful-shutdown 10"]
