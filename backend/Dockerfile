FROM python:3.13-slim

WORKDIR /app

# Install curl for healthcheck, libatomic1 for Playwright, ca-certificates, and Tesseract OCR engine
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libatomic1 \
    ca-certificates \
    tesseract-ocr \
    tesseract-ocr-eng \
    tesseract-ocr-hin \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.txt -c requirements.lock

# Install the headless browser used by company research.
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN mkdir -p /ms-playwright && \
    python -m playwright install --only-shell --with-deps chromium && \
    chmod -R 755 /ms-playwright && \
    rm -rf /var/lib/apt/lists/*

# Create dedicated non-root application user
RUN groupadd -g 10001 appuser && \
    useradd -u 10001 -g appuser -d /home/appuser -m -s /bin/bash appuser

COPY . .

# Create attachments data folder and grant permissions
RUN mkdir -p /app/attachments /tmp/celery && \
    chown -R appuser:appuser /app /home/appuser /tmp/celery

ARG APP_VERSION=1.0.0
ARG COMMIT_SHA=c5e983e
ARG BUILD_DATE=2026-11-24
ENV APP_VERSION=$APP_VERSION
ENV GIT_COMMIT_SHA=$COMMIT_SHA
ENV BUILD_DATE=$BUILD_DATE

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
