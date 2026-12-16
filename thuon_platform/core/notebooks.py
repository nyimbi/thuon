# core/notebooks.py
"""Notebook membership store: named source collections.

Replaces the notebooks.json sidecar (the last documented JSON
exception in the architecture plan) with a dual-mode store:
embedded PG (notebooks schema) when the CompanyProfile KB is in
PG cutover mode, SQLite otherwise. CompanyProfile still mirrors
to notebooks.json on save so the plain-file inspectability Thuon
values is preserved.

The store exposes whole-map load/save to match CompanyProfile's
existing dict-based API exactly.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()


class NotebookStore(PgDualMixin):
	_pg_schema = 'notebooks'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None and not self._pg:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'notebooks.db'
		self.db_path = Path(db_path) if db_path is not None else None
		if self.db_path is not None:
			self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS memberships (name TEXT PRIMARY KEY, '
					"sources TEXT NOT NULL DEFAULT '[]', description TEXT NOT NULL DEFAULT '', "
					"created TEXT NOT NULL DEFAULT '')")
				conn.commit()
		elif self.db_path is not None:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS memberships (name TEXT PRIMARY KEY, '
					"sources TEXT NOT NULL DEFAULT '[]', description TEXT NOT NULL DEFAULT '', "
					"created TEXT NOT NULL DEFAULT '')")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def load_all(self) -> dict:
		rows = self._query('SELECT * FROM memberships ORDER BY name',
						   'SELECT * FROM memberships ORDER BY name')
		out = {}
		for r in rows:
			try:
				sources = json.loads(str(r.get('sources') or '[]'))
			except (TypeError, ValueError):
				sources = []
			out[str(r['name'])] = {
				'sources': [str(s) for s in sources] if isinstance(sources, list) else [],
				'description': str(r.get('description') or ''),
				'created': str(r.get('created') or '')}
		return out

	def save_all(self, notebooks: dict) -> None:
		rows = []
		for name, nb in (notebooks or {}).items():
			nb = nb or {}
			rows.append((str(name), json.dumps(list(nb.get('sources') or [])),
						 str(nb.get('description') or ''),
						 str(nb.get('created') or '')))
		with _LOCK:
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute('DELETE FROM memberships')
					cur.executemany(
						'INSERT INTO memberships (name, sources, description, created) '
						'VALUES (%s, %s, %s, %s)', rows)
					conn.commit()
			else:
				with self._connect() as conn:
					conn.execute('DELETE FROM memberships')
					conn.executemany(
						'INSERT INTO memberships (name, sources, description, created) '
						'VALUES (?, ?, ?, ?)', rows)

	def import_legacy_json(self, path: Path) -> int:
		"""One-time import from notebooks.json when the table is empty."""
		if self.load_all():
			return 0
		try:
			data = json.loads(Path(path).read_text(encoding='utf-8'))
		except Exception:
			return 0
		if not isinstance(data, dict) or not data:
			return 0
		self.save_all(data)
		return len(data)
