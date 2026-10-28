# 9Gear Atelier API. Built from the repo root so the engine package can be included:
#   docker build -f apps/api/Dockerfile .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Engine first, so code changes in the API don't reinstall every dependency
COPY packages/engine /app/packages/engine
RUN pip install "/app/packages/engine[all]"

# API dependencies (the engine line and test tools are not needed in production)
COPY apps/api/requirements.txt /tmp/requirements.txt
RUN grep -v -e "packages/engine" -e "^pytest" /tmp/requirements.txt > /tmp/prod.txt \
    && pip install -r /tmp/prod.txt

COPY apps/api /app/apps/api
WORKDIR /app/apps/api

# Production defaults. Everything stored lives on the persistent volume mounted at /data.
ENV ATELIER_ENV=production \
    ATELIER_AUTH_MODE=supabase \
    ATELIER_STORAGE_DIR=/data/storage \
    ATELIER_DATA_DIR=/data/private

EXPOSE 8000
# One process: the database is SQLite and walkthrough jobs run in the background of this process.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
