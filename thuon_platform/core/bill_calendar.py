# core/bill_calendar.py
"""Bill calendar store: recurring bills, payments, due radar.

Distinct from the generic deadlines store: bills carry amounts,
recurrence (monthly/quarterly/annual/one-off), autopay flags and a
payment ledger. Occurrences anchor on the bill's due day
(day-of-month clamped to month length); paying advances from the
*schedule*, not the payment date, so a late payment doesn't drift
the anchor. Cash-flow totals only sum known amounts — missing
amounts are reported as `unknown_amount`, never estimated.
Dual-backend: embedded PG (bills schema), SQLite explicit.
"""

from __future__ import annotations

import calendar as _cal
import datetime as _dt
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
RECURRENCES = ('monthly', 'quarterly', 'annual', 'one_off')
_MONTHS = {'monthly': 1, 'quarterly': 3, 'annual': 12}


def parse_day(value: str, field: str = 'date') -> _dt.date | None:
	day = str(value or '').strip()[:10]
	if not day:
		return None
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


_MONTHS_BY_NAME = {m: i + 1 for i, m in enumerate(
	('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'))}
_DUE_MARKER_RE = re.compile(
	r'(?:payment\s+due|due\s+date|due\s+by|due\s+on|pay\s+by|please\s+pay\s+by|deadline)\s*[:\-]?\s*',
	re.I)
_ISO_RE = re.compile(r'\b(\d{4}-\d{2}-\d{2})\b')
_DMY_RE = re.compile(r'\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b')
_LONG_RE = re.compile(
	r'\b(\d{1,2})(?:st|nd|rd|th)?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{4})\b'
	r'|\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b',
	re.I)


def _parse_any_date(text: str) -> _dt.date | None:
	m = _ISO_RE.search(text)
	if m:
		try:
			return _dt.date.fromisoformat(m.group(1))
		except ValueError:
			pass
	m = _LONG_RE.search(text)
	if m:
		if m.group(1):
			day, mon, year = int(m.group(1)), _MONTHS_BY_NAME[m.group(2).lower()[:3]], int(m.group(3))
		else:
			mon, day, year = _MONTHS_BY_NAME[m.group(4).lower()[:3]], int(m.group(5)), int(m.group(6))
		try:
			return _dt.date(year, mon, day)
		except ValueError:
			return None
	m = _DMY_RE.search(text)
	if m:
		try:
			return _dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
		except ValueError:
			return None
	return None


def extract_due_date(text: str) -> _dt.date | None:
	"""Due date anchored near due-markers first, else first date in text."""
	blob = str(text or '')
	for m in _DUE_MARKER_RE.finditer(blob):
		day = _parse_any_date(blob[m.end():m.end() + 48])
		if day is not None:
			return day
	return _parse_any_date(blob)


def parse_bill_email(text: str) -> dict:
	"""Parse a bill email (headers + body) into bill fields.

	Amount reuses receipt_vault.extract_total (largest currency
	amount). Anything not found stays None/'' — callers must not
	invent a due date from a dateless email.
	"""
	import email.utils as _eu

	from core.receipt_vault import extract_total

	raw = str(text or '')
	head, _, body = raw.partition('\n\n')
	headers: dict[str, str] = {}
	for line in head.splitlines():
		if ':' in line and len(line.split(':', 1)[0]) < 40:
			k, v = line.split(':', 1)
			headers[k.strip().lower()] = v.strip()
	subject = headers.get('subject', '')
	sender = headers.get('from', '')
	name_hint = ''
	if sender:
		disp, addr = _eu.parseaddr(sender)
		name_hint = disp or (addr.split('@')[-1].split('.')[0] if '@' in addr else addr)
		name_hint = name_hint.strip().title()[:120]
	amount, currency = extract_total(f'{subject}\n{body}')
	return {'name_hint': name_hint, 'subject': subject[:300],
			'sender': sender[:300], 'amount': amount, 'currency': currency,
			'due_date': extract_due_date(f'{subject}\n{body}'),
			'body': body[:4000]}


def add_months(day: _dt.date, months: int) -> _dt.date:
	total = (day.year * 12 + (day.month - 1)) + int(months)
	year, month0 = divmod(total, 12)
	month = month0 + 1
	last = _cal.monthrange(year, month)[1]
	return _dt.date(year, month, min(day.day, last))


def next_occurrence(day_of_month: int, recurrence: str, today: _dt.date,
					anchor: _dt.date | None = None) -> _dt.date:
	"""Next due date on/after today for a recurring bill."""
	if anchor is not None and recurrence in _MONTHS:
		step = _MONTHS[recurrence]
		due = anchor
		while due < today:
			due = add_months(due, step)
		return due
	# Monthly anchored on day_of_month in the current month.
	dom = max(1, min(31, int(day_of_month or 1)))
	last = _cal.monthrange(today.year, today.month)[1]
	cand = _dt.date(today.year, today.month, min(dom, last))
	if recurrence == 'monthly':
		return cand if cand >= today else add_months(cand, 1)
	if recurrence == 'quarterly':
		for k in range(0, 13):
			d = add_months(cand, 3 * k)
			if d >= today:
				return d
		return cand
	if recurrence == 'annual':
		return cand if cand >= today else add_months(cand, 12)
	return cand


