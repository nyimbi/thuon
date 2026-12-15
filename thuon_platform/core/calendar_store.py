"""
Calendar / important dates store.

Maintains business-critical dates: RFP deadlines, contract PoP end dates,
certification expirations, scheduled meetings, recurring reviews, milestones.

Events are typed so the UI can color-code and the scheduler can fire the right alerts.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from core.bundle import writable_data_dir as _wdd
_DB_PATH = _wdd() / 'calendar.db'

# Event types with display metadata
EVENT_TYPES: dict[str, dict[str, str]] = {
	'rfp_deadline':      {'label': 'RFP Deadline',       'color': '#f87171', 'icon': '⚑'},
	'contract_start':    {'label': 'Contract Start',      'color': '#34d399', 'icon': '▶'},
	'contract_end':      {'label': 'Contract End',        'color': '#fb923c', 'icon': '⏹'},
	'certification_exp': {'label': 'Certification Exp.',  'color': '#fbbf24', 'icon': '🏅'},
	'meeting':           {'label': 'Meeting',             'color': '#60a5fa', 'icon': '📅'},
	'review':            {'label': 'Review / Gate',       'color': '#a78bfa', 'icon': '🔍'},
	'milestone':         {'label': 'Milestone',           'color': '#3ecfcf', 'icon': '🎯'},
	'reminder':          {'label': 'Reminder',            'color': '#94a3b8', 'icon': '🔔'},
	'other':             {'label': 'Other',               'color': '#475569', 'icon': '📌'},
}

_DDL = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS events (
    id           TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    event_type   TEXT NOT NULL DEFAULT 'other',
    date         TEXT NOT NULL,              -- ISO YYYY-MM-DD
    time         TEXT,                       -- HH:MM or NULL
    end_date     TEXT,                       -- for multi-day events
    recurrence   TEXT,                       -- NULL | 'daily' | 'weekly' | 'monthly' | 'yearly'
    notes        TEXT DEFAULT '',
    ref_id       TEXT,                       -- link to rfp.id / contract.id / etc.
    ref_type     TEXT,                       -- 'rfp' | 'contract' | 'certification' | NULL
    alert_days   TEXT DEFAULT '7,1',         -- comma-sep days-before to alert
    alerted      TEXT DEFAULT '',            -- fired alerts: '7' legacy or '7@2026-01-05' per-occurrence
    exceptions   TEXT DEFAULT '[]',          -- JSON list of detached/deleted occurrence dates (recurring only)
    created_at   REAL NOT NULL,
    updated_at   REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS events_date ON events(date);
CREATE INDEX IF NOT EXISTS events_type ON events(event_type);
"""


from core.pg_runtime import PgDualMixin


