# Stock Watcher

Track companies, find strong stocks by sector, and compare price moves with news sentiment
and with the companies that depend on each other.

## Screens

| Screen | What it does |
|---|---|
| Entry | Search by company name or ticker and add it to your list with its sector. Private companies (for example Anthropic) can be added by name. |
| Sectors | Your stocks grouped by sector. 🔍 opens the best performers of a sector (1m, 3m, 6m, 1y) so you can select and add them. |
| Analyse | One year candlestick chart with patterns, line chart with news-mood icons, headline sentiment, a 30-day range projection and the dependent companies. |

## How it is hosted

Firebase Hosting → Cloud Run (the Docker image in this repo) → Firestore, all in the Firebase
project `stock-watcher-5f27c`. It is separate from every other project, so it shares no data
with them. Sign-in is with Google, limited to the addresses in `ALLOWED_EMAILS`.

Your data is in the
[Firebase console](https://console.firebase.google.com/project/stock-watcher-5f27c/firestore)
under the `companies` and `dependencies` collections.

## One-time setup (project owner)

1. [Upgrade the project to Blaze](https://console.firebase.google.com/project/stock-watcher-5f27c/usage/details)
   (Cloud Run needs it) and set a budget alert.
2. [Turn on Google sign-in](https://console.firebase.google.com/project/stock-watcher-5f27c/authentication/providers):
   Get started → Google → Enable.
3. In [Cloud Shell](https://shell.cloud.google.com) run:

   ```bash
   git clone https://github.com/anilknayak/stock_watcher.git && bash stock_watcher/scripts/setup-gcp.sh
   ```

4. In GitHub → Settings → Secrets and variables → Actions, add the secret `ALLOWED_EMAILS`
   (your Google address; separate several with commas). Do not commit it: this repo is public.

## Deploy a version

Publish a GitHub release with a tag such as `v1.0.0`. The workflow tests, builds and deploys
it, and the UI header shows `v1.0.0`. The app is then at
https://stock-watcher-5f27c.web.app.

To roll back, open the Actions tab, run "Deploy on release" and choose an older tag.

## Run locally (optional)

Needs Docker. Local runs use a throwaway Firestore emulator with no sign-in, never your
deployed data, and forget everything when stopped.

```bash
docker compose up --build -d
```

Open http://localhost:8050 (`PORT=9000` changes the port). Stop with `docker compose down`.

## Tests

```bash
docker compose --profile test run --rm --build test
```

## Where the data comes from

- Prices and company details: Yahoo Finance through the unofficial `yfinance` library.
- Headlines: Google News RSS.

Both are free, need no key, and can change or rate-limit without notice (cloud servers are
limited more often than home connections). They are meant for personal use.

## Limits

- Sentiment is scored from headlines only, with VADER plus finance words. It misreads some.
- A headline on the same day as a price move does not show that it caused the move.
- The projection extends last year's drift and volatility. It does not predict events.
- Starter dependency links are hand-written and may be incomplete or out of date.
- Nothing here is investment advice.

## Layout

```
app/main.py       API
app/auth.py       Google sign-in check
app/db.py         Firestore and cache
app/market.py     Yahoo Finance
app/news.py       headlines and sentiment
app/analysis.py   patterns, indicators, news alignment, projection
app/seeds.py      starter dependency links
app/static/       UI (plain HTML, CSS, JavaScript)
```
