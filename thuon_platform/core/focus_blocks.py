# core/focus_blocks.py
"""Focus blocks: calendar timeboxing from task estimates.

Planning is deterministic: tasks (by due date, then priority) are
split into block-sized chunks and placed into the earliest free
gaps inside the work window, skipping calendar-busy intervals,
never past a task's due date (unscheduled remainder is reported,
never silently dropped). Breaks between blocks are implicit gaps,
not stored blocks. Dual-backend: embedded PG (focus schema) for
the stored plan, SQLite explicit.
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
STATUSES = ('planned', 'done', 'skipped')


def parse_tasks(text: str) -> list[dict]:
	"""Parse 'Title|estimate_min|due_date|priority;…' task specs."""
	out = []
	for part in str(text or '').split(';'):
		part = part.strip()
		if not part:
			continue
		bits = [b.strip() for b in part.split('|')]
		title = bits[0]
		if not title:
			continue
		def _num(parts, idx, default):
			try:
				return float(parts[idx]) if len(parts) > idx and parts[idx] else default
			except ValueError:
				return default
		out.append({'title': title[:300],
					'estimate_minutes': max(1, int(_num(bits, 1, 25))),
					'due_date': bits[2][:10] if len(bits) > 2 else '',
					'priority': max(1, min(5, int(_num(bits, 3, 3)))),
					'task_id': bits[4][:60] if len(bits) > 4 else ''})
	return out


def _free_gaps(day: _dt.date, win_start: int, win_end: int,
			   busy: list[tuple[_dt.datetime, _dt.datetime]]) -> list[tuple[_dt.datetime, _dt.datetime]]:
	start = _dt.datetime(day.year, day.month, day.day, win_start,
						 tzinfo=_dt.timezone.utc)
	end = _dt.datetime(day.year, day.month, day.day, win_end,
					   tzinfo=_dt.timezone.utc)
	gaps = [(start, end)]
	for bs, be in sorted(busy):
		next_gaps = []
		for gs, ge in gaps:
			if be <= gs or bs >= ge:
				next_gaps.append((gs, ge))
				continue
			if bs > gs:
				next_gaps.append((gs, min(bs, ge)))
			if be < ge:
				next_gaps.append((max(be, gs), ge))
		gaps = [(s, e) for s, e in next_gaps if e > s]
	return gaps


def plan_blocks(tasks: list[dict], busy: list[tuple[_dt.datetime, _dt.datetime]],
				start_date: _dt.date, horizon_days: int = 7,
				block_minutes: int = 25, work_start: int = 9,
				work_end: int = 17) -> dict:
	ordered = sorted(tasks, key=lambda t: (t.get('due_date') or '9999-12-31',
											int(t.get('priority') or 3),
											str(t.get('title') or '')))
	# Remaining minutes per task, split into block chunks.
	plan: list[dict] = []
	unscheduled: list[dict] = []
	for task in ordered:
		remaining = int(task.get('estimate_minutes') or 25)
		chunks = []
		while remaining > 0:
			chunk = min(int(block_minutes), remaining)
			if chunk < 10 and chunks:
				chunks[-1] += chunk
				break
			chunks.append(chunk)
			remaining -= chunk
		task['_chunks'] = chunks
		task['_placed'] = 0

	for offset in range(max(1, int(horizon_days))):
		day = start_date + _dt.timedelta(days=offset)
		gaps = _free_gaps(day, int(work_start), int(work_end), busy)
		for task in ordered:
			due = str(task.get('due_date') or '')
			if due and day.isoformat() > due[:10]:
				continue
			while task['_placed'] < len(task['_chunks']):
				need = task['_chunks'][task['_placed']]
				placed = False
				for gi, (gs, ge) in enumerate(gaps):
					if (ge - gs).total_seconds() / 60.0 >= need:
						end = gs + _dt.timedelta(minutes=need)
						plan.append({'task_title': task['title'],
									 'task_id': task.get('task_id') or '',
									 'entry_date': day.isoformat(),
									 'start_at': gs.isoformat(),
									 'end_at': end.isoformat(),
									 'minutes': need})
						gaps[gi] = (end, ge)
						task['_placed'] += 1
						placed = True
						break
				if not placed:
					break
	for task in ordered:
		left = task['_chunks'][task['_placed']:]
		if left:
			unscheduled.append({'title': task['title'],
								'unplaced_minutes': sum(left),
								'due_date': task.get('due_date') or ''})
	return {'blocks': plan, 'unscheduled': unscheduled}


class FocusBlocksStore(PgDualMixin):
	_pg_schema = 'focus'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'focus.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS blocks (id TEXT PRIMARY KEY, '
					"task_title TEXT NOT NULL, task_id TEXT NOT NULL DEFAULT '', "
					'entry_date TEXT NOT NULL, start_at TEXT NOT NULL, '
					'end_at TEXT NOT NULL, minutes INTEGER NOT NULL, '
					"status TEXT NOT NULL DEFAULT 'planned', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['blocks'], 'blocks', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS blocks (id TEXT PRIMARY KEY, '
					"task_title TEXT NOT NULL, task_id TEXT NOT NULL DEFAULT '', "
					'entry_date TEXT NOT NULL, start_at TEXT NOT NULL, '
					'end_at TEXT NOT NULL, minutes INTEGER NOT NULL, '
					"status TEXT NOT NULL DEFAULT 'planned', created_at REAL NOT NULL)")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_blocks(self, blocks: list[dict]) -> list[dict]:
		out = []
		sql = ('INSERT INTO blocks (id, task_title, task_id, entry_date, start_at, '
			   'end_at, minutes, status, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO blocks (id, task_title, task_id, entry_date, start_at, '
			   'end_at, minutes, status, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			for b in blocks:
				bid = uuid.uuid4().hex[:12]
				row = {'id': bid, 'task_title': b['task_title'][:300],
					   'task_id': str(b.get('task_id') or '')[:60],
					   'entry_date': b['entry_date'], 'start_at': b['start_at'],
					   'end_at': b['end_at'], 'minutes': int(b['minutes']),
					   'status': 'planned', 'created_at': time.time()}
				self._modify(sql, sql, tuple(row.values()))
				out.append(row)
		return out

	def blocks_on(self, entry_date: str) -> list[dict]:
		return self._query(
			f'SELECT * FROM blocks WHERE entry_date = {self._ph()} ORDER BY start_at',
			f'SELECT * FROM blocks WHERE entry_date = {self._ph()} ORDER BY start_at',
			(str(entry_date or '')[:10],))

	def set_status(self, block_id: str, status: str) -> bool:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		with _LOCK:
			n = self._modify('UPDATE blocks SET status = ? WHERE id = ?',
							 'UPDATE blocks SET status = %s WHERE id = %s',
							 (status, str(block_id)))
		return n > 0

	def day_summary(self, entry_date: str) -> dict:
		rows = self.blocks_on(entry_date)
		done_min = sum(int(r['minutes']) for r in rows if r.get('status') == 'done')
		planned_min = sum(int(r['minutes']) for r in rows
						  if r.get('status') == 'planned')
		return {'date': str(entry_date)[:10], 'blocks': len(rows),
				'planned_minutes': planned_min, 'done_minutes': done_min,
				'skipped': sum(1 for r in rows if r.get('status') == 'skipped')}
