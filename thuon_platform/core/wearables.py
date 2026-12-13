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


class WearableStore:
	def __init__(self, db_path: Path | None = None):
		self.db_path = Path(db_path) if db_path else _db_path()
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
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
		return sqlite3.connect(str(self.db_path), check_same_thread=False)

	def record(self, type: str, text: str = '', approval_id: str = '', source: str = '',
			   result_status: str = '', result_detail: str = '') -> dict:
		event = {'id': 'wear-' + uuid.uuid4().hex[:12], 'created_at': time.time(),
				 'type': str(type or 'note'), 'source': str(source or ''),
				 'text': str(text or '')[:4000], 'approval_id': str(approval_id or ''),
				 'result_status': str(result_status or ''), 'result_detail': str(result_detail or '')[:500]}
		with self._lock:
			with self._connect() as conn:
				conn.execute(
					'INSERT INTO wearable_events (id, created_at, type, source, text, approval_id, result_status, result_detail) '
					'VALUES (?,?,?,?,?,?,?,?)',
					(event['id'], event['created_at'], event['type'], event['source'], event['text'],
					 event['approval_id'], event['result_status'], event['result_detail']))
		return event

	def recent(self, limit: int = 50) -> list[dict]:
		with self._connect() as conn:
			rows = conn.execute(
				'SELECT id, created_at, type, source, text, approval_id, result_status, result_detail '
				'FROM wearable_events ORDER BY created_at DESC LIMIT ?',
				(int(limit),)).fetchall()
		keys = ('id', 'created_at', 'type', 'source', 'text', 'approval_id', 'result_status', 'result_detail')
		return [dict(zip(keys, r, strict=False)) for r in rows]

	def count(self) -> int:
		with self._connect() as conn:
			return int(conn.execute('SELECT COUNT(*) FROM wearable_events').fetchone()[0])

	def clear(self) -> int:
		with self._lock:
			with self._connect() as conn:
				cur = conn.execute('DELETE FROM wearable_events')
				return int(cur.rowcount or 0)


_store_lock = threading.Lock()


def get_wearable_store() -> WearableStore:
	path = _db_path()
	store = getattr(get_wearable_store, '_instance', None)
	if store is None or store.db_path != path:
		with _store_lock:
			store = getattr(get_wearable_store, '_instance', None)
			if store is None or store.db_path != path:
				store = WearableStore(path)
				get_wearable_store._instance = store  # type: ignore[attr-defined]
	return store
