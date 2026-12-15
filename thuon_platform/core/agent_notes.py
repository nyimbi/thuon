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


class AgentNotesStore:
	def __init__(self, db_path: Path | str | None = None):
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'agent_notes.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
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
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO agent_notes (id, scope, kind, text, created_at) VALUES (?, ?, ?, ?, ?)',
				(row['id'], row['scope'], row['kind'], row['text'], row['created_at']))
		return row

	def list_notes(self, scope: str = '', kind: str = '', limit: int = 50) -> list[dict]:
		sql = 'SELECT * FROM agent_notes WHERE 1=1'
		params: list = []
		if scope:
			sql += ' AND scope = ?'
			params.append(str(scope))
		if kind:
			sql += ' AND kind = ?'
			params.append(str(kind))
		sql += ' ORDER BY created_at DESC LIMIT ?'
		params.append(int(limit))
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(sql, params).fetchall()]

	def search(self, query: str, limit: int = 20) -> list[dict]:
		q = str(query or '').strip()
		if not q:
			return self.list_notes(limit=limit)
		escaped = q[:200].replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
		with self._connect() as conn:
			rows = conn.execute(
				"SELECT * FROM agent_notes WHERE text LIKE ? ESCAPE '\\' ORDER BY created_at DESC LIMIT ?",
				(f'%{escaped}%', int(limit))).fetchall()
		return [dict(r) for r in rows]

	def delete(self, note_id: str) -> bool:
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM agent_notes WHERE id = ?', (str(note_id),))
			return cur.rowcount > 0
