# Local development and tests only. Production needs no container: Firebase Hosting serves
# web/ and GitHub Actions runs the refresh job.
FROM python:3.12-slim AS job
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
CMD ["python", "-m", "app.job"]

FROM job AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests tests
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

# The Firebase emulators: hosting, sign-in and database.
FROM node:22-bookworm-slim AS emulators
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless curl \
  && rm -rf /var/lib/apt/lists/* && npm install -g firebase-tools@14
RUN firebase setup:emulators:firestore
WORKDIR /srv
CMD ["sh", "-c", "exec firebase emulators:start --project demo-stock-watcher --import=/data/export --export-on-exit=/data/export"]
