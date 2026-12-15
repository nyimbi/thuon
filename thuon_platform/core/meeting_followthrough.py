# core/meeting_followthrough.py
"""Meeting follow-through store: meetings, owned actions, nudges.

Action items extracted from meetings (by hand, by meeting_notes_
extractor, or chat) get an owner and a due date; overdue open
actions surface in the radar and in situation_picture. Nudges are
*composed* here (deterministic text) and recorded when generated —
sending them is the messaging caps' job via chat/pipeline dispatch,
so this store never spams anyone itself.
Dual-backend: embedded PG (followthrough schema), SQLite explicit.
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
STATUSES = ('open', 'done', 'dropped')


def parse_day(value: str, field: str = 'date') -> _dt.date | None:
	day = str(value or '').strip()[:10]
	if not day:
		return None
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


def compose_nudge(action: dict, today: _dt.date | None = None) -> str:
	today = today or _dt.date.today()
	due = parse_day(str(action.get('due_date') or ''))
	owner = str(action.get('owner') or '').strip()
	who = f'Hi {owner} — ' if owner else 'Hi — '
	base = (f"{who}following up on \"{action.get('text') or ''}\" "
			f"from {action.get('meeting_title') or 'our meeting'}")
	if due is None:
		return base + '. Could you confirm timing?'
	if due < today:
		return base + f' (was due {due.isoformat()}, {abs((due - today).days)}d ago). Status?'
	if due == today:
		return base + f' (due today {due.isoformat()}). Quick update?'
	return base + f' (due {due.isoformat()}). On track?'


class MeetingFollowthroughStore(PgDualMixin):
	_pg_schema = 'followthrough'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'followthrough.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS meetings (id TEXT PRIMARY KEY, '
					"title TEXT NOT NULL, meeting_date TEXT NOT NULL DEFAULT '', "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS actions (id TEXT PRIMARY KEY, '
					'meeting_id TEXT NOT NULL DEFAULT \'\', text TEXT NOT NULL, '
					"owner TEXT NOT NULL DEFAULT '', due_date TEXT NOT NULL DEFAULT '', "
					"status TEXT NOT NULL DEFAULT 'open', "
					'reminded_count INTEGER NOT NULL DEFAULT 0, '
					'last_reminded_at DOUBLE PRECISION, '
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_ft_actions_due '
							'ON actions(status, due_date)')
				conn.commit()
			self._import_legacy_tables(['meetings', 'actions'], 'meetings', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS meetings (
						id TEXT PRIMARY KEY, title TEXT NOT NULL,
						meeting_date TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS actions (
						id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL DEFAULT '',
						text TEXT NOT NULL, owner TEXT NOT NULL DEFAULT '',
						due_date TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open',
						reminded_count INTEGER NOT NULL DEFAULT 0,
						last_reminded_at REAL, created_at REAL NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_ft_actions_due ON actions(status, due_date);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	# -- meetings ---------------------------------------------------------
	def add_meeting(self, title: str, meeting_date: str = '', notes: str = '') -> dict:
		title = str(title or '').strip()
		if not title:
			raise ValueError('meeting title must be non-empty')
		day = parse_day(meeting_date, 'meeting_date')
		mid = uuid.uuid4().hex[:12]
		row = {'id': mid, 'title': title[:300],
			   'meeting_date': day.isoformat() if day else '',
			   'notes': str(notes or '')[:4000], 'created_at': time.time()}
		sql = ('INSERT INTO meetings (id, title, meeting_date, notes, created_at) '
			   'VALUES (%s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO meetings (id, title, meeting_date, notes, created_at) '
			   'VALUES (?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def meetings(self, limit: int = 50) -> list[dict]:
		return self._query(
			f'SELECT * FROM meetings ORDER BY meeting_date DESC, created_at DESC '
			f'LIMIT {self._ph()}',
			f'SELECT * FROM meetings ORDER BY meeting_date DESC, created_at DESC '
			f'LIMIT {self._ph()}',
			(int(limit),))

	def _meeting_title(self, meeting_id: str, titles: dict[str, str]) -> str:
		return titles.get(str(meeting_id or ''), '')

	# -- actions ------------------------------------------------------------
	def add_action(self, text: str, meeting_id: str = '', meeting_title: str = '',
				   owner: str = '', due_date: str = '', notes: str = '') -> dict:
		text = str(text or '').strip()
		if not text:
			raise ValueError('action text must be non-empty')
		mid = str(meeting_id or '')
		title = str(meeting_title or '')
		if title and not mid:
			rows = self._query(
				f'SELECT * FROM meetings WHERE lower(title) = lower({self._ph()})',
				f'SELECT * FROM meetings WHERE lower(title) = lower({self._ph()})',
				(title,))
			if not rows:
				m = self.add_meeting(title)
				mid, title = m['id'], m['title']
			else:
				mid, title = str(rows[0]['id']), str(rows[0]['title'])
		due = parse_day(due_date, 'due_date')
		aid = uuid.uuid4().hex[:12]
		row = {'id': aid, 'meeting_id': mid, 'text': text[:1000],
			   'owner': str(owner or '')[:200],
			   'due_date': due.isoformat() if due else '',
			   'status': 'open', 'reminded_count': 0,
			   'last_reminded_at': None, 'created_at': time.time()}
		sql = ('INSERT INTO actions (id, meeting_id, text, owner, due_date, status, '
			   'reminded_count, last_reminded_at, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO actions (id, meeting_id, text, owner, due_date, status, '
			   'reminded_count, last_reminded_at, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'meeting_title': title}

	def actions(self, status: str = 'open', owner: str = '',
				today: _dt.date | None = None) -> list[dict]:
		today = today or _dt.date.today()
		rows = self._query('SELECT * FROM actions ORDER BY due_date, created_at',
						   'SELECT * FROM actions ORDER BY due_date, created_at')
		titles = {str(m['id']): str(m['title']) for m in self.meetings(limit=10000)}
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == str(status).lower()]
		if owner:
			rows = [r for r in rows
					if str(owner).lower() in str(r.get('owner') or '').lower()]
		for r in rows:
			r['meeting_title'] = self._meeting_title(str(r.get('meeting_id') or ''), titles)
			due = parse_day(str(r.get('due_date') or ''))
			r['days_until'] = (due - today).days if due else None
			r['overdue'] = bool(due and due < today and r.get('status') == 'open')
		return rows

	def set_status(self, action_id: str, status: str) -> bool:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		with _LOCK:
			n = self._modify('UPDATE actions SET status = ? WHERE id = ?',
							 'UPDATE actions SET status = %s WHERE id = %s',
							 (status, str(action_id)))
		return n > 0

	def record_nudge(self, action_id: str) -> dict:
		rows = self._query(f'SELECT * FROM actions WHERE id = {self._ph()}',
						   f'SELECT * FROM actions WHERE id = {self._ph()}',
						   (str(action_id or ''),))
		if not rows:
			raise ValueError(f'unknown action_id: {action_id}')
		row = dict(rows[0])
		count = int(row.get('reminded_count') or 0) + 1
		now = time.time()
		with _LOCK:
			self._modify(
				'UPDATE actions SET reminded_count = ?, last_reminded_at = ? WHERE id = ?',
				'UPDATE actions SET reminded_count = %s, last_reminded_at = %s WHERE id = %s',
				(count, now, str(action_id)))
		titles = {str(m['id']): str(m['title']) for m in self.meetings(limit=10000)}
		row['meeting_title'] = self._meeting_title(str(row.get('meeting_id') or ''), titles)
		row.update({'reminded_count': count, 'last_reminded_at': now})
		return {**row, 'nudge_text': compose_nudge(row)}

	def radar(self, days: int = 14, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		open_actions = self.actions(status='open', today=today)
		overdue = [a for a in open_actions if a['overdue']]
		due_soon = [a for a in open_actions
					if a['days_until'] is not None and 0 <= a['days_until'] <= int(days)]
		unowned = [a for a in open_actions if not str(a.get('owner') or '').strip()]
		return {'today': today.isoformat(), 'soon_days': int(days),
				'open_count': len(open_actions), 'overdue_count': len(overdue),
				'due_soon_count': len(due_soon), 'unowned_count': len(unowned),
				'overdue': overdue, 'due_soon': due_soon, 'unowned': unowned}
