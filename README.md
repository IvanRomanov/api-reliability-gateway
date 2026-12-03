<img width="1200" height="675" alt="screenshot" src="https://github.com/user-attachments/assets/349c451b-4121-488f-8c79-ed46cd6caf5a" />

# API Reliability Gateway

A compact FastAPI demonstration of reliable webhook ingestion. It verifies HMAC-SHA256 signatures, stores events in SQLite, and prevents duplicate processing through an idempotency key (`event_id`).

## Why this matters

Real integrations must handle retries, duplicate deliveries, untrusted payloads, and restarts. This project demonstrates the foundation of a dependable webhook receiver without pretending to be a complete production message broker.

## Features

- FastAPI endpoints with OpenAPI docs
- HMAC-SHA256 signature verification
- SQLite event store
- Unique event ID for idempotent ingestion
- Duplicate detection and event lookup
- Unit tests for valid signatures, invalid signatures, and duplicate events

## Run locally

```bash
python -m venv .venv
# activate the environment, then:
pip install -r requirements.txt
export WEBHOOK_SECRET='local-demo-secret'  # PowerShell: $env:WEBHOOK_SECRET='local-demo-secret'
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Send a signed event

The signature is `sha256=` plus the HMAC-SHA256 hex digest of the exact JSON request body.

```bash
python - <<'PY'
import hashlib, hmac, json, urllib.request
secret = b"local-demo-secret"
payload = json.dumps({"event_id":"evt-1001","event_type":"order.created","data":{"order_id":"A-42"}}, separators=(",", ":")).encode()
signature = "sha256=" + hmac.new(secret, payload, hashlib.sha256).hexdigest()
request = urllib.request.Request(
    "http://127.0.0.1:8000/webhooks/events",
    data=payload,
    headers={"Content-Type":"application/json", "X-Signature":signature},
    method="POST",
)
print(urllib.request.urlopen(request).read().decode())
PY
```

Repeat the command: the response will mark the event as a duplicate instead of creating another row.

## Tests

```bash
pytest -q
```

## Production hardening ideas

Use PostgreSQL, a queue/outbox pattern, secret rotation, key IDs, rate limiting, structured logs, metrics, retention rules, and a separate worker for side effects. Validate upstream provider-specific signature formats before using this design in production.
