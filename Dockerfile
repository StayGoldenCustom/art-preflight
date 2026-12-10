# Build context is the "Art Preflight" folder (rules file + service code).
#   gcloud run deploy uses this file automatically (see deploy-cloudrun.ps1)
# Same Python version the tests run on
FROM python:3.14-slim

# Ghostscript reads EPS files and supplies the CMYK profile for the gamut check
RUN apt-get update && apt-get install -y --no-install-recommends ghostscript \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY service/app.py ./
COPY service/preflight ./preflight
COPY preflight-rules.json ./preflight-rules.json

ENV RULES_PATH=/app/preflight-rules.json \
    CMYK_PROFILE=/usr/share/color/icc/ghostscript/default_cmyk.icc \
    PYTHONUNBUFFERED=1

RUN useradd --create-home preflight
USER preflight

EXPOSE 8080
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080}"]