class BillCalendarStore(PgDualMixin):
	_pg_schema = 'bills'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'bills.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS bills (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, "
					'amount DOUBLE PRECISION, '
					"currency TEXT NOT NULL DEFAULT 'KES', category TEXT NOT NULL DEFAULT '', "
					'day_of_month INTEGER, '
					"recurrence TEXT NOT NULL DEFAULT 'monthly', "
					'autopay INTEGER NOT NULL DEFAULT 0, next_due TEXT NOT NULL, '
					"anchor_date TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS payments (id TEXT PRIMARY KEY, '
					'bill_id TEXT NOT NULL, paid_date TEXT NOT NULL, '
					'amount DOUBLE PRECISION, '
					"method TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_bills_due ON bills(next_due)')
				conn.commit()
			self._import_legacy_tables(['bills', 'payments'], 'bills', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS bills (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						name_key TEXT NOT NULL UNIQUE, amount REAL,
						currency TEXT NOT NULL DEFAULT 'KES', category TEXT NOT NULL DEFAULT '',
						day_of_month INTEGER, recurrence TEXT NOT NULL DEFAULT 'monthly',
						autopay INTEGER NOT NULL DEFAULT 0, next_due TEXT NOT NULL,
						anchor_date TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS payments (
						id TEXT PRIMARY KEY, bill_id TEXT NOT NULL,
						paid_date TEXT NOT NULL, amount REAL,
						method TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_bills_due ON bills(next_due);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def _by_key(self, key: str) -> dict | None:
		rows = self._query(f'SELECT * FROM bills WHERE name_key = {self._ph()}',
						   f'SELECT * FROM bills WHERE name_key = {self._ph()}',
						   (key,))
		return rows[0] if rows else None

	def _require(self, name: str) -> dict:
		row = self._by_key(str(name or '').strip().lower())
		if row is None:
			raise ValueError(f'unknown bill: {name}')
		return row

	def add_bill(self, name: str, amount=None, currency: str = 'KES',
				 category: str = '', day_of_month=None,
				 recurrence: str = 'monthly', autopay: bool = False,
				 next_due: str = '', notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('bill name must be non-empty')
		recurrence = str(recurrence or 'monthly').strip().lower()
		if recurrence not in RECURRENCES:
			raise ValueError(f'recurrence must be one of {RECURRENCES}')
		key = name.lower()
		if self._by_key(key) is not None:
			raise ValueError(f'bill already exists: {name}')
		amt = None
		if amount is not None and str(amount).strip() != '':
			try:
				amt = float(amount)
			except (ValueError, TypeError):
				raise ValueError('amount must be a number') from None
			if amt < 0:
				raise ValueError('amount must be >= 0')
		dom = None
		if day_of_month is not None and str(day_of_month).strip() != '':
			dom = max(1, min(31, int(float(day_of_month))))
		explicit = parse_day(next_due, 'next_due')
		today = _dt.date.today()
		if explicit is not None:
			due = explicit
			anchor = explicit
		elif recurrence == 'one_off':
			raise ValueError('one_off bills need an explicit next_due date')
		else:
			due = next_occurrence(dom or today.day, recurrence, today)
			anchor = due
		bid = uuid.uuid4().hex[:12]
		row = {'id': bid, 'name': name[:200], 'name_key': key, 'amount': amt,
			   'currency': str(currency or 'KES').strip().upper()[:10],
			   'category': str(category or '').strip().lower()[:60],
			   'day_of_month': dom, 'recurrence': recurrence,
			   'autopay': 1 if autopay else 0,
			   'next_due': due.isoformat(), 'anchor_date': anchor.isoformat(),
			   'notes': str(notes or '')[:1000], 'created_at': time.time()}
		sql = ('INSERT INTO bills (id, name, name_key, amount, currency, category, '
			   'day_of_month, recurrence, autopay, next_due, anchor_date, notes, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO bills (id, name, name_key, amount, currency, category, '
			   'day_of_month, recurrence, autopay, next_due, anchor_date, notes, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def bills(self, today: _dt.date | None = None) -> list[dict]:
		today = today or _dt.date.today()
		rows = self._query('SELECT * FROM bills ORDER BY next_due, name',
						   'SELECT * FROM bills ORDER BY next_due, name')
		for r in rows:
			due = parse_day(str(r.get('next_due') or ''))
			r['days_until'] = (due - today).days if due else None
			r['autopay'] = bool(r.get('autopay'))
		return rows

	def mark_paid(self, name: str, paid_date: str = '', amount=None,
				  method: str = '', notes: str = '') -> dict:
		bill = self._require(name)
		paid = parse_day(paid_date, 'paid_date') or _dt.date.today()
		amt = None
		if amount is not None and str(amount).strip() != '':
			try:
				amt = float(amount)
			except (ValueError, TypeError):
				raise ValueError('amount must be a number') from None
			if amt < 0:
				raise ValueError('amount must be >= 0')
		if amt is None:
			amt = bill.get('amount')
		pid = uuid.uuid4().hex[:12]
		payment = {'id': pid, 'bill_id': bill['id'],
				   'paid_date': paid.isoformat(), 'amount': amt,
				   'method': str(method or '')[:100],
				   'notes': str(notes or '')[:500], 'created_at': time.time()}
		sql = ('INSERT INTO payments (id, bill_id, paid_date, amount, method, notes, '
			   'created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO payments (id, bill_id, paid_date, amount, method, notes, '
			   'created_at) VALUES (?, ?, ?, ?, ?, ?, ?)')
		recurrence = str(bill.get('recurrence') or 'monthly')
		anchor = parse_day(str(bill.get('anchor_date') or bill.get('next_due') or ''))
		current_due = parse_day(str(bill['next_due']))
		if recurrence in _MONTHS and anchor is not None and current_due is not None:
			new_due = add_months(current_due, _MONTHS[recurrence])
		else:
			new_due = None  # one_off: schedule exhausted
		with _LOCK:
			self._modify(sql, sql, tuple(payment.values()))
			if new_due is not None:
				self._modify(
					'UPDATE bills SET next_due = ? WHERE id = ?',
					'UPDATE bills SET next_due = %s WHERE id = %s',
					(new_due.isoformat(), str(bill['id'])))
			else:
				self._modify(
					'DELETE FROM bills WHERE id = ?',
					'DELETE FROM bills WHERE id = %s',
					(str(bill['id']),))
		return {**payment, 'bill_name': bill['name'],
				'next_due': new_due.isoformat() if new_due else None}

	def payments(self, bill_name: str = '', limit: int = 50) -> list[dict]:
		ph = self._ph()
		if bill_name:
			bill = self._by_key(str(bill_name).strip().lower())
			# Paid one-off bills are deleted; history by name then has no
			# bill row — fall back to empty rather than erroring.
			if bill is None:
				return []
			return self._query(
				f'SELECT * FROM payments WHERE bill_id = {ph} '
				'ORDER BY paid_date DESC LIMIT ' + ph,
				f'SELECT * FROM payments WHERE bill_id = {ph} '
				'ORDER BY paid_date DESC LIMIT ' + ph,
				(str(bill['id']), int(limit)))
		return self._query(
			f'SELECT * FROM payments ORDER BY paid_date DESC LIMIT {ph}',
			f'SELECT * FROM payments ORDER BY paid_date DESC LIMIT {ph}',
			(int(limit),))

	def sync_reminder_deadlines(self, days: int = 7, deadline_store=None,
								today: _dt.date | None = None) -> dict:
		"""Create deadline reminders for bills due within `days` (incl. overdue).

		Deduped on (title, due_date) among open 'bill' deadlines, so
		re-syncing daily never spams duplicates. Returns created rows.
		"""
		if deadline_store is None:
			from core.deadlines import DeadlineStore

			deadline_store = DeadlineStore()
		today = today or _dt.date.today()
		existing = {
			(str(d.get('title') or ''), str(d.get('due_date') or '')[:10])
			for d in deadline_store.list_all(status='open', kind='bill')}
		created: list[dict] = []
		skipped = 0
		for bill in self.bills(today):
			days_until = bill.get('days_until')
			if days_until is None or days_until > int(days):
				continue
			title = f"Pay {bill['name']}"
			key = (title, str(bill['next_due'])[:10])
			if key in existing:
				skipped += 1
				continue
			amt = bill.get('amount')
			notes = (f"bill_id={bill['id']} amount={amt} "
					 f"{bill.get('currency') or ''}").strip()
			created.append(deadline_store.add(
				title, str(bill['next_due'])[:10], kind='bill', notes=notes))
			existing.add(key)
		return {'created': len(created), 'skipped_duplicates': skipped,
				'deadlines': created}

	def radar(self, days: int = 30, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		rows = self.bills(today)
		overdue = [b for b in rows if b['days_until'] is not None and b['days_until'] < 0]
		due_today = [b for b in rows if b['days_until'] == 0]
		soon = [b for b in rows if b['days_until'] is not None
				and 0 < b['days_until'] <= int(days)]
		window = [b for b in rows if b['days_until'] is not None
				  and b['days_until'] <= int(days)]
		known = [b for b in window if b.get('amount') is not None]
		return {'today': today.isoformat(), 'soon_days': int(days),
				'count': len(rows), 'overdue_count': len(overdue),
				'due_today_count': len(due_today), 'due_soon_count': len(soon),
				'overdue': overdue, 'due_today': due_today, 'due_soon': soon,
				'window_total_known': round(sum(float(b['amount']) for b in known), 2),
				'window_unknown_amount': [b['name'] for b in window
										  if b.get('amount') is None]}
