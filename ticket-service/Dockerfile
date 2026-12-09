# ticket-service: Campus Facility Ticketing API
FROM public.ecr.aws/docker/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/tickets.db \
    DB_SSL_CA=/etc/ssl/rds/global-bundle.pem \
    APP_VERSION=v2
# DB_HOST / DB_USER / DB_PASSWORD etc. are NOT baked in: pass them at run time (--env-file).

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Public Amazon RDS CA bundle (not a secret) so the app can verify the RDS TLS certificate
# (no ADD --chmod: it needs BuildKit, which the Ubuntu docker.io package may lack)
ADD https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem /etc/ssl/rds/global-bundle.pem
RUN chmod 0644 /etc/ssl/rds/global-bundle.pem

COPY app/ ./app/

# Run as a non-root user; /data is only used by the SQLite fallback (DB_HOST empty)
RUN useradd --create-home --uid 1001 appuser \
    && mkdir -p /data && chown appuser:appuser /data
USER appuser
VOLUME ["/data"]

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
