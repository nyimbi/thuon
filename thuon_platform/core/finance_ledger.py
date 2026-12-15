# core/finance_ledger.py
"""Persisted personal-finance ledger: transactions (deduped imports),
budgets, debts and savings goals — the shared substrate behind the
finance_ledger capability (architecture principle 3).

Amounts are signed major units: positive = income, negative =
expense. One SQLite file (finance.db), the deadlines store pattern.
Design adapted from PersonalOS domains/finance (import dedup by
content hash, budgets/debt/goals) — clean-room, Thuon idiom; the
double-entry core/CFO-agent scope stays out (see plan doc).
"""

from __future__ import annotations

import hashlib
import sqlite3
import threading
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

_LOCK = threading.RLock()


def _today() -> date:
	return date.today()


def _tx_key(dt: str, description: str, amount: float, source: str) -> str:
	return hashlib.sha1(f'{source}|{dt}|{description}|{amount:.2f}'.encode()).hexdigest()[:16]


from core.pg_runtime import PgDualMixin


class FinanceLedgerStore(PgDualMixin):
	_pg_schema = 'finance'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'finance.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS fin_transactions (id TEXT PRIMARY KEY, '
					'tx_date TEXT NOT NULL, description TEXT NOT NULL, amount DOUBLE PRECISION NOT NULL, '
					"category TEXT NOT NULL DEFAULT 'uncategorized', "
					"currency TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual', "
					'external_id TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE UNIQUE INDEX IF NOT EXISTS ux_fin_tx_dedup '
					'ON fin_transactions(source, external_id)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS fin_budgets (category TEXT PRIMARY KEY, '
					"limit_amount DOUBLE PRECISION NOT NULL, currency TEXT NOT NULL DEFAULT '', "
					'updated_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS fin_debts (id TEXT PRIMARY KEY, name TEXT NOT NULL, '
					'balance DOUBLE PRECISION NOT NULL, apr_percent DOUBLE PRECISION NOT NULL DEFAULT 0, '
					'min_payment DOUBLE PRECISION NOT NULL DEFAULT 0, '
					"currency TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS fin_goals (id TEXT PRIMARY KEY, name TEXT NOT NULL, '
					'target_amount DOUBLE PRECISION NOT NULL, '
					'current_amount DOUBLE PRECISION NOT NULL DEFAULT 0, '
					"target_date TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			for _t in ('fin_transactions', 'fin_budgets', 'fin_debts', 'fin_goals'):
				self._import_legacy_tables([_t], _t, self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS fin_transactions (
						id TEXT PRIMARY KEY, tx_date TEXT NOT NULL, description TEXT NOT NULL,
						amount REAL NOT NULL, category TEXT NOT NULL DEFAULT 'uncategorized',
						currency TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual',
						external_id TEXT NOT NULL, created_at REAL NOT NULL
					);
					CREATE UNIQUE INDEX IF NOT EXISTS ux_fin_tx_dedup
						ON fin_transactions(source, external_id);
					CREATE TABLE IF NOT EXISTS fin_budgets (
						category TEXT PRIMARY KEY, limit_amount REAL NOT NULL,
						currency TEXT NOT NULL DEFAULT '', updated_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS fin_debts (
						id TEXT PRIMARY KEY, name TEXT NOT NULL, balance REAL NOT NULL,
						apr_percent REAL NOT NULL DEFAULT 0, min_payment REAL NOT NULL DEFAULT 0,
						currency TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS fin_goals (
						id TEXT PRIMARY KEY, name TEXT NOT NULL, target_amount REAL NOT NULL,
						current_amount REAL NOT NULL DEFAULT 0, target_date TEXT NOT NULL DEFAULT '',
						currency TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
					);
					"""
				)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	# -- transactions -----------------------------------------------------

	def add_transaction(self, tx_date: str, description: str, amount: float,
						category: str = 'uncategorized', currency: str = '',
						source: str = 'manual', external_id: str = '') -> tuple[dict, bool]:
		dt = str(tx_date or _today().isoformat())[:10]
		try:
			date.fromisoformat(dt)
		except ValueError as exc:
			raise ValueError(f'tx_date must be YYYY-MM-DD, got {tx_date!r}') from exc
		desc = str(description or '').strip()[:500]
		if not desc:
			raise ValueError('description must be non-empty')
		amt = round(float(amount), 2)
		# Manual/natural entries are never deduped (genuine repeat
		# purchases are legitimate); imports dedupe by content hash.
		if str(source) in ('manual', 'natural') and not str(external_id or ''):
			ext = 'manual-' + uuid.uuid4().hex[:16]
		else:
			ext = str(external_id or '') or _tx_key(dt, desc, amt, str(source))
		tid = uuid.uuid4().hex[:12]
		with _LOCK:
			inserted = self._modify(
				'INSERT OR IGNORE INTO fin_transactions '
				'(id, tx_date, description, amount, category, currency, source, external_id, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO fin_transactions '
				'(id, tx_date, description, amount, category, currency, source, external_id, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (source, external_id) DO NOTHING',
				(tid, dt, desc, amt, str(category or 'uncategorized')[:120],
				 str(currency or '')[:20], str(source or 'manual')[:120], ext, time.time())) > 0
		row = self.get_transaction(tid if inserted else self._find_by_external(str(source), ext))
		return row or {}, inserted

	def _find_by_external(self, source: str, external_id: str) -> str:
		row = self._query_one(
			'SELECT id FROM fin_transactions WHERE source = ? AND external_id = ?',
			'SELECT id FROM fin_transactions WHERE source = %s AND external_id = %s',
			(str(source), str(external_id)))
		return str(row['id']) if row else ''

	def get_transaction(self, tid: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM fin_transactions WHERE id = ?', 'SELECT * FROM fin_transactions WHERE id = %s',
			(str(tid),))

	def import_rows(self, rows: list[dict], source: str) -> dict:
		added = skipped = 0
		errors: list[str] = []
		for r in rows:
			try:
				_, inserted = self.add_transaction(
					str(r.get('date') or ''), str(r.get('description') or ''),
					float(r.get('amount') or 0), category=str(r.get('category') or 'uncategorized'),
					currency=str(r.get('currency') or ''), source=source,
					external_id=str(r.get('external_id') or ''))
				added, skipped = added + (1 if inserted else 0), skipped + (0 if inserted else 1)
			except (ValueError, TypeError) as exc:
				errors.append(str(exc)[:160])
		return {'added': added, 'skipped_duplicates': skipped, 'errors': errors[:5]}

	def list_transactions(self, month: str = '', category: str = '', limit: int = 200) -> list[dict]:
		ph = '%s' if self._pg else '?'
		sql = 'SELECT * FROM fin_transactions WHERE 1=1'
		params: list = []
		if month:
			sql += f' AND substr(tx_date, 1, 7) = {ph}'
			params.append(str(month)[:7])
		if category:
			sql += f' AND category = {ph}'
			params.append(str(category))
		sql += f' ORDER BY tx_date DESC, created_at DESC LIMIT {ph}'
		params.append(int(limit))
		return self._query(sql, sql, params)

	def month_totals(self, month: str) -> dict:
		rows = self._query(
			'SELECT category, amount FROM fin_transactions WHERE substr(tx_date, 1, 7) = ?',
			'SELECT category, amount FROM fin_transactions WHERE substr(tx_date, 1, 7) = %s',
			(str(month)[:7],))
		income = sum(float(r['amount']) for r in rows if float(r['amount']) > 0)
		expenses = sum(-float(r['amount']) for r in rows if float(r['amount']) < 0)
		by_cat: dict[str, float] = {}
		for r in rows:
			if float(r['amount']) < 0:
				cat = str(r['category'])
				by_cat[cat] = round(by_cat.get(cat, 0.0) + (-float(r['amount'])), 2)
		return {'month': str(month)[:7], 'income': round(income, 2),
				'expenses': round(expenses, 2), 'net': round(income - expenses, 2),
				'by_category': by_cat}

	def balance(self) -> float:
		sql = 'SELECT COALESCE(SUM(amount), 0) AS s FROM fin_transactions'
		row = self._query_one(sql, sql)
		return round(float(row['s'] or 0), 2) if row else 0.0

	# -- budgets ----------------------------------------------------------

	def set_budget(self, category: str, limit_amount: float, currency: str = '') -> dict:
		cat = str(category or '').strip()
		if not cat:
			raise ValueError('category must be non-empty')
		if float(limit_amount) < 0:
			raise ValueError('limit_amount must be >= 0')
		with _LOCK:
			self._modify(
				'INSERT INTO fin_budgets (category, limit_amount, currency, updated_at) VALUES (?, ?, ?, ?) '
				'ON CONFLICT(category) DO UPDATE SET limit_amount = excluded.limit_amount, '
				'currency = excluded.currency, updated_at = excluded.updated_at',
				'INSERT INTO fin_budgets (category, limit_amount, currency, updated_at) VALUES (%s, %s, %s, %s) '
				'ON CONFLICT (category) DO UPDATE SET limit_amount = EXCLUDED.limit_amount, '
				'currency = EXCLUDED.currency, updated_at = EXCLUDED.updated_at',
				(cat[:120], round(float(limit_amount), 2), str(currency or '')[:20], time.time()))
		return {'category': cat, 'limit_amount': round(float(limit_amount), 2)}

	def budgets(self) -> list[dict]:
		sql = 'SELECT * FROM fin_budgets ORDER BY category'
		return self._query(sql, sql)

	def budget_status(self, month: str = '') -> dict:
		m = str(month or _today().strftime('%Y-%m'))[:7]
		totals = self.month_totals(m)
		spent_by_cat = totals['by_category']
		out: list[dict] = []
		alerts: list[dict] = []
		for b in self.budgets():
			limit = float(b['limit_amount'])
			spent = float(spent_by_cat.get(str(b['category']), 0.0))
			pct = round(100.0 * spent / limit, 1) if limit > 0 else None
			state = 'over' if spent > limit else ('warning' if limit > 0 and spent >= 0.8 * limit else 'ok')
			entry = {'category': b['category'], 'limit_amount': limit, 'spent': spent,
					 'remaining': round(limit - spent, 2), 'pct_used': pct, 'state': state}
			out.append(entry)
			if state in ('warning', 'over'):
				alerts.append(entry)
		return {'month': m, 'budgets': out, 'alerts': alerts, 'totals': totals}

	# -- debts & goals ------------------------------------------------------

	def add_debt(self, name: str, balance: float, apr_percent: float = 0,
				 min_payment: float = 0, currency: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('name must be non-empty')
		if float(balance) < 0:
			raise ValueError('balance must be >= 0')
		if float(apr_percent or 0) < 0:
			raise ValueError('apr_percent must be >= 0')
		if float(min_payment or 0) < 0:
			raise ValueError('min_payment must be >= 0')
		did = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO fin_debts (id, name, balance, apr_percent, min_payment, currency, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO fin_debts (id, name, balance, apr_percent, min_payment, currency, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s)',
				(did, name[:200], round(float(balance), 2), round(float(apr_percent or 0), 4),
				 round(float(min_payment or 0), 2), str(currency or '')[:20], time.time()))
		return self._debt(did) or {}

	def _debt(self, did: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM fin_debts WHERE id = ?', 'SELECT * FROM fin_debts WHERE id = %s',
			(str(did),))

	def debts(self) -> list[dict]:
		sql = 'SELECT * FROM fin_debts ORDER BY created_at'
		return self._query(sql, sql)

	def debt_plan(self, debt_id: str = '', extra_monthly: float = 0) -> dict:
		targets = [self._debt(debt_id)] if debt_id else self.debts()
		plans: list[dict] = []
		for d in targets:
			if not d:
				continue
			balance = float(d['balance'])
			rate = float(d['apr_percent'] or 0) / 100.0 / 12.0
			payment = float(d['min_payment'] or 0) + float(extra_monthly or 0)
			if payment <= 0:
				plans.append({**d, 'payable': False, 'reason': 'no monthly payment set'})
				continue
			if rate > 0 and payment <= balance * rate:
				plans.append({**d, 'payable': False,
							  'reason': 'payment does not cover monthly interest'})
				continue
			months = 0
			interest = 0.0
			bal = balance
			while bal > 0.005 and months < 1200:
				interest_month = bal * rate
				interest += interest_month
				bal = bal + interest_month - payment
				months += 1
			idx = (_today().year * 12 + (_today().month - 1)) + months
			payoff = f'{idx // 12:04d}-{idx % 12 + 1:02d}'
			plans.append({**d, 'payable': True, 'monthly_payment': round(payment, 2),
						  'months_to_payoff': months, 'total_interest': round(interest, 2),
						  'payoff_month': payoff})
		return {'plans': plans}

	def add_goal(self, name: str, target_amount: float, current_amount: float = 0,
				 target_date: str = '', currency: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('name must be non-empty')
		if float(target_amount) <= 0:
			raise ValueError('target_amount must be > 0')
		gid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO fin_goals (id, name, target_amount, current_amount, target_date, currency, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO fin_goals (id, name, target_amount, current_amount, target_date, currency, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s)',
				(gid, name[:200], round(float(target_amount), 2), round(float(current_amount or 0), 2),
				 str(target_date or '')[:10], str(currency or '')[:20], time.time()))
		return self._goal(gid) or {}

	def _goal(self, gid: str) -> dict | None:
		row = self._query_one(
			'SELECT * FROM fin_goals WHERE id = ?', 'SELECT * FROM fin_goals WHERE id = %s',
			(str(gid),))
		if not row:
			return None
		out = dict(row)
		target = float(out['target_amount'] or 0)
		out['pct_complete'] = round(100.0 * float(out['current_amount'] or 0) / target, 1) if target else None
		return out

	def goals(self) -> list[dict]:
		sql = 'SELECT * FROM fin_goals ORDER BY created_at'
		rows = self._query(sql, sql)
		for r in rows:
			target = float(r['target_amount'] or 0)
			r['pct_complete'] = round(100.0 * float(r['current_amount'] or 0) / target, 1) if target else None
		return rows

	def contribute_goal(self, goal_id: str, amount: float) -> dict:
		if float(amount or 0) < 0:
			raise ValueError('contribution amount must be >= 0')
		with _LOCK:
			self._modify(
				'UPDATE fin_goals SET current_amount = MIN(target_amount, current_amount + ?) WHERE id = ?',
				'UPDATE fin_goals SET current_amount = LEAST(target_amount, current_amount + %s) WHERE id = %s',
				(round(float(amount or 0), 2), str(goal_id)))
		row = self._goal(str(goal_id))
		if row is None:
			raise ValueError(f'no such goal: {goal_id}')
		return row

	# -- forecast -----------------------------------------------------------

	def forecast(self, months: int = 3, lookback_days: int = 90) -> dict:
		since = (_today() - timedelta(days=int(lookback_days))).isoformat()
		today_s = _today().isoformat()
		rows = self._query(
			'SELECT tx_date, amount FROM fin_transactions WHERE tx_date >= ? AND tx_date <= ?',
			'SELECT tx_date, amount FROM fin_transactions WHERE tx_date >= %s AND tx_date <= %s',
			(since, today_s))
		net = sum(float(r['amount']) for r in rows)
		if rows:
			earliest = min(str(r['tx_date']) for r in rows)
			span = max(1, (_today() - date.fromisoformat(earliest[:10])).days + 1)
			denom = min(span, int(lookback_days))
		else:
			denom = max(1, int(lookback_days))
		monthly_net = round(net * 30.0 / denom, 2)
		bal = self.balance()
		projected: list[dict] = []
		running = bal
		base = _today().replace(day=1)
		for i in range(1, max(0, int(months)) + 1):
			running = round(running + monthly_net, 2)
			y = base.year + (base.month - 1 + i) // 12
			m = (base.month - 1 + i) % 12 + 1
			projected.append({'month': f'{y:04d}-{m:02d}', 'projected_balance': running,
							  'monthly_net': monthly_net})
		return {'balance': bal, 'monthly_net_avg': monthly_net,
				'lookback_days': int(lookback_days), 'projected': projected}
