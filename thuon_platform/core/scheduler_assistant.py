# core/scheduler_assistant.py
"""Scheduler assistant: propose meeting times across calendars.

Busy time comes from the shared CalendarStore (timed events block
their start hour; all-day events block the day) plus manually
recorded external blocks in this store (a partner's availability,
travel). Slot search is deterministic: 30-minute grid over the
window, free-slot filter, then *timezone fairness* ranking — each
participant's local hours outside 08:00–20:00 add penalty, so the
default winner is the slot nobody has to join at 3am. Participants
are (name, UTC offset) pairs, e.g. ``Ama:+03:00,Kofi:-05:00``.
Dual-backend for extra busy blocks: embedded PG (scheduling
schema), SQLite explicit. Slot math itself is pure.
"""

from __future__ import annotations

import datetime as _dt
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
_GRID_MIN = 30


def parse_dt(value: str, field: str = 'datetime') -> _dt.datetime:
	text = str(value or '').strip().replace('Z', '+00:00')
	try:
		dt = _dt.datetime.fromisoformat(text)
	except ValueError:
		raise ValueError(f'invalid {field} (want ISO 8601): {value!r}') from None
	if dt.tzinfo is None:
		dt = dt.replace(tzinfo=_dt.timezone.utc)
	return dt.astimezone(_dt.timezone.utc)


def parse_participants(text: str) -> list[dict]:
	"""Parse 'Ama:+03:00,Kofi:-05:00' → [{name, offset_minutes}]."""
	out = []
	for part in str(text or '').split(','):
		part = part.strip()
		if not part:
			continue
		m = re.match(r'^(.+):([+-])(\d{1,2})(?::?(\d{2}))?$', part)
		if not m:
			raise ValueError(f'participant wants Name:+HH:MM form: {part!r}')
		sign = 1 if m.group(2) == '+' else -1
		offset = sign * (int(m.group(3)) * 60 + int(m.group(4) or 0))
		out.append({'name': m.group(1).strip(), 'offset_minutes': offset})
	return out


def _penalty_for(local_start: _dt.datetime, duration_min: int) -> float:
	"""Hours of the slot falling outside 08:00–20:00 local."""
	start_h = local_start.hour + local_start.minute / 60.0
	end_h = start_h + duration_min / 60.0
	# Penalty = slot hours outside the 08:00–20:00 local window
	# (post-midnight spill counts fully as outside).
	inside = max(0.0, min(end_h, 20.0) - max(start_h, 8.0)) if start_h < 24 else 0.0
	return round(duration_min / 60.0 - inside, 3)


def find_slots(busy: list[tuple[_dt.datetime, _dt.datetime]],
			   participants: list[dict], start_date: str, days: int,
			   duration_minutes: int, limit: int = 5,
			   include_weekends: bool = False) -> list[dict]:
	day0 = _dt.date.fromisoformat(str(start_date)[:10])
	duration = max(5, int(duration_minutes or 30))
	results = []
	for offset in range(max(1, int(days))):
		day = day0 + _dt.timedelta(days=offset)
		if not include_weekends and day.weekday() >= 5:
			continue
		cursor = _dt.datetime(day.year, day.month, day.day,
							  tzinfo=_dt.timezone.utc)
		day_end = cursor + _dt.timedelta(days=1)
		while cursor + _dt.timedelta(minutes=duration) <= day_end:
			end = cursor + _dt.timedelta(minutes=duration)
			if any(cursor < b_end and end > b_start for b_start, b_end in busy):
				cursor += _dt.timedelta(minutes=_GRID_MIN)
				continue
			penalty = 0.0
			local_times = {}
			for p in participants:
				local = cursor + _dt.timedelta(minutes=int(p['offset_minutes']))
				penalty += _penalty_for(local, duration)
				local_times[p['name']] = local.strftime('%Y-%m-%d %H:%M')
			results.append({'start_utc': cursor.isoformat(),
							'end_utc': end.isoformat(),
							'fairness_penalty': round(penalty, 3),
							'local_times': local_times})
			cursor += _dt.timedelta(minutes=_GRID_MIN)
	results.sort(key=lambda s: (s['fairness_penalty'], s['start_utc']))
	return results[:int(limit)]


class SchedulerAssistantStore(PgDualMixin):
	_pg_schema = 'scheduling'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'scheduling.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS extra_busy (id TEXT PRIMARY KEY, '
					"label TEXT NOT NULL DEFAULT '', start_at TEXT NOT NULL, "
					'end_at TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['extra_busy'], 'extra_busy', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS extra_busy (id TEXT PRIMARY KEY, '
					"label TEXT NOT NULL DEFAULT '', start_at TEXT NOT NULL, "
					'end_at TEXT NOT NULL, created_at REAL NOT NULL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def add_busy(self, start_at: str, end_at: str, label: str = '') -> dict:
		start = parse_dt(start_at, 'start_at')
		end = parse_dt(end_at, 'end_at')
		if end <= start:
			raise ValueError('end_at must be after start_at')
		bid = uuid.uuid4().hex[:12]
		row = {'id': bid, 'label': str(label or '')[:200],
			   'start_at': start.isoformat(), 'end_at': end.isoformat(),
			   'created_at': time.time()}
		sql = ('INSERT INTO extra_busy (id, label, start_at, end_at, created_at) '
			   'VALUES (%s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO extra_busy (id, label, start_at, end_at, created_at) '
			   'VALUES (?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def busy_blocks(self) -> list[tuple[_dt.datetime, _dt.datetime]]:
		rows = self._query('SELECT * FROM extra_busy', 'SELECT * FROM extra_busy')
		return [(parse_dt(str(r['start_at'])), parse_dt(str(r['end_at'])))
				for r in rows]

	def list_busy(self) -> list[dict]:
		return self._query('SELECT * FROM extra_busy ORDER BY start_at',
						   'SELECT * FROM extra_busy ORDER BY start_at')
