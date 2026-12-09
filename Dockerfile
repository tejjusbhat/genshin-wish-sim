FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    WISHSIM_ENV=production \
    WISHSIM_CACHE_DIR=/tmp/wishsim-cache

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY wishsim ./wishsim
COPY api ./api
COPY web ./web
# precomputed goal costs and recommendations (python -m wishsim.precompute)
COPY data ./data

# run as an unprivileged user; the code is read-only to it
RUN useradd --system --uid 10001 --no-create-home wishsim
USER wishsim

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ['PORT'], timeout=3)"
# WISHSIM_API_KEYS must be set at run time (python -m api.keys new <name>).
# FORWARDED_ALLOW_IPS: address of your reverse proxy, so rate limits see real client IPs.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-127.0.0.1} --no-server-header"]
