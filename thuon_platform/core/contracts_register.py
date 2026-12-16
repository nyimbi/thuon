# core/contracts_register.py
"""Contracts register store: obligations with end dates + notice windows.

Distinct from subscription_radar (consumer subscriptions harvested
from email): this is the register of contracts you are party to —
counterparty, value, term, and the notice deadline by which notice
must be given to avoid auto-renewal. Radar surfaces expired,
notice-due and expiring contracts.
Dual-backend: embedded PG (contracts schema), SQLite explicit.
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
KINDS = ('service', 'employment', 'lease', 'nda', 'supply', 'other')
STATUSES = ('active', 'ended', 'terminated')


def _day(value: str, field: str) -> str:
	value = str(value or '')[:10]
	try:
		_dt.date.fromisoformat(value)
	except ValueError as exc:
		raise ValueError(f'{field} must be YYYY-MM-DD, got {value!r}') from exc
	return value


class ContractsRegisterStore(PgDualMixin):
	_pg_schema = 'contracts'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'contracts.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS contracts (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, counterparty TEXT NOT NULL DEFAULT \'\', '
					"kind TEXT NOT NULL DEFAULT 'other', "
					'value_amount DOUBLE PRECISION, currency TEXT NOT NULL DEFAULT \'\', '
					"start_date TEXT NOT NULL DEFAULT '', end_date TEXT NOT NULL DEFAULT '', "
					"notice_days INTEGER NOT NULL DEFAULT 30, "
					"status TEXT NOT NULL DEFAULT 'active', "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				conn.commit()
			self._import_legacy_tables(['contracts'], 'contracts', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS contracts (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, counterparty TEXT NOT NULL DEFAULT '', "
					"kind TEXT NOT NULL DEFAULT 'other', "
					"value_amount REAL, currency TEXT NOT NULL DEFAULT '', "
					"start_date TEXT NOT NULL DEFAULT '', end_date TEXT NOT NULL DEFAULT '', "
					"notice_days INTEGER NOT NULL DEFAULT 30, "
					"status TEXT NOT NULL DEFAULT 'active', "
					"notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL)")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_contract(self, name: str, counterparty: str = '', kind: str = 'other',
					 value_amount: float | None = None, currency: str = '',
					 start_date: str = '', end_date: str = '',
					 notice_days: int = 30, notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('contract name must be non-empty')
		kind = str(kind or 'other').strip().lower()
		if kind not in KINDS:
			raise ValueError(f'kind must be one of {KINDS}')
		if value_amount is not None and float(value_amount) < 0:
			raise ValueError('value_amount must be >= 0')
		if int(notice_days) < 0:
			raise ValueError('notice_days must be >= 0')
		start = _day(start_date, 'start_date') if start_date else ''
		end = _day(end_date, 'end_date') if end_date else ''
		if start and end and end < start:
			raise ValueError('end_date must not be before start_date')
		cid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO contracts (id, name, counterparty, kind, value_amount, '
				'currency, start_date, end_date, notice_days, status, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO contracts (id, name, counterparty, kind, value_amount, '
				'currency, start_date, end_date, notice_days, status, notes, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(cid, name[:200], str(counterparty or '')[:200], kind,
				 None if value_amount is None else float(value_amount),
				 str(currency or '')[:10].upper(), start, end,
				 int(notice_days), 'active', str(notes or '')[:1000],
				 time.time()))
		return self._require(cid)

	def _require(self, contract_id: str) -> dict:
		rows = self._query(f'SELECT * FROM contracts WHERE id = {self._ph()}',
						   f'SELECT * FROM contracts WHERE id = {self._ph()}',
						   (str(contract_id or ''),))
		if not rows:
			raise ValueError(f'unknown contract_id: {contract_id}')
		return rows[0]

	def list_contracts(self, status: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM contracts ORDER BY end_date, created_at',
						   'SELECT * FROM contracts ORDER BY end_date, created_at', ())
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		return rows

	def set_status(self, contract_id: str, status: str) -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		row = self._require(contract_id)
		with _LOCK:
			self._modify('UPDATE contracts SET status = ? WHERE id = ?',
						 'UPDATE contracts SET status = %s WHERE id = %s',
						 (status, str(contract_id)))
		return {**row, 'status': status}

	def radar(self, days: int = 90) -> dict:
		today = _dt.date.today()
		end = today + _dt.timedelta(days=max(0, int(days)))
		expired, notice_due, expiring = [], [], []
		for r in self.list_contracts(status='active'):
			if not r.get('end_date'):
				continue
			try:
				end_date = _dt.date.fromisoformat(str(r['end_date'])[:10])
			except ValueError:
				continue
			notice_by = end_date - _dt.timedelta(days=int(r.get('notice_days') or 0))
			item = {**r, 'days_until_end': (end_date - today).days,
					'notice_by': notice_by.isoformat(),
					'notice_days_until': (notice_by - today).days}
			if end_date < today:
				expired.append(item)
			elif notice_by < today:
				notice_due.append(item)  # already inside the notice window
			elif notice_by <= end:
				notice_due.append(item)
			if today <= end_date <= end:
				expiring.append(item)
		expired.sort(key=lambda r: r['days_until_end'])
		notice_due.sort(key=lambda r: r['notice_days_until'])
		expiring.sort(key=lambda r: r['days_until_end'])
		return {'days': int(days), 'expired': expired, 'notice_due': notice_due,
				'expiring': expiring, 'expired_count': len(expired),
				'notice_due_count': len(notice_due),
				'expiring_count': len(expiring)}
