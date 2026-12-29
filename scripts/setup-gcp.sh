#!/usr/bin/env bash
# One-time setup of the Google Cloud side of the deployment.
# Run it in Google Cloud Shell (https://shell.cloud.google.com) as the project owner,
# after linking a billing account (Blaze plan) to the project. Safe to run again.
set -euo pipefail

PROJECT=stock-watcher-5f27c
REGION=us-central1
REPO=anilknayak/stock_watcher
DEPLOYER=github-deployer@$PROJECT.iam.gserviceaccount.com
RUNTIME=stock-watcher-run@$PROJECT.iam.gserviceaccount.com

gcloud config set project "$PROJECT"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  firestore.googleapis.com firebaserules.googleapis.com firebasehosting.googleapis.com \
  iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com \
  identitytoolkit.googleapis.com

gcloud artifacts repositories describe app --location="$REGION" >/dev/null 2>&1 ||
  gcloud artifacts repositories create app --repository-format=docker --location="$REGION"

for account in github-deployer stock-watcher-run; do
  gcloud iam service-accounts describe "$account@$PROJECT.iam.gserviceaccount.com" >/dev/null 2>&1 ||
    gcloud iam service-accounts create "$account"
done

grant() {
  gcloud projects add-iam-policy-binding "$PROJECT" \
    --member="serviceAccount:$1" --role="$2" --condition=None >/dev/null
}
# The running app may only read and write the database.
grant "$RUNTIME" roles/datastore.user
# GitHub Actions may deploy the service, the site and the database rules.
for role in run.admin artifactregistry.writer firebasehosting.admin firebaserules.admin \
  serviceusage.serviceUsageConsumer; do
  grant "$DEPLOYER" "roles/$role"
done
gcloud iam service-accounts add-iam-policy-binding "$RUNTIME" \
  --member="serviceAccount:$DEPLOYER" --role=roles/iam.serviceAccountUser >/dev/null

# Keyless sign-in from GitHub Actions: no key file is created or stored anywhere.
gcloud iam workload-identity-pools describe github --location=global >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools create github --location=global
gcloud iam workload-identity-pools providers describe stock-watcher \
  --location=global --workload-identity-pool=github >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools providers create-oidc stock-watcher \
    --location=global --workload-identity-pool=github \
    --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
    --attribute-condition="assertion.repository=='$REPO'"

NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$REPO" >/dev/null

echo "Done. The release workflow needs no further values from this script."
