# syntax=docker/dockerfile:1
# CityRisk on a Hugging Face Docker Space (D-801). The Space holds only this file and README.md;
# the source stays in the private GitHub repository and is cloned at build time.
#
# Space settings -> Variables and secrets:
#   secret   GITHUB_TOKEN  fine-grained token, this one repository, Contents: read-only
#   variable REF           branch or tag to build (optional, default main)
#
# The stages after `src` mirror the root Dockerfile; keep them in step.

# ---- source (the token never reaches a layer: secret mount, .git removed in the same step) ----
FROM alpine/git:v2.47.2 AS src
ARG REPO=github.com/D3C0Y-1-0/KernelSanders_D3C0Y_DhruvBhagchandani
ARG REF=main
RUN --mount=type=secret,id=GITHUB_TOKEN,mode=0444,required=true \
    git clone --depth 1 --branch "$REF" \
      "https://x-access-token:$(cat /run/secrets/GITHUB_TOKEN)@${REPO}.git" /src \
 && git -C /src log -1 --format='%h %cI' > /src/BUILD_COMMIT \
 && rm -rf /src/.git

# ---- dashboard ---------------------------------------------------------------------------------
FROM node:20-slim AS web
WORKDIR /web
COPY --from=src /src/web/package.json /src/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY --from=src /src/web/ ./
RUN npx tsc -b && npx vite build --mode deploy

# ---- API ---------------------------------------------------------------------------------------
FROM python:3.11-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY --from=src /src/pyproject.toml ./
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml', 'rb'))['project']['dependencies']))" > /tmp/requirements.txt \
 && pip install -r /tmp/requirements.txt "setuptools>=77" wheel

COPY --from=src /src/README.md /src/LICENSE /src/NOTICE /src/BUILD_COMMIT ./
COPY --from=src /src/cityrisk/ cityrisk/
COPY --from=src /src/engine/ engine/
COPY --from=src /src/api/ api/
COPY --from=src /src/ml/ ml/
COPY --from=src /src/llm/ llm/
COPY --from=src /src/generator/ generator/
COPY --from=src /src/feeds/ feeds/
COPY --from=src /src/config/ config/
COPY --from=src /src/schemas/ schemas/
COPY --from=src /src/models/ models/
COPY --from=src /src/data/feeds/ data/feeds/
COPY --from=src /src/data/city/ data/city/
# Editable install for the package metadata; precompute the bands; then keep bytecode only,
# because images of public Spaces can be pulled from registry.hf.space.
RUN rm -rf ml/notebooks \
 && pip install --no-deps --no-build-isolation -e . \
 && python -m engine.precompute \
 && python -m compileall -q -b cityrisk engine api ml llm generator feeds \
 && find cityrisk engine api ml llm generator feeds -name '*.py' -delete \
 && find cityrisk engine api ml llm generator feeds -name '__pycache__' -prune -exec rm -rf {} +

COPY --from=web /web/dist/ web/dist/
RUN useradd --create-home --uid 1000 cityrisk && chown -R cityrisk /app/data
USER cityrisk

# The Space is served over HTTPS inside an iframe on huggingface.co.
ENV PORT=7860 \
    CITYRISK_WEB_DIR=/app/web/dist \
    CITYRISK_WARM_ALL=1 \
    CITYRISK_COOKIE_SECURE=1 \
    CITYRISK_COOKIE_SAMESITE=none
EXPOSE 7860
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port \"$PORT\" --proxy-headers --forwarded-allow-ips='*' --no-access-log --timeout-graceful-shutdown 3"]
