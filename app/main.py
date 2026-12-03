"""Reliable webhook ingestion demo with signature verification and idempotency."""

from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, Field


class WebhookEvent(BaseModel):
    event_id: str = Field(min_length=1, max_length=200)
    event_type: str = Field(min_length=1, max_length=200)
    data: dict[str, Any]


def _connect(db_path: str) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def _initialize(db_path: str) -> None:
    with _connect(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS webhook_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'received',
                received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            )
            """
        )


def create_app(db_path: str | None = None, secret: str | None = None) -> FastAPI:
    resolved_db = db_path or os.getenv("DATABASE_PATH", "./data/events.db")
    resolved_secret = secret if secret is not None else os.getenv("WEBHOOK_SECRET", "change-me")
    _initialize(resolved_db)
    app = FastAPI(title="API Reliability Gateway", version="1.0.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/webhooks/events", status_code=status.HTTP_202_ACCEPTED)
    async def receive_event(
        request: Request,
        x_signature: str = Header(default="", alias="X-Signature"),
    ) -> dict[str, Any]:
        raw_body = await request.body()
        expected = "sha256=" + hmac.new(
            resolved_secret.encode("utf-8"), raw_body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, x_signature):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

        try:
            event = WebhookEvent.model_validate_json(raw_body)
        except Exception as exc:  # Pydantic emits detailed errors; don't leak internals.
            raise HTTPException(status_code=422, detail="Invalid event payload") from exc

        import json

        payload_json = json.dumps(event.model_dump(), separators=(",", ":"), sort_keys=True)
        with _connect(resolved_db) as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO webhook_events(event_id, event_type, payload_json) VALUES (?, ?, ?)",
                (event.event_id, event.event_type, payload_json),
            )
            inserted = cursor.rowcount == 1

        return {
            "event_id": event.event_id,
            "accepted": True,
            "duplicate": not inserted,
            "processing_status": "received" if inserted else "already_received",
        }

    @app.get("/webhooks/events/{event_id}")
    def get_event(event_id: str) -> dict[str, Any]:
        with _connect(resolved_db) as connection:
            row = connection.execute(
                "SELECT event_id, event_type, payload_json, status, received_at "
                "FROM webhook_events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Event not found")
        import json

        return {
            "event_id": row["event_id"],
            "event_type": row["event_type"],
            "payload": json.loads(row["payload_json"]),
            "status": row["status"],
            "received_at": row["received_at"],
        }

    return app


app = create_app()
