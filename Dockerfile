# GridSetu live demo: the simulator API and the built dashboard in one container.
# Runs on Hugging Face Spaces (Docker SDK, port 7860), Render, Railway, Fly.io or any Docker host.
#   docker build -t gridsetu .
#   docker run -p 7860:7860 --env-file .env gridsetu      ->  http://localhost:7860

# ---------------------------------------------------------------- 1. dashboard
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# Served by the API itself, so API calls stay same-origin (VITE_API_BASE left empty).
RUN npm run build

# ---------------------------------------------------------------- 2. simulator + API
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd -m -u 1000 user
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src HOME=/home/user \
    PORT=7860 GRIDSETU_HOST=0.0.0.0 GRIDSETU_SEEDS=3 \
    GRIDSETU_MAX_QUEUE=3 GRIDSETU_CHAT_PER_HOUR=30 GRIDSETU_TRUST_PROXY=1
WORKDIR /app
COPY deploy/requirements.lock ./
RUN pip install -r requirements.lock

COPY --chown=user config ./config
COPY --chown=user data ./data
COPY --chown=user src ./src
RUN mkdir -p .cache && chown user:user /app /app/.cache
USER user
# Compute the reference runs now (about 5 minutes) so the demo is ready the moment it starts.
# This layer is rebuilt only when the simulator, the scenario or the streets change.
RUN python -m gridsetu warm

COPY --from=web --chown=user /web/dist ./web/dist

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/v1/health', timeout=4)"
# API keys (GROQ_API_KEY, GEMINI_API_KEY, ANTHROPIC_API_KEY, ...) come from the host's secrets.
CMD ["python", "-m", "gridsetu", "serve"]
