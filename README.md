# Stock Watcher

Track companies, find strong stocks by sector, and compare price moves with news sentiment
and with the companies that depend on each other.

## Screens

| Screen | What it does |
|---|---|
| Entry | Search by company name or ticker and add it to your list with its sector. Private companies (for example Anthropic) can be added by name. |
| Sectors | Your stocks grouped by sector. 🔍 opens the best performers of a sector (1m, 3m, 6m, 1y) so you can select and add them. |
| Analyse | One year candlestick chart with patterns, line chart with news-mood icons, headline sentiment, a 30-day range projection and the dependent companies. |

## How it works (free Spark plan)

```
GitHub Actions (when you click Refresh) ── fetches prices and news ──▶ Firestore
Browser ◀── page from Firebase Hosting ── reads and edits ──▶ Firestore
```

Past prices and headlines are stored, so each run downloads only what is new (a split or
dividend triggers one full price download). Headlines are searchable on the Analyse screen.

Everything is in the Firebase project `stock-watcher-5f27c`, separate from every other
project. Nothing runs on a schedule: **⟳ Refresh data** in the app fetches everything from the
last run up to today, and takes a few minutes. A stock you just added has no charts until then.
The first click asks for a fine-grained GitHub token (this repository only, **Actions: Read and
write**), which stays in your browser. You can also use Actions → **Refresh data** →
**Run workflow**.

## One-time setup

1. [Turn on Google sign-in](https://console.firebase.google.com/project/stock-watcher-5f27c/authentication/providers). ✅ done
2. Say who may sign in: in [Firestore](https://console.firebase.google.com/project/stock-watcher-5f27c/firestore)
   start a collection `allowed` and add a document whose **ID is your Google address**
   (no fields needed).
3. In [Google Cloud IAM](https://console.cloud.google.com/iam-admin/iam?project=stock-watcher-5f27c),
   edit the `firebase-adminsdk-…` account and add the role **Firebase Admin**, so it can deploy.
4. [Generate a private key](https://console.firebase.google.com/project/stock-watcher-5f27c/settings/serviceaccounts/adminsdk)
   and paste the whole file into a new GitHub secret named `FIREBASE_SERVICE_ACCOUNT`
   ([New secret](https://github.com/anilknayak/stock_watcher/settings/secrets/actions/new)).
   Then delete the downloaded file. Never commit it.

## Deploy a version

Publish a GitHub release with a tag such as `v1.0.0`. The workflow deploys it, and the header
shows `v1.0.0`. Tests run earlier, on each pull request into `main`. The app is at https://stock-watcher-5f27c.web.app.
Then click **⟳ Refresh data** once.

To roll back, run **Deploy on release** from the Actions tab and choose an older tag.

## TODO later: upgrade to Blaze

- [ ] When you want live data (prices fetched as you click, charts as soon as you add a
  stock), [upgrade to Blaze](https://console.firebase.google.com/project/stock-watcher-5f27c/usage/details),
  set a budget alert, and move the fetching to a Cloud Run service. The first version of
  this repo (pull request #1) has that server.

## Run locally (optional)

Needs Docker. Uses the Firebase emulators, never your deployed data.

```bash
docker compose up --build -d
```

Then fetch data (this also lets the local test account in):

```bash
docker compose run --rm --build job
```

Open http://localhost:8050 and click "Sign in with Google" (no real account is used). Run the
job again after adding stocks. Stop with `docker compose down`; your local list is kept in
`.emulator-data/`.

## Tests

```bash
docker compose run --rm --build test
```

## Good to know

- Prices come from Yahoo Finance (unofficial `yfinance` library) and headlines from Google
  News RSS. Both are free and can change or rate-limit without notice.
- The repository is public, so are its Actions logs. The job logs counts only.
- Sentiment is scored from headlines only and misreads some. A headline on the same day as a
  price move does not show that it caused it. The projection is not a prediction of events.
- Starter dependency links are hand-written and may be incomplete or out of date.
- Nothing here is investment advice.
