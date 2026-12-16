# core/proactive_scan.py
"""Proactive scan store: read-only sweeps recorded as runs.

The sweep itself is read-only over other stores (fridge, bills,
follow-through, insurance, school, pets, home maintenance,
screenings, inbox); only the scan-run record is written here.
Each source is isolated: a failing source becomes a
`source_error` finding instead of aborting the sweep.
Dual-backend: embedded PG (proactive schema), SQLite explicit.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()


def run_sweep(sources: dict[str, Callable[[], list[dict]]]) -> list[dict]:
	findings: list[dict] = []
	for name, fn in (sources or {}).items():
		try:
			for f in fn() or []:
				findings.append({'kind': str(f.get('kind') or name),
								 'severity': str(f.get('severity') or 'info'),
								 'message': str(f.get('message') or ''),
								 'source': name})
		except Exception as exc:
			findings.append({'kind': 'source_error', 'severity': 'warning',
							 'message': f'{name}: {exc}', 'source': name})
	sev_rank = {'high': 0, 'warning': 1, 'info': 2}
	findings.sort(key=lambda f: (sev_rank.get(f['severity'], 3),
								 f['source'], f['message']))
	return findings


class ProactiveScanStore(PgDualMixin):
	_pg_schema = 'proactive'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'proactive.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS scan_runs (id TEXT PRIMARY KEY, '
					'findings_count INTEGER NOT NULL DEFAULT 0, '
					"findings TEXT NOT NULL DEFAULT '[]', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['scan_runs'], 'scan_runs', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS scan_runs (id TEXT PRIMARY KEY, '
					'findings_count INTEGER NOT NULL DEFAULT 0, '
					"findings TEXT NOT NULL DEFAULT '[]', created_at REAL NOT NULL)")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def record_run(self, findings: list[dict]) -> dict:
		clean: list[dict[str, Any]] = [
			{'kind': str(f.get('kind') or ''), 'severity': str(f.get('severity') or 'info'),
			 'message': str(f.get('message') or '')[:500],
			 'source': str(f.get('source') or '')}
			for f in findings or []]
		rid = uuid.uuid4().hex[:12]
		row = {'id': rid, 'findings_count': len(clean),
			   'findings': json.dumps(clean), 'created_at': time.time()}
		sql = ('INSERT INTO scan_runs (id, findings_count, findings, created_at) '
			   'VALUES (%s, %s, %s, %s)' if self._pg else
			   'INSERT INTO scan_runs (id, findings_count, findings, created_at) '
			   'VALUES (?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'findings': clean}

	def _decode(self, rows: list[dict]) -> list[dict]:
		for r in rows:
			try:
				r['findings'] = json.loads(str(r.get('findings') or '[]'))
			except (TypeError, ValueError):
				r['findings'] = []
		return rows

	def runs(self, limit: int = 20) -> list[dict]:
		rows = self._query(
			f'SELECT * FROM scan_runs ORDER BY created_at DESC LIMIT {self._ph()}',
			f'SELECT * FROM scan_runs ORDER BY created_at DESC LIMIT {self._ph()}',
			(int(limit),))
		return self._decode(rows)

	def latest(self) -> dict | None:
		rows = self.runs(limit=1)
		return rows[0] if rows else None
