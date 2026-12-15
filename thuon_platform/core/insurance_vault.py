# core/insurance_vault.py
"""Insurance vault: policies, claims, renewal radar, premium summary.

Policy numbers are identifiers the user records for their own
vault — no credentials/password fields exist here by design.
Renewal radar uses stored `renewal_date` (None = no renewal on
file, reported as `unknown`, never guessed). Premium summary
annualizes by period (monthly×12, quarterly×4, annual×1).
Dual-backend: embedded PG (insurance schema), SQLite explicit.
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
KINDS = ('health', 'auto', 'home', 'life', 'travel', 'device', 'income', 'other')
PERIODS = {'monthly': 12, 'quarterly': 4, 'annual': 1, 'one_off': 1}
CLAIM_STATUSES = ('filed', 'approved', 'denied', 'paid', 'closed')


def parse_day(value: str) -> _dt.date | None:
	day = str(value or '').strip()[:10]
	if not day:
		return None
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


def annualized(premium, period: str) -> float | None:
	if premium is None:
		return None
	return round(float(premium) * PERIODS.get(str(period or 'annual'), 1), 2)


class InsuranceVaultStore(PgDualMixin):
	_pg_schema = 'insurance'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'insurance.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS policies (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, "
					"kind TEXT NOT NULL DEFAULT 'other', insurer TEXT NOT NULL DEFAULT '', "
					"policy_no TEXT NOT NULL DEFAULT '', premium DOUBLE PRECISION, "
					"premium_period TEXT NOT NULL DEFAULT 'annual', "
					"renewal_date TEXT NOT NULL DEFAULT '', "
					"coverage_notes TEXT NOT NULL DEFAULT '', "
					"document_path TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS claims (id TEXT PRIMARY KEY, '
					'policy_id TEXT NOT NULL, claim_date TEXT NOT NULL, '
					'amount DOUBLE PRECISION, '
					"status TEXT NOT NULL DEFAULT 'filed', "
					"description TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['policies', 'claims'], 'policies', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS policies (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						name_key TEXT NOT NULL UNIQUE, kind TEXT NOT NULL DEFAULT 'other',
						insurer TEXT NOT NULL DEFAULT '', policy_no TEXT NOT NULL DEFAULT '',
						premium REAL, premium_period TEXT NOT NULL DEFAULT 'annual',
						renewal_date TEXT NOT NULL DEFAULT '', coverage_notes TEXT NOT NULL DEFAULT '',
						document_path TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS claims (
						id TEXT PRIMARY KEY, policy_id TEXT NOT NULL,
						claim_date TEXT NOT NULL, amount REAL,
						status TEXT NOT NULL DEFAULT 'filed',
						description TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def _decorate(self, rows: list[dict], today: _dt.date) -> list[dict]:
		for r in rows:
			due = parse_day(str(r.get('renewal_date') or ''))
			r['days_until_renewal'] = (due - today).days if due else None
			r['annual_premium'] = annualized(r.get('premium'), str(r.get('premium_period') or 'annual'))
			r['lapsed'] = bool(due and due < today)
		return rows

	def add_policy(self, name: str, kind: str = 'other', insurer: str = '',
				   policy_no: str = '', premium=None, premium_period: str = 'annual',
				   renewal_date: str = '', coverage_notes: str = '',
				   document_path: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('policy name must be non-empty')
		kind = str(kind or 'other').strip().lower()
		if kind not in KINDS:
			raise ValueError(f'kind must be one of {KINDS}')
		period = str(premium_period or 'annual').strip().lower()
		if period not in PERIODS:
			raise ValueError(f'premium_period must be one of {sorted(PERIODS)}')
		prem = None
		if premium is not None and str(premium).strip() != '':
			try:
				prem = float(premium)
			except (ValueError, TypeError):
				raise ValueError('premium must be a number') from None
			if prem < 0:
				raise ValueError('premium must be >= 0')
		key = name.lower()
		if self._by_key(key) is not None:
			raise ValueError(f'policy already exists: {name}')
		due = parse_day(renewal_date)
		pid = uuid.uuid4().hex[:12]
		row = {'id': pid, 'name': name, 'name_key': key, 'kind': kind,
			   'insurer': str(insurer or '')[:200],
			   'policy_no': str(policy_no or '')[:100], 'premium': prem,
			   'premium_period': period,
			   'renewal_date': due.isoformat() if due else '',
			   'coverage_notes': str(coverage_notes or '')[:2000],
			   'document_path': str(document_path or '')[:1000],
			   'created_at': time.time()}
		sql = ('INSERT INTO policies (id, name, name_key, kind, insurer, policy_no, premium, '
			   'premium_period, renewal_date, coverage_notes, document_path, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO policies (id, name, name_key, kind, insurer, policy_no, premium, '
			   'premium_period, renewal_date, coverage_notes, document_path, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def _by_key(self, key: str) -> dict | None:
		rows = self._query(f'SELECT * FROM policies WHERE name_key = {self._ph()}',
						   f'SELECT * FROM policies WHERE name_key = {self._ph()}',
						   (key,))
		return rows[0] if rows else None

	def policies(self, kind: str = '', today: _dt.date | None = None) -> list[dict]:
		rows = self._query('SELECT * FROM policies ORDER BY renewal_date, name',
						   'SELECT * FROM policies ORDER BY renewal_date, name')
		if kind:
			rows = [r for r in rows if str(r.get('kind') or '') == str(kind).lower()]
		return self._decorate(rows, today or _dt.date.today())

	def log_claim(self, policy_name: str, claim_date: str = '', amount=None,
				  status: str = 'filed', description: str = '') -> dict:
		row = self._by_key(str(policy_name or '').strip().lower())
		if row is None:
			raise ValueError(f'unknown policy: {policy_name}')
		status = str(status or 'filed').strip().lower()
		if status not in CLAIM_STATUSES:
			raise ValueError(f'status must be one of {CLAIM_STATUSES}')
		amt = None
		if amount is not None and str(amount).strip() != '':
			try:
				amt = float(amount)
			except (ValueError, TypeError):
				raise ValueError('amount must be a number') from None
			if amt < 0:
				raise ValueError('amount must be >= 0')
		day = parse_day(claim_date) or _dt.date.today()
		cid = uuid.uuid4().hex[:12]
		claim = {'id': cid, 'policy_id': row['id'],
				 'claim_date': day.isoformat(), 'amount': amt,
				 'status': status, 'description': str(description or '')[:1000],
				 'created_at': time.time()}
		sql = ('INSERT INTO claims (id, policy_id, claim_date, amount, status, description, '
			   'created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO claims (id, policy_id, claim_date, amount, status, description, '
			   'created_at) VALUES (?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(claim.values()))
		return {**claim, 'policy_name': row['name']}

	def claims(self, policy_name: str = '', limit: int = 50) -> list[dict]:
		ph = self._ph()
		if policy_name:
			row = self._by_key(str(policy_name).strip().lower())
			if row is None:
				raise ValueError(f'unknown policy: {policy_name}')
			return self._query(
				f'SELECT * FROM claims WHERE policy_id = {ph} '
				'ORDER BY claim_date DESC LIMIT ' + ph,
				f'SELECT * FROM claims WHERE policy_id = {ph} '
				'ORDER BY claim_date DESC LIMIT ' + ph,
				(str(row['id']), int(limit)))
		return self._query(
			f'SELECT * FROM claims ORDER BY claim_date DESC LIMIT {ph}',
			f'SELECT * FROM claims ORDER BY claim_date DESC LIMIT {ph}',
			(int(limit),))

	def renewal_radar(self, days: int = 60, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		policies = self.policies(today=today)
		lapsed = [p for p in policies if p['lapsed']]
		soon = [p for p in policies if not p['lapsed']
				and p['days_until_renewal'] is not None
				and p['days_until_renewal'] <= int(days)]
		unknown = [p for p in policies if p['days_until_renewal'] is None]
		return {'today': today.isoformat(), 'soon_days': int(days),
				'count': len(policies), 'lapsed_count': len(lapsed),
				'renewing_soon_count': len(soon), 'unknown_count': len(unknown),
				'lapsed': lapsed, 'renewing_soon': soon, 'unknown_renewal': unknown}

	def premium_summary(self, today: _dt.date | None = None) -> dict:
		policies = self.policies(today=today)
		active = [p for p in policies if not p['lapsed']]
		total = round(sum(float(p['annual_premium']) for p in active
						  if p['annual_premium'] is not None), 2)
		by_kind: dict[str, float] = {}
		for p in active:
			if p['annual_premium'] is not None:
				k = str(p.get('kind') or 'other')
				by_kind[k] = round(by_kind.get(k, 0.0) + float(p['annual_premium']), 2)
		return {'annual_premium_total': total, 'by_kind': by_kind,
				'known_premiums': sum(1 for p in active if p['annual_premium'] is not None),
				'active_policies': len(active)}

	def coverage_gaps(self, required: list[str], today: _dt.date | None = None) -> dict:
		policies = self.policies(today=today)
		covered = {str(p.get('kind')) for p in policies if not p['lapsed']}
		req = [str(k).strip().lower() for k in required if str(k).strip()]
		return {'required': req, 'covered': sorted(covered & set(req)),
				'gaps': [k for k in req if k not in covered]}
