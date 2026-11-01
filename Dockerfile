# syntax=docker/dockerfile:1
# CityRisk in one container: the dashboard at / and the API at /api on one port (D-801).
#
#   docker compose up --build          -> http://localhost:8000  (works with no network)
#   docker build -t cityrisk . && docker run --rm -p 8000:8000 cityrisk
#
# deploy/hf-space/Dockerfile repeats these stages for the Hugging Face Space; keep them in step.

# ---- dashboard -----------------------------------------------------------------------------
FROM node:20-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npx tsc -b && npx vite build --mode deploy

# ---- API -----------------------------------------------------------------------------------
FROM python:3.11-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# Runtime dependencies only (no dev, no llm extra), from pyproject.toml.
COPY pyproject.toml ./
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']))" > /tmp/requirements.txt \
 && pip install -r /tmp/requirements.txt "setuptools>=77" wheel

COPY README.md LICENSE NOTICE ./
COPY cityrisk/ cityrisk/
COPY engine/ engine/
COPY api/ api/
COPY ml/ ml/
COPY llm/ llm/
COPY generator/ generator/
COPY feeds/ feeds/
COPY config/ config/
COPY schemas/ schemas/
COPY models/ models/
COPY data/feeds/ data/feeds/
COPY data/city/ data/city/
# Editable install: the package metadata (version in /api/health) with paths still under /app.
RUN pip install --no-deps --no-build-isolation -e . \
 && python -m engine.precompute

COPY --from=web /web/dist/ web/dist/
RUN useradd --create-home --uid 1000 cityrisk && chown -R cityrisk /app/data
USER cityrisk

ENV PORT=8000 \
    CITYRISK_WEB_DIR=/app/web/dist \
    CITYRISK_WARM_ALL=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ['PORT'], timeout=4)"
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port \"$PORT\" --proxy-headers --forwarded-allow-ips='*' --no-access-log --timeout-graceful-shutdown 3"]
