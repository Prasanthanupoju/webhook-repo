# webhook-repo (GitHub Webhook Receiver)

Flask app that receives GitHub webhook events, stores **only minimal required fields** in MongoDB, exposes an API to fetch events, and serves a small UI that polls every 15 seconds.

## Stored MongoDB schema (minimal)

```json
{
  "author": "String",
  "action": "push | pull_request | merge",
  "from_branch": "String or null",
  "to_branch": "String",
  "timestamp": "ISO string"
}
```

No full GitHub payload is stored.

## Local setup

### 1) Start MongoDB

Ensure MongoDB is running locally on `mongodb://localhost:27017`.

### 2) Create virtualenv + install dependencies

From `webhook-repo/`:

```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 3) Configure environment

Edit `.env` if needed:

- `MONGO_URI` (default `mongodb://localhost:27017`)
- `MONGO_DB` (default `github_webhooks`)
- `MONGO_COLLECTION` (default `events`)
- `WEBHOOK_SECRET` (optional but recommended)

### 4) Run Flask

```bash
python app.py
```

Open:
- UI: `http://localhost:5000/`
- API: `http://localhost:5000/events`

## Connect GitHub Webhooks using ngrok

### 1) Run ngrok

In a new terminal:

```bash
ngrok http 5000
```

Copy the `https://...ngrok-free.app` forwarding URL.

### 2) Create webhook on GitHub (in action-repo)

In your GitHub repo:

- Go to **Settings → Webhooks → Add webhook**
- **Payload URL**: `https://<your-ngrok-domain>/webhook`
- **Content type**: `application/json`
- **Secret**:
  - Leave empty **only** if `WEBHOOK_SECRET` is empty in `.env`
  - Otherwise set it to the same value as `WEBHOOK_SECRET`
- **Which events would you like to trigger this webhook?**
  - Select **Let me select individual events**
  - Enable:
    - **Pushes**
    - **Pull requests**
- Click **Add webhook**

GitHub will send a ping event; this app ignores it (returns `204`).

## Event detection + formatting (required)

The UI displays events as:

- Push:
  - `{author} pushed to {to_branch} on {timestamp}`
- Pull request (opened):
  - `{author} submitted a pull request from {from_branch} to {to_branch} on {timestamp}`
- Merge (detected via pull_request closed + merged=true):
  - `{author} merged branch {from_branch} to {to_branch} on {timestamp}`

Timestamp is displayed like:
`1st April 2021 - 9:30 PM UTC`

## Endpoints

- `POST /webhook`
  - Reads `X-GitHub-Event`
  - Optionally validates `X-Hub-Signature-256` when `WEBHOOK_SECRET` is set
  - Extracts minimal fields and inserts into MongoDB
- `GET /events?limit=20`
  - Returns latest events sorted by timestamp (desc)
- `GET /`
  - UI that polls `/events` every 15 seconds

## Final submission checklist

- [ ] `webhook-repo/` contains: `app.py`, `requirements.txt`, `.env`, `templates/index.html`, `static/style.css`
- [ ] MongoDB stores only the minimal schema (no full payloads)
- [ ] Handles:
  - [ ] Push events
  - [ ] Pull request opened events
  - [ ] Merge detection via PR closed + merged=true
- [ ] `/events` returns latest-first
- [ ] UI polls every 15 seconds and formats strings exactly as required
- [ ] Webhook configured on `action-repo` to send Push + Pull request events to ngrok URL
