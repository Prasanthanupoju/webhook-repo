import hmac
import hashlib
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from pymongo import MongoClient, DESCENDING


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _to_iso_utc(value) -> str:
    if isinstance(value, str) and value:
        # GitHub timestamps are usually already ISO8601 with Z; keep them.
        return value
    return _utc_now_iso()


def _branch_from_ref(ref: str) -> str:
    if not isinstance(ref, str):
        return ""
    prefix = "refs/heads/"
    return ref[len(prefix) :] if ref.startswith(prefix) else ref


def _verify_signature(raw_body: bytes, signature_header: str | None, secret: str) -> bool:
    if not secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    received = signature_header.split("=", 1)[1]
    return hmac.compare_digest(expected, received)


def _extract_push(payload: dict) -> dict | None:
    author = (
        (payload.get("sender") or {}).get("login")
        or (payload.get("pusher") or {}).get("name")
        or "unknown"
    )
    to_branch = _branch_from_ref(payload.get("ref", ""))

    head_commit = payload.get("head_commit") or {}
    timestamp = head_commit.get("timestamp")
    if not timestamp and isinstance(payload.get("commits"), list) and payload["commits"]:
        timestamp = (payload["commits"][-1] or {}).get("timestamp")

    if not to_branch:
        return None

    return {
        "author": author,
        "action": "push",
        "from_branch": None,
        "to_branch": to_branch,
        "timestamp": _to_iso_utc(timestamp),
    }


def _extract_pull_request(payload: dict) -> dict | None:
    action = payload.get("action")
    pr = payload.get("pull_request") or {}

    from_branch = ((pr.get("head") or {}).get("ref")) if isinstance(pr, dict) else None
    to_branch = ((pr.get("base") or {}).get("ref")) if isinstance(pr, dict) else None

    if action == "opened":
        author = ((pr.get("user") or {}).get("login")) or "unknown"
        timestamp = pr.get("created_at")
        if not to_branch:
            return None
        return {
            "author": author,
            "action": "pull_request",
            "from_branch": from_branch,
            "to_branch": to_branch,
            "timestamp": _to_iso_utc(timestamp),
        }

    if action == "closed" and pr.get("merged") is True:
        merged_by = (pr.get("merged_by") or {}).get("login")
        author = merged_by or (payload.get("sender") or {}).get("login") or "unknown"
        timestamp = pr.get("merged_at") or pr.get("closed_at")
        if not to_branch:
            return None
        return {
            "author": author,
            "action": "merge",
            "from_branch": from_branch,
            "to_branch": to_branch,
            "timestamp": _to_iso_utc(timestamp),
        }

    return None


def create_app() -> Flask:
    load_dotenv()

    app = Flask(__name__)

    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    mongo_db = os.getenv("MONGO_DB", "github_webhooks")
    mongo_collection = os.getenv("MONGO_COLLECTION", "events")
    webhook_secret = os.getenv("WEBHOOK_SECRET", "")

    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
    db = client[mongo_db]
    col = db[mongo_collection]
    col.create_index([("timestamp", DESCENDING)])

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.post("/webhook")
    def webhook():
        raw = request.get_data(cache=False) or b""
        if not _verify_signature(raw, request.headers.get("X-Hub-Signature-256"), webhook_secret):
            return jsonify({"error": "invalid signature"}), 401

        event = request.headers.get("X-GitHub-Event", "")
        payload = request.get_json(silent=True) or {}

        doc = None
        if event == "push":
            doc = _extract_push(payload)
        elif event == "pull_request":
            doc = _extract_pull_request(payload)

        if not doc:
            return ("", 204)

        # Enforce minimal schema only.
        clean = {
            "author": doc.get("author") or "unknown",
            "action": doc.get("action"),
            "from_branch": doc.get("from_branch", None),
            "to_branch": doc.get("to_branch"),
            "timestamp": doc.get("timestamp"),
        }
        col.insert_one(clean)
        return jsonify({"status": "ok"}), 201

    @app.get("/events")
    def events():
        try:
            limit = int(request.args.get("limit", "20"))
        except ValueError:
            limit = 20
        limit = max(1, min(limit, 100))

        items = list(col.find({}, {"_id": 0}).sort("timestamp", DESCENDING).limit(limit))
        return jsonify(items), 200

    return app


app = create_app()

if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=5000, debug=debug)
