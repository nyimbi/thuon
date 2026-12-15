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


from core.pg_runtime import PgDualMixin


class WebhookEventStore(PgDualMixin):
	def __init__(self, db_path: Path | None = None, pg_uri: str | None = None,
				 runtime=None):
		if not os.environ.get('THUON_WEBHOOK_EVENTS_DB'):
			self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		else:
			self._pg_uri, self._runtime, self._pg, self._is_default_pg = pg_uri, runtime, pg_uri is not None or runtime is not None, False
		self.db_path = Path(db_path) if db_path else _default_db_path()
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS webhook_events (id TEXT PRIMARY KEY, '
					'pipeline TEXT NOT NULL, payload TEXT NOT NULL, '
					'secret_present INTEGER NOT NULL DEFAULT 0, created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_whk_pipeline ON webhook_events(pipeline, created_at)')
				conn.commit()
			self._import_legacy_tables(['webhook_events'], 'webhook_events', self.db_path)
		else:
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
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute(
						'INSERT INTO webhook_events (id, pipeline, payload, secret_present, created_at) VALUES (%s,%s,%s,%s,%s)',
						(event_id, str(pipeline), json.dumps(payload or {}, default=str),
						 1 if secret_present else 0, time.time()))
					if cap_per_pipeline and cap_per_pipeline > 0:
						cur.execute(
							'DELETE FROM webhook_events WHERE pipeline = %s AND id NOT IN '
							'(SELECT id FROM webhook_events WHERE pipeline = %s ORDER BY created_at DESC LIMIT %s)',
							(str(pipeline), str(pipeline), int(cap_per_pipeline)))
					conn.commit()
			else:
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
		d = self._query_one(
			'SELECT * FROM webhook_events WHERE id = ?', 'SELECT * FROM webhook_events WHERE id = %s',
			(str(event_id or ''),))
		if d is None:
			return None
		try:
			d['payload'] = json.loads(d['payload'] or '{}')
		except Exception:
			d['payload'] = {}
		d['secret_present'] = bool(d['secret_present'])
		return d

	def list_for(self, pipeline: str, limit: int = 20) -> list[dict]:
		rows = self._query(
			'SELECT * FROM webhook_events WHERE pipeline = ? ORDER BY created_at DESC LIMIT ?',
			'SELECT * FROM webhook_events WHERE pipeline = %s ORDER BY created_at DESC LIMIT %s',
			(str(pipeline), int(limit)))
		out = []
		for d in rows:
			try:
				d['payload'] = json.loads(d['payload'] or '{}')
			except Exception:
				d['payload'] = {}
			d['secret_present'] = bool(d['secret_present'])
			out.append(d)
		return out


def get_webhook_event_store() -> WebhookEventStore:
	if not os.environ.get('THUON_WEBHOOK_EVENTS_DB'):
		from core.pg_runtime import pg_enabled

		if pg_enabled():
			store = getattr(get_webhook_event_store, '_instance', None)
			if store is None or not store._pg:
				store = WebhookEventStore()
				get_webhook_event_store._instance = store  # type: ignore[attr-defined]
			return store
	path = _default_db_path()
	store = getattr(get_webhook_event_store, '_instance', None)
	if store is None or store._pg or store.db_path != path:
		store = WebhookEventStore(path)
		get_webhook_event_store._instance = store  # type: ignore[attr-defined]
	return store
