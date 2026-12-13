# core/webhook_events.py
"""Captured webhook deliveries — the replayable event log.

Every POST /api/webhooks/<pipeline> is recorded here (payload +
timestamp, never the secret value) so any delivery can be replayed
through the pipeline later via the replay endpoint.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path


def _default_db_path() -> Path:
	override = os.environ.get('THUON_WEBHOOK_EVENTS_DB', '')
	if override:
		return Path(override)
	import re as _re

	from core.chat_store import data_dir

	env_name = _re.sub(r'[^A-Za-z0-9_-]', '', str(os.environ.get('THUON_ENV') or '').strip())
	fname = f'webhook_events.{env_name}.db' if env_name and env_name != 'default' else 'webhook_events.db'
	return data_dir() / fname


class WebhookEventStore:
	def __init__(self, db_path: Path | None = None):
		self.db_path = Path(db_path) if db_path else _default_db_path()
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		self._connect().executescript(
			"""
			CREATE TABLE IF NOT EXISTS webhook_events (
				id TEXT PRIMARY KEY, pipeline TEXT NOT NULL, payload TEXT NOT NULL,
				secret_present INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL
			);
			CREATE INDEX IF NOT EXISTS idx_whk_pipeline ON webhook_events(pipeline, created_at);
			"""
		)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		return conn

	def record(self, pipeline: str, payload: dict, secret_present: bool = False,
			   cap_per_pipeline: int = 100) -> str:
		event_id = 'whk-' + uuid.uuid4().hex[:12]
		with self._lock:
			with self._connect() as conn:
				conn.execute(
					'INSERT INTO webhook_events (id, pipeline, payload, secret_present, created_at) VALUES (?,?,?,?,?)',
					(event_id, str(pipeline), json.dumps(payload or {}, default=str),
					 1 if secret_present else 0, time.time()),
				)
				if cap_per_pipeline and cap_per_pipeline > 0:
					conn.execute(
						'DELETE FROM webhook_events WHERE pipeline = ? AND id NOT IN (SELECT id FROM webhook_events WHERE pipeline = ? ORDER BY created_at DESC LIMIT ?)',
						(str(pipeline), str(pipeline), int(cap_per_pipeline)),
					)
		return event_id

	def get(self, event_id: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM webhook_events WHERE id = ?', (str(event_id or ''),)).fetchone()
		if row is None:
			return None
		d = dict(row)
		try:
			d['payload'] = json.loads(d['payload'] or '{}')
		except Exception:
			d['payload'] = {}
		d['secret_present'] = bool(d['secret_present'])
		return d

	def list_for(self, pipeline: str, limit: int = 20) -> list[dict]:
		with self._connect() as conn:
			rows = conn.execute(
				'SELECT * FROM webhook_events WHERE pipeline = ? ORDER BY created_at DESC LIMIT ?',
				(str(pipeline), int(limit)),
			).fetchall()
		out = []
		for row in rows:
			d = dict(row)
			try:
				d['payload'] = json.loads(d['payload'] or '{}')
			except Exception:
				d['payload'] = {}
			d['secret_present'] = bool(d['secret_present'])
			out.append(d)
		return out


def get_webhook_event_store() -> WebhookEventStore:
	path = _default_db_path()
	store = getattr(get_webhook_event_store, '_instance', None)
	if store is None or store.db_path != path:
		store = WebhookEventStore(path)
		get_webhook_event_store._instance = store  # type: ignore[attr-defined]
	return store
