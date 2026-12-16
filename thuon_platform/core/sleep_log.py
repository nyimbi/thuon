# core/sleep_log.py
"""Sleep log store: nightly entries with duration + quality.

Duration is given directly or computed from bedtime/wake datetimes
(wake earlier than bedtime rolls to the next day). Summary stats
report averages and sleep debt against a target over a window.
Dual-backend: embedded PG (sleep schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()


def _parse_dt(value: str) -> _dt.datetime | None:
	value = str(value or '').strip()
	if not value:
		return None
	try:
		return _dt.datetime.fromisoformat(value)
	except ValueError as exc:
		raise ValueError(
			f'datetime must be ISO format, got {value!r}') from exc


class SleepLogStore(PgDualMixin):
	_pg_schema = 'sleep'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'sleep_log.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS entries (id TEXT PRIMARY KEY, '
					'sleep_date TEXT NOT NULL, bedtime_at TEXT NOT NULL DEFAULT \'\', '
					'wake_at TEXT NOT NULL DEFAULT \'\', '
					'duration_hours DOUBLE PRECISION, quality INTEGER, '
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				conn.commit()
			self._import_legacy_tables(['entries'], 'entries', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS entries (id TEXT PRIMARY KEY, '
					"sleep_date TEXT NOT NULL, bedtime_at TEXT NOT NULL DEFAULT '', "
					"wake_at TEXT NOT NULL DEFAULT '', "
					'duration_hours REAL, quality INTEGER, '
					"notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL)")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def log_sleep(self, sleep_date: str = '', bedtime: str = '', wake: str = '',
				  hours: float | None = None, quality: int | None = None,
				  notes: str = '') -> dict:
		bed_dt = _parse_dt(bedtime)
		wake_dt = _parse_dt(wake)
		if hours is None and bed_dt is not None and wake_dt is not None:
			end = wake_dt
			if end <= bed_dt:
				end = end + _dt.timedelta(days=1)
			hours = round((end - bed_dt).total_seconds() / 3600.0, 2)
		if hours is not None and not (0 < float(hours) <= 24):
			raise ValueError('hours must be in (0, 24]')
		if quality is not None and not (1 <= int(quality) <= 5):
			raise ValueError('quality must be between 1 and 5')
		when = str(sleep_date or '')[:10]
		if when:
			try:
				_dt.date.fromisoformat(when)
			except ValueError as exc:
				raise ValueError(
					f'sleep_date must be YYYY-MM-DD, got {sleep_date!r}') from exc
		else:
			when = (wake_dt.date() if wake_dt else _dt.date.today()).isoformat()
		eid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO entries (id, sleep_date, bedtime_at, wake_at, '
				'duration_hours, quality, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO entries (id, sleep_date, bedtime_at, wake_at, '
				'duration_hours, quality, notes, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s)',
				(eid, when, bed_dt.isoformat() if bed_dt else '',
				 wake_dt.isoformat() if wake_dt else '',
				 None if hours is None else float(hours),
				 None if quality is None else int(quality),
				 str(notes or '')[:1000], time.time()))
		return self._require(eid)

	def _require(self, entry_id: str) -> dict:
		rows = self._query(f'SELECT * FROM entries WHERE id = {self._ph()}',
						   f'SELECT * FROM entries WHERE id = {self._ph()}',
						   (str(entry_id or ''),))
		if not rows:
			raise ValueError(f'unknown entry_id: {entry_id}')
		return rows[0]

	def entries(self, days: int = 7) -> list[dict]:
		since = (_dt.date.today()
				 - _dt.timedelta(days=max(0, int(days)) - 1)).isoformat()
		rows = self._query(
			f'SELECT * FROM entries WHERE sleep_date >= {self._ph()} '
			'ORDER BY sleep_date DESC, created_at DESC',
			'SELECT * FROM entries WHERE sleep_date >= %s '
			'ORDER BY sleep_date DESC, created_at DESC',
			(since,))
		return rows

	def delete_entry(self, entry_id: str) -> bool:
		with _LOCK:
			n = self._modify('DELETE FROM entries WHERE id = ?',
							 'DELETE FROM entries WHERE id = %s',
							 (str(entry_id),))
		return n > 0

	def summary(self, days: int = 7, target_hours: float = 8.0) -> dict:
		rows = self.entries(days=days)
		with_hours = [float(r['duration_hours']) for r in rows
					  if r.get('duration_hours') is not None]
		qualities = [int(r['quality']) for r in rows
					 if r.get('quality') is not None]
		target = float(target_hours)
		total = round(sum(with_hours), 2)
		return {
			'days': int(days), 'target_hours': target,
			'nights_logged': len(rows), 'nights_with_hours': len(with_hours),
			'total_hours': total,
			'avg_hours': round(total / len(with_hours), 2) if with_hours else None,
			'min_hours': min(with_hours) if with_hours else None,
			'max_hours': max(with_hours) if with_hours else None,
			'avg_quality': (round(sum(qualities) / len(qualities), 2)
							if qualities else None),
			'short_nights': sum(1 for h in with_hours if h < 6.0),
			'sleep_debt_hours': round(
				max(0.0, target * len(with_hours) - total), 2),
		}
