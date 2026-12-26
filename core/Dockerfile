# Home AI OS — Core API (Stage 05)
# Build context is the repository root (so hardware/ is bundled cleanly).
# Runs as non-root user (1000:1000) and never mounts /var/run/docker.sock.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOMEAI_DATA_DIR=/var/lib/homeai/core

WORKDIR /app

COPY core/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --system --gid 1000 homeai && useradd --system --uid 1000 --gid homeai --home-dir /app --shell /usr/sbin/nologin homeai \
    && mkdir -p /var/lib/homeai/core \
    && chown -R homeai:homeai /var/lib/homeai/core /app

COPY core/app ./app
COPY core/agent ./agent
COPY hardware ./hardware
COPY intelligence ./intelligence
COPY integrations ./integrations
COPY security ./security
COPY updates ./updates

USER homeai

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/healthz', timeout=3)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
