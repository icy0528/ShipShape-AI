# ShipShape AI backend image.
# Runs as a non-root user; migrations are applied by the entrypoint before the
# API process starts.
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN addgroup --system app && adduser --system --ingroup app --home /app app \
    && mkdir -p /data/projects /data/workspaces \
    && chown -R app:app /data/projects /data/workspaces

COPY pyproject.toml ./
COPY app ./app
COPY evals ./evals
COPY migrations ./migrations
COPY alembic.ini entrypoint.sh ./

RUN pip install --no-cache-dir . \
    && chmod +x entrypoint.sh \
    && chown -R app:app /app

USER app
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=25s --retries=5 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3).status == 200 else 1)"

ENTRYPOINT ["./entrypoint.sh"]
