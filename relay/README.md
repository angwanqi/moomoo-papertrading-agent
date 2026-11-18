# Telegram relay for Qoder Cloud Agents (Cloud Run)

A thin pipe between your Telegram chat and one Qoder session (the concierge agent).

- `POST /telegram` receives your Telegram messages and posts them to the session as `user.message`.
- `POST /qoder` receives Qoder's `session.status_idled` webhook, fetches the new
  `agent.message` events and sends them to your chat.
- Messages sent while the agent is mid-turn (HTTP 409) are queued in Firestore and
  delivered when it goes idle.

Only your chat ID is served. Every other sender is ignored.

## What you need first

| Value | Where it comes from |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Create a bot with @BotFather (`/newbot`) |
| `TELEGRAM_CHAT_ID` | Message your bot once, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and read `message.chat.id` |
| `TELEGRAM_WEBHOOK_SECRET` | Any random string you make up (letters, digits, `_`, `-`) |
| `QODER_ACCESS_TOKEN` | Qoder console, Settings > Personal Access Tokens |
| `QODER_SESSION_ID` | The `sess_...` id of your concierge agent's session |
| `QODER_WEBHOOK_SECRET` | Returned once when you create the webhook endpoint (step 4) |

## 1. Prepare the project

```bash
gcloud config set project YOUR_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com firestore.googleapis.com secretmanager.googleapis.com
gcloud firestore databases create --location=asia-southeast1
```

## 2. Store the secrets

```bash
printf '%s' 'BOT_TOKEN_HERE'      | gcloud secrets create tg-bot-token --data-file=-
printf '%s' 'RANDOM_STRING_HERE'  | gcloud secrets create tg-webhook-secret --data-file=-
printf '%s' 'QODER_PAT_HERE'      | gcloud secrets create qoder-access-token --data-file=-
printf '%s' 'whsec_placeholder'   | gcloud secrets create qoder-webhook-secret --data-file=-
```

Give the Cloud Run runtime service account access to secrets and Firestore:

```bash
PROJECT_NUMBER=$(gcloud projects describe YOUR_PROJECT_ID --format='value(projectNumber)')
SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:${SA}" --role=roles/secretmanager.secretAccessor
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:${SA}" --role=roles/datastore.user
```

## 3. Deploy

Run this from the folder containing `main.py`:

```bash
gcloud run deploy qoder-telegram-relay \
  --source . \
  --region asia-southeast1 \
  --allow-unauthenticated \
  --max-instances 1 \
  --set-env-vars TELEGRAM_CHAT_ID=YOUR_CHAT_ID,QODER_SESSION_ID=sess_YOUR_SESSION \
  --set-secrets TELEGRAM_BOT_TOKEN=tg-bot-token:latest,TELEGRAM_WEBHOOK_SECRET=tg-webhook-secret:latest,QODER_ACCESS_TOKEN=qoder-access-token:latest,QODER_WEBHOOK_SECRET=qoder-webhook-secret:latest
```

Note the service URL it prints (`https://qoder-telegram-relay-....run.app`).

## 4. Register the Qoder webhook

```bash
curl -s -X POST 'https://api.qoder.com/api/v1/forward/webhook/endpoints' \
  -H "Authorization: Bearer $QODER_PAT" \
  -H 'Content-Type: application/json' \
  -d '{
    "url": "https://YOUR_SERVICE_URL/qoder",
    "description": "Telegram relay",
    "events": ["session.status_idled"]
  }'
```

The response contains `signing_secret` once only. Store it and roll the service:

```bash
printf '%s' 'whsec_REAL_SECRET' | gcloud secrets versions add qoder-webhook-secret --data-file=-
gcloud run services update qoder-telegram-relay --region asia-southeast1 \
  --update-secrets QODER_WEBHOOK_SECRET=qoder-webhook-secret:latest
```

## 5. Register the Telegram webhook

```bash
curl -s "https://api.telegram.org/bot<BOT_TOKEN>/setWebhook" \
  -d "url=https://YOUR_SERVICE_URL/telegram" \
  -d "secret_token=RANDOM_STRING_HERE" \
  -d 'allowed_updates=["message"]'
```

## 6. Test

Send your bot a message. The concierge's reply should arrive when its turn ends.
If nothing comes back, check the logs:

```bash
gcloud run services logs read qoder-telegram-relay --region asia-southeast1 --limit 50
```

## Notes

- The relay reads replies only from `QODER_SESSION_ID`. Idle events from your
  scheduled trading sessions are ignored.
- If you archive the concierge session and start a new one, update
  `QODER_SESSION_ID` and delete the `relay/state` document in Firestore.
- `test_relay.py` runs offline with fakes: `python3 test_relay.py`.
- The Qoder calls follow the public API docs. They have not been run against a
  live Qoder account, so do the step 6 test before relying on it.
