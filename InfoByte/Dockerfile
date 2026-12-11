FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY main/Frontend/package.json main/Frontend/package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PRACTICE_BROWSER=/usr/bin/chromium \
    PORT=10000

# Chromium keeps its OS sandbox enabled. Do not add --no-sandbox.
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium chromium-sandbox ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
WORKDIR /app/main/Backend
COPY main/Backend/requirements.txt ./
RUN python -m pip install -r requirements.txt
COPY --chown=app:app main /app/main
COPY --from=frontend --chown=app:app /build/node_modules /app/main/Frontend/node_modules
USER app
EXPOSE 10000
CMD ["python", "start_render.py"]
