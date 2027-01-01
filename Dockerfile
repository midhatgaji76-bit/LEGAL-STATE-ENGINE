FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LSE_ENV=production
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates libseccomp2 postgresql-client-17 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=app:app src ./src
COPY --chown=app:app frontend ./frontend
COPY --chown=app:app legal_data/*.json ./legal_data/
USER app
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn src.api:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers --forwarded-allow-ips '${LSE_TRUSTED_PROXIES:-127.0.0.1}' --no-access-log"]
