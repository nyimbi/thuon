# core/wearables.py
"""Wearable micro-interaction event store (SQLite, durability like approvals).

Watch/phone companions POST events (capture/approve/status/note/dictate);
events are stored verbatim with the action result so the inbox can show
what the wrist asked for and what Thuon did about it.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path


def _db_path() -> Path:
	override = os.environ.get('THUON_WEARABLE_DB', '')
	if override:
		return Path(override)
	from core.chat_store import data_dir

	env_name = ''.join(c for c in str(os.environ.get('THUON_ENV') or '') if c.isalnum() or c in '_-')
	fname = f'wearables.{env_name}.db' if env_name and env_name != 'default' else 'wearables.db'
	return data_dir() / fname


from core.pg_runtime import PgDualMixin


class WearableStore(PgDualMixin):
	def __init__(self, db_path: Path | None = None, pg_uri: str | None = None,
				 runtime=None):
		# THUON_WEARABLE_DB env pin keeps sqlite (test/dev isolation).
		if not os.environ.get('THUON_WEARABLE_DB'):
			self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		else:
			self._pg_uri, self._runtime, self._pg, self._is_default_pg = pg_uri, runtime, pg_uri is not None or runtime is not None, False
		self.db_path = Path(db_path) if db_path else _db_path()
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					"CREATE TABLE IF NOT EXISTS wearable_events (id TEXT PRIMARY KEY, "
					"created_at DOUBLE PRECISION NOT NULL, type TEXT NOT NULL, "
					"source TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '', "
					"approval_id TEXT NOT NULL DEFAULT '', "
					"result_status TEXT NOT NULL DEFAULT '', result_detail TEXT NOT NULL DEFAULT '')")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_wearables_created ON wearable_events(created_at DESC)')
				conn.commit()
			self._import_legacy_tables(['wearable_events'], 'wearable_events', self.db_path)
		else:
			self._connect().executescript(
				"""
				CREATE TABLE IF NOT EXISTS wearable_events (
					id TEXT PRIMARY KEY, created_at REAL NOT NULL,
					type TEXT NOT NULL, source TEXT NOT NULL DEFAULT '',
					text TEXT NOT NULL DEFAULT '', approval_id TEXT NOT NULL DEFAULT '',
					result_status TEXT NOT NULL DEFAULT '', result_detail TEXT NOT NULL DEFAULT ''
				);
				CREATE INDEX IF NOT EXISTS idx_wearables_created ON wearable_events(created_at DESC);
				"""
			)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		return conn

	def record(self, type: str, text: str = '', approval_id: str = '', source: str = '',
			   result_status: str = '', result_detail: str = '') -> dict:
		event = {'id': 'wear-' + uuid.uuid4().hex[:12], 'created_at': time.time(),
				 'type': str(type or 'note'), 'source': str(source or ''),
				 'text': str(text or '')[:4000], 'approval_id': str(approval_id or ''),
				 'result_status': str(result_status or ''), 'result_detail': str(result_detail or '')[:500]}
		with self._lock:
			self._modify(
				'INSERT INTO wearable_events (id, created_at, type, source, text, approval_id, result_status, result_detail) VALUES (?,?,?,?,?,?,?,?)',
				'INSERT INTO wearable_events (id, created_at, type, source, text, approval_id, result_status, result_detail) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
				(event['id'], event['created_at'], event['type'], event['source'], event['text'],
				 event['approval_id'], event['result_status'], event['result_detail']))
		return event

	def recent(self, limit: int = 50) -> list[dict]:
		return self._query(
			'SELECT id, created_at, type, source, text, approval_id, result_status, result_detail '
			'FROM wearable_events ORDER BY created_at DESC LIMIT ?',
			'SELECT id, created_at, type, source, text, approval_id, result_status, result_detail '
			'FROM wearable_events ORDER BY created_at DESC LIMIT %s',
			(int(limit),))

	def count(self) -> int:
		row = self._query_one('SELECT COUNT(*) AS n FROM wearable_events',
							  'SELECT COUNT(*) AS n FROM wearable_events')
		return int(row['n']) if row else 0

	def clear(self) -> int:
		with self._lock:
			sql = 'DELETE FROM wearable_events'
			return int(self._modify(sql, sql) or 0)


_store_lock = threading.Lock()


def get_wearable_store() -> WearableStore:
	if not os.environ.get('THUON_WEARABLE_DB'):
		from core.pg_runtime import pg_enabled

		if pg_enabled():
			store = getattr(get_wearable_store, '_instance', None)
			if store is None or not store._pg:
				with _store_lock:
					store = getattr(get_wearable_store, '_instance', None)
					if store is None or not store._pg:
						store = WearableStore()
						get_wearable_store._instance = store  # type: ignore[attr-defined]
			return store
	path = _db_path()
	store = getattr(get_wearable_store, '_instance', None)
	if store is None or store._pg or store.db_path != path:
		with _store_lock:
			store = getattr(get_wearable_store, '_instance', None)
			if store is None or store._pg or store.db_path != path:
				store = WearableStore(path)
				get_wearable_store._instance = store  # type: ignore[attr-defined]
	return store