class CalendarStore(PgDualMixin):
	def __init__(self, db_path: Path | None = None, pg_uri: str | None = None,
				 runtime=None) -> None:
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		self._path = Path(db_path) if db_path else _DB_PATH
		self._path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		self._db: Any = None
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				for stmt in (
					'CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, '
					'title TEXT NOT NULL, event_type TEXT NOT NULL DEFAULT \'other\', '
					'date TEXT NOT NULL, time TEXT, end_date TEXT, recurrence TEXT, '
					'notes TEXT, ref_id TEXT, ref_type TEXT, '
					'alert_days TEXT DEFAULT \'7,1\', alerted TEXT DEFAULT \'\', '
					'exceptions TEXT DEFAULT \'[]\', created_at DOUBLE PRECISION NOT NULL, '
					'updated_at DOUBLE PRECISION NOT NULL)',
					'CREATE INDEX IF NOT EXISTS events_date ON events(date)',
					'CREATE INDEX IF NOT EXISTS events_type ON events(event_type)',
				):
					cur.execute(stmt)
				conn.commit()
			self._import_legacy_tables(['events'], 'events', self._path)
		else:
			self._db   = self._open()
			self._migrate()

	def _query_persists(self, sqlite_sql: str, pg_sql: str, params=()) -> list[dict]:
		# Reads via the shared sqlite connection (legacy behaviour) or a
		# fresh PG connection. Write paths use _modify from the mixin.
		if self._pg:
			from typing import Any, cast

			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				cur.execute(cast(Any, pg_sql), params)
				return [dict(r) for r in cur.fetchall()]
		return [dict(r) for r in self._db.execute(sqlite_sql, params).fetchall()]

	def _query_one_persists(self, sqlite_sql: str, pg_sql: str, params=()) -> dict | None:
		rows = self._query_persists(sqlite_sql, pg_sql, params)
		return rows[0] if rows else None

	def _connect(self):
		# Mixin hook: SQLite mode uses the persistent connection.
		return self._db

	# ── CRUD ──────────────────────────────────────────────────────────────────

	def create(
		self,
		title: str,
		date: str,
		event_type: str = 'other',
		time: str | None = None,
		end_date: str | None = None,
		recurrence: str | None = None,
		notes: str = '',
		ref_id: str | None = None,
		ref_type: str | None = None,
		alert_days: str = '7,1',
	) -> dict[str, Any] | None:
		import uuid
		eid  = str(uuid.uuid4())
		now  = _now()
		if event_type not in EVENT_TYPES:
			event_type = 'other'
		if recurrence not in (None, '', 'daily', 'weekly', 'monthly', 'yearly'):
			recurrence = None
		with self._lock:
			self._modify(
				'INSERT INTO events (id,title,event_type,date,time,end_date,recurrence,notes,ref_id,ref_type,alert_days,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
				'INSERT INTO events (id,title,event_type,date,time,end_date,recurrence,notes,ref_id,ref_type,alert_days,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
				(eid, title, event_type, date, time, end_date, recurrence, notes, ref_id, ref_type, alert_days, now, now),
			)
		return self.get(eid)

	def _migrate(self) -> None:
		try:
			cols = {r[1] for r in self._db.execute("PRAGMA table_info(events)").fetchall()}
			if 'exceptions' not in cols:
				with self._lock:
					self._db.execute("ALTER TABLE events ADD COLUMN exceptions TEXT DEFAULT '[]'")
					self._db.commit()
		except Exception:
			pass

	def _exceptions(self, ev: dict[str, Any]) -> list[str]:
		import json as _json

		raw = ev.get('exceptions')
		if isinstance(raw, list):
			return [str(x) for x in raw]
		try:
			v = _json.loads(raw or '[]')
			return [str(x) for x in v] if isinstance(v, list) else []
		except Exception:
			return []

	def detach_occurrence(self, event_id: str, occ_date: str, **fields: Any) -> dict[str, Any] | None:
		"""Edit one occurrence of a recurring series without touching the rest.

		Editing the base date updates the series in place; editing any other
		occurrence creates a detached standalone event and records the
		occurrence date as an exception on the series.
		"""
		import json as _json

		base = self.get(event_id)
		if base is None:
			return None
		occ = str(occ_date or base['date'])[:10]
		if not base.get('recurrence') or occ == str(base['date'])[:10]:
			return self.update(event_id, **fields)
		merged = {k: base.get(k) for k in ('title', 'event_type', 'time', 'end_date', 'notes', 'ref_id', 'ref_type', 'alert_days')}
		merged.update({k: v for k, v in fields.items() if v is not None})
		merged['date'] = str(fields.get('date') or occ)[:10]
		created = self.create(
			title=merged.get('title') or base['title'],
			date=merged['date'],
			event_type=merged.get('event_type') or 'other',
			time=merged.get('time'),
			end_date=merged.get('end_date'),
			recurrence=None,
			notes=merged.get('notes') or '',
			ref_id=merged.get('ref_id'),
			ref_type=merged.get('ref_type'),
			alert_days=merged.get('alert_days') or '7,1',
		)
		if created is not None:
			exc = sorted({*self._exceptions(base), occ})
			self.update(event_id, exceptions=_json.dumps(exc))
		return created

	def delete_occurrence(self, event_id: str, occ_date: str) -> bool:
		"""Delete one occurrence: detach-delete for recurring, row-delete otherwise."""
		import json as _json

		base = self.get(event_id)
		if base is None:
			return False
		occ = str(occ_date or base['date'])[:10]
		if base.get('recurrence'):
			# Any single occurrence (including the first): exclude just it.
			exc = sorted({*self._exceptions(base), occ})
			self.update(event_id, exceptions=_json.dumps(exc))
			return True
		return self.delete(event_id)

	def get(self, event_id: str) -> dict[str, Any] | None:
		row = self._query_one_persists(
			'SELECT * FROM events WHERE id=?', 'SELECT * FROM events WHERE id=%s', (event_id,))
		return self._row(row) if row else None

	def update(self, event_id: str, **fields: Any) -> dict[str, Any] | None:
		allowed = {'title', 'event_type', 'date', 'time', 'end_date', 'recurrence', 'notes',
		           'ref_id', 'ref_type', 'alert_days', 'alerted', 'exceptions'}
		updates = {k: v for k, v in fields.items() if k in allowed}
		if not updates:
			return self.get(event_id)
		updates['updated_at'] = _now()
		ph = '%s' if self._pg else '?'
		cols = ', '.join(f'{k}={ph}' for k in updates)
		with self._lock:
			sql = f'UPDATE events SET {cols} WHERE id={ph}'
			self._modify(sql, sql, [*updates.values(), event_id])
		return self.get(event_id)

	def delete(self, event_id: str) -> bool:
		with self._lock:
			return self._modify(
				'DELETE FROM events WHERE id=?', 'DELETE FROM events WHERE id=%s',
				(event_id,)) > 0

	# ── queries ───────────────────────────────────────────────────────────────

	def _expand(self, rows: list[dict[str, Any]], start_iso: str, end_iso: str) -> list[dict[str, Any]]:
		"""Expand recurring events into occurrences inside [start_iso, end_iso]."""
		from datetime import date, timedelta

		def _d(s: str) -> date:
			return date.fromisoformat(str(s)[:10])

		try:
			start, end = _d(start_iso), _d(end_iso)
		except Exception:
			return rows
		out: list[dict[str, Any]] = []
		for row in rows:
			rec = row.get('recurrence')
			if not rec:
				if start_iso <= str(row.get('date') or '')[:10] <= end_iso:
					out.append(row)
				continue
			try:
				base = _d(row['date'])
			except Exception:
				continue
			if base > end:
				continue
			exceptions = set(row.get('exceptions') or [])
			import calendar as _cal

			def _occurrence(index: int) -> date:
				if rec == 'daily':
					return base + timedelta(days=index)
				if rec == 'weekly':
					return base + timedelta(days=7 * index)
				if rec == 'monthly':
					total = base.year * 12 + (base.month - 1) + index
					year, month0 = divmod(total, 12)
					month = month0 + 1
					return date(year, month, min(base.day, _cal.monthrange(year, month)[1]))
				year = base.year + index
				return date(year, base.month, min(base.day, _cal.monthrange(year, base.month)[1]))

			# Fast-forward to the requested window. Iterating from the series
			# base with a fixed guard makes an old daily series vanish from
			# today's calendar (found live with an 800-day-old series).
			if rec == 'daily':
				n = max(0, (start - base).days)
			elif rec == 'weekly':
				n = max(0, (start - base).days // 7)
			elif rec == 'monthly':
				n = max(0, (start.year - base.year) * 12 + start.month - base.month - 1)
			else:
				n = max(0, start.year - base.year - 1)
			while n > 0 and _occurrence(n - 1) >= start:
				n -= 1
			while _occurrence(n) < start:
				n += 1
			cur = _occurrence(n)
			guard = 0
			while cur <= end and guard < 400:
				guard += 1
				if cur >= start and cur.isoformat() not in exceptions:
					occ = dict(row)
					occ['date'] = cur.isoformat()
					occ['recurrence'] = rec
					occ['_base_date'] = base.isoformat()
					out.append(occ)
				n += 1
				if rec == 'daily':
					cur = base + timedelta(days=n)
				elif rec == 'weekly':
					cur = base + timedelta(days=7 * n)
				elif rec == 'monthly':
					# Anchored to the base day-of-month (Jan 31 -> Feb 28 -> Mar 31).
					import calendar as _cal

					total = (base.year * 12 + (base.month - 1)) + n
					year, month0 = divmod(total, 12)
					month = month0 + 1
					day = min(base.day, _cal.monthrange(year, month)[1])
					cur = date(year, month, day)
				elif rec == 'yearly':
					import calendar as _cal

					year = base.year + n
					day = min(base.day, _cal.monthrange(year, base.month)[1])
					cur = date(year, base.month, day)
				else:
					break
		out.sort(key=lambda r: (str(r.get('date') or ''), str(r.get('time') or '')))
		return out

	def upcoming(self, days: int = 30, event_type: str | None = None) -> list[dict[str, Any]]:
		from datetime import date, timedelta
		today  = date.today().isoformat()
		cutoff = (date.today() + timedelta(days=days)).isoformat()
		if event_type:
			rows = self._query_persists(
				'SELECT * FROM events WHERE date <= ? AND event_type=? ORDER BY date ASC',
				'SELECT * FROM events WHERE date <= %s AND event_type=%s ORDER BY date ASC',
				(cutoff, event_type))
		else:
			rows = self._query_persists(
				'SELECT * FROM events WHERE date <= ? ORDER BY date ASC',
				'SELECT * FROM events WHERE date <= %s ORDER BY date ASC',
				(cutoff,))
		return self._expand([self._row(r) for r in rows], today, cutoff)

	def for_month(self, year: int, month: int) -> list[dict[str, Any]]:
		import calendar as _cal

		last_day = _cal.monthrange(year, month)[1]
		start_iso = f'{year:04d}-{month:02d}-01'
		end_iso = f'{year:04d}-{month:02d}-{last_day:02d}'
		rows = self._query_persists(
			'SELECT * FROM events WHERE date <= ? ORDER BY date ASC, time ASC',
			'SELECT * FROM events WHERE date <= %s ORDER BY date ASC, time ASC',
			(end_iso,))
		return self._expand([self._row(r) for r in rows], start_iso, end_iso)

	def for_date(self, date_str: str) -> list[dict[str, Any]]:
		day = str(date_str or '')[:10]
		rows = self._query_persists(
			'SELECT * FROM events WHERE date <= ? ORDER BY time ASC',
			'SELECT * FROM events WHERE date <= %s ORDER BY time ASC',
			(day,))
		expanded = self._expand([self._row(r) for r in rows], day, day)
		return [e for e in expanded if str(e.get('date') or '')[:10] == day]

	def due_alerts(self) -> list[dict[str, Any]]:
		"""Return events whose alert_days threshold has been crossed but not yet fired.

		Recurring series are expanded first, so each occurrence alerts on
		its own schedule; fired state is tracked per occurrence as
		'threshold@YYYY-MM-DD' (legacy bare integers still honoured for
		non-recurring events).
		"""
		from datetime import date, timedelta

		today = date.today()
		horizon = today + timedelta(days=366)
		rows = self._query_persists(
			'SELECT * FROM events WHERE date <= ? ORDER BY date ASC',
			'SELECT * FROM events WHERE date <= %s ORDER BY date ASC',
			(horizon.isoformat(),))
		expanded = self._expand([self._row(r) for r in rows], today.isoformat(), horizon.isoformat())
		alerts: list[dict] = []
		for ev in expanded:
			days_until = (date.fromisoformat(ev['date']) - today).days
			thresholds = [int(d) for d in str(ev.get('alert_days') or '').split(',') if d.strip().isdigit()]
			raw_alerted = [a.strip() for a in str(ev.get('alerted') or '').split(',') if a.strip()]
			for threshold in thresholds:
				if days_until > threshold:
					continue
				if ev.get('recurrence'):
					key = f'{threshold}@{ev["date"]}'
					fired = key in raw_alerted
				else:
					fired = str(threshold) in raw_alerted
				if not fired:
					alerts.append({**ev, '_days_until': days_until, '_threshold': threshold})
		return alerts

	def mark_alerted(self, event_id: str, threshold: int, occ_date: str | None = None) -> None:
		ev = self.get(event_id)
		if not ev:
			return
		raw = [a.strip() for a in str(ev.get('alerted') or '').split(',') if a.strip()]
		key = f'{threshold}@{occ_date}' if (occ_date and ev.get('recurrence')) else str(threshold)
		if key not in raw:
			raw.append(key)
		self.update(event_id, alerted=','.join(sorted(set(raw))))

	def all(self, include_past: bool = False) -> list[dict[str, Any]]:
		from datetime import date
		if include_past:
			sql = 'SELECT * FROM events ORDER BY date ASC'
			rows = self._query_persists(sql, sql)
		else:
			rows = self._query_persists(
				'SELECT * FROM events WHERE date >= ? ORDER BY date ASC',
				'SELECT * FROM events WHERE date >= %s ORDER BY date ASC',
				(date.today().isoformat(),))
		return [self._row(r) for r in rows]

	def sync_rfp_deadlines(self) -> int:
		"""Pull deadlines from RFPTracker and upsert into calendar. Returns number added."""
		try:
			from core.rfp_tracker import get_rfp_tracker
		except ImportError:
			return 0

		tracker = get_rfp_tracker()
		added = 0
		for rfp in tracker.all():
			if not rfp.deadline:
				continue
			existing = self._query_one_persists(
				"SELECT id FROM events WHERE ref_id=? AND ref_type='rfp' AND event_type='rfp_deadline'",
				"SELECT id FROM events WHERE ref_id=%s AND ref_type='rfp' AND event_type='rfp_deadline'",
				(rfp.id,))
			if not existing:
				self.create(
					title=f'RFP Deadline: {rfp.title}',
					date=rfp.deadline[:10],
					event_type='rfp_deadline',
					ref_id=rfp.id,
					ref_type='rfp',
					notes=f'Issuer: {rfp.issuer}',
					alert_days='30,14,7,3,1',
				)
				added += 1
		return added

	# ── internals ─────────────────────────────────────────────────────────────

	def _open(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self._path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		conn.executescript(_DDL)
		conn.commit()
		return conn

	@staticmethod
	def _row(row) -> dict[str, Any]:
		d = dict(row)
		d['_type_meta'] = EVENT_TYPES.get(d.get('event_type', 'other'), EVENT_TYPES['other'])
		try:
			import json as _json

			v = _json.loads(d.get('exceptions') or '[]')
			d['exceptions'] = [str(x) for x in v] if isinstance(v, list) else []
		except Exception:
			d['exceptions'] = []
		return d


def _now() -> float:
	return time.time()


_store: CalendarStore | None = None
_cstore_lock = threading.Lock()


def get_calendar_store() -> CalendarStore:
	global _store
	if _store is None:
		with _cstore_lock:
			if _store is None:
				_store = CalendarStore()
	return _store
