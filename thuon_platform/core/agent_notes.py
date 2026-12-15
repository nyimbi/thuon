# core/agent_notes.py
"""Agent notes store: per-scope living notes (Duet/Dots lesson).

Each standing agent/watch keeps its own notes — decisions,
preferences, run summaries — scoped by an arbitrary string (watch
name, capability name, 'global'), separate from the global
USER.md/MEMORY.md consolidation files. Notes are plain rows in one
SQLite file: inspectable and deletable per note (the anti-Dots
property: memory you can actually audit).
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path

_LOCK = threading.Lock()


from core.pg_runtime import PgDualMixin


class AgentNotesStore(PgDualMixin):
	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'agent_notes.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS agent_notes (id TEXT PRIMARY KEY, '
					'scope TEXT NOT NULL, kind TEXT NOT NULL DEFAULT \'note\', '
					'text TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_notes_scope ON agent_notes(scope, created_at)')
				conn.commit()
			self._import_legacy_tables(['agent_notes'], 'agent_notes', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS agent_notes (
						id TEXT PRIMARY KEY, scope TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'note',
						text TEXT NOT NULL, created_at REAL NOT NULL
					);
					CREATE INDEX IF NOT EXISTS idx_notes_scope ON agent_notes(scope, created_at);
					"""
				)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	def add(self, scope: str, text: str, kind: str = 'note') -> dict:
		text = str(text or '').strip()
		if not text:
			raise ValueError('text must be non-empty')
		nid = uuid.uuid4().hex[:12]
		row = {'id': nid, 'scope': str(scope or 'global')[:200], 'kind': str(kind or 'note')[:60],
			   'text': text[:8000], 'created_at': time.time()}
		with _LOCK:
			self._modify(
				'INSERT INTO agent_notes (id, scope, kind, text, created_at) VALUES (?, ?, ?, ?, ?)',
				'INSERT INTO agent_notes (id, scope, kind, text, created_at) VALUES (%s, %s, %s, %s, %s)',
				(row['id'], row['scope'], row['kind'], row['text'], row['created_at']))
		return row

	def list_notes(self, scope: str = '', kind: str = '', limit: int = 50) -> list[dict]:
		ph = '%s' if self._pg else '?'
		sql = 'SELECT * FROM agent_notes WHERE 1=1'
		params: list = []
		if scope:
			sql += f' AND scope = {ph}'
			params.append(str(scope))
		if kind:
			sql += f' AND kind = {ph}'
			params.append(str(kind))
		sql += f' ORDER BY created_at DESC LIMIT {ph}'
		params.append(int(limit))
		return self._query(sql, sql, params)

	def search(self, query: str, limit: int = 20) -> list[dict]:
		q = str(query or '').strip()
		if not q:
			return self.list_notes(limit=limit)
		escaped = q[:200].replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
		return self._query(
			"SELECT * FROM agent_notes WHERE text LIKE ? ESCAPE '\\' ORDER BY created_at DESC LIMIT ?",
			"SELECT * FROM agent_notes WHERE text LIKE %s ESCAPE '\\' ORDER BY created_at DESC LIMIT %s",
			(f'%{escaped}%', int(limit)))

	def delete(self, note_id: str) -> bool:
		with _LOCK:
			return self._modify(
				'DELETE FROM agent_notes WHERE id = ?', 'DELETE FROM agent_notes WHERE id = %s',
				(str(note_id),)) > 0
