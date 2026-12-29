# The same image runs locally (docker compose) and in production (Cloud Run).
FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
# Chart library is baked into the image, so the browser needs no CDN.
ADD --chmod=644 https://unpkg.com/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js app/static/vendor/lightweight-charts.js
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT"]

FROM app AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests tests
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

# Keep the production stage last, so a plain `docker build` produces it.
FROM app
