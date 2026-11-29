ARG BASE_IMAGE=python:3.12-slim
FROM ${BASE_IMAGE}

LABEL org.opencontainers.image.title="Weatherfur" \
      org.opencontainers.image.description="Weather for furry conventions and events, in suit or out" \
      org.opencontainers.image.source="https://github.com/laffiesphere/Weatherfur" \
      org.opencontainers.image.licenses="MIT"

# EFW_DATA_DIR is the instance's own directory: config.json and events.json
# placed there win over the bundled ones (app/config.py). Mount it as a volume.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Europe/Berlin \
    EFW_DATA_DIR=/data

WORKDIR /app

# libaec decodes the CCSDS packing of DWD's native ICON output (app/dwd/ccsds.py).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libaec0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY static/ ./static/
COPY media/ ./media/
COPY config.json events.json ./

RUN useradd --create-home --uid 10001 efweather \
    && mkdir -p /data \
    && chown -R efweather:efweather /app /data
USER efweather

EXPOSE 8000

HEALTHCHECK --interval=60s --timeout=10s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=5).status == 200 else 1)"

CMD ["python", "-m", "app"]
