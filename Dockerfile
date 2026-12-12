FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt waitress==3.0.2 \
    && useradd --uid 10001 --create-home predictor \
    && mkdir -p data/processed

COPY app.py build_dataset.py model_snapshot.json recency_results.json ./
COPY src/ ./src/
COPY sql/ ./sql/
COPY season2027/*.json ./season2027/
COPY templates/ ./templates/
COPY static/ ./static/

USER predictor
EXPOSE 5050
HEALTHCHECK --interval=30s --start-period=10s --timeout=5s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:5050/metrics', timeout=4).close()"]
CMD ["waitress-serve", "--listen=0.0.0.0:5050", "--call", "app:create_app"]
