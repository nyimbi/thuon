# core/llm_budgets.py
"""Per-capability daily LLM budgets.

Usage is estimated from today's recorded capability runs: explicit
token counts when a result carries usage, else result-size/4 as a
token estimate. Exceeding a budget blocks dispatch via the effects
policy (fail-open on infra errors — budgets are a guardrail, not a
hard dependency of execution).
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import date
from pathlib import Path

_LOCK = threading.RLock()


def _today_start_ts() -> float:
	from datetime import datetime

	return datetime.combine(date.today(), datetime.min.time()).timestamp()


class LlmBudgetStore:
	"""Dual-backend store: embedded PostgreSQL by default (phase 1 of
	the PG migration), SQLite when an explicit db_path is given (tests)
	or THUON_POSTGRES=off. First PG start imports any rows left in the
	legacy default SQLite file, once, while the PG table is empty."""

	def __init__(self, db_path: Path | str | None = None,
				 pg_uri: str | None = None, runtime=None):
		self._pg_uri = pg_uri
		self._runtime = runtime
		if pg_uri is None and runtime is None and db_path is None:
			from core.pg_runtime import get_pg_runtime, pg_enabled

			if pg_enabled():
				self._runtime = get_pg_runtime()
		self._pg = self._runtime is not None or pg_uri is not None
		self.is_default = self._pg and db_path is None and pg_uri is None
		if self._pg:
			self.db_path = _default_db_path()
			self._ensure_pg_table()
			return
		if db_path is None:
			db_path = _default_db_path()
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		with _LOCK, self._connect() as conn:
			conn.execute(
				'CREATE TABLE IF NOT EXISTS llm_budgets ('
				'capability TEXT PRIMARY KEY, daily_token_limit INTEGER NOT NULL, '
				'updated_at REAL NOT NULL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('llm_budgets: PG mode without uri/runtime')
		return psycopg.connect(uri)

	def _ensure_pg_table(self) -> None:
		with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(
				'CREATE TABLE IF NOT EXISTS llm_budgets ('
				'capability TEXT PRIMARY KEY, daily_token_limit BIGINT NOT NULL, '
				'updated_at DOUBLE PRECISION NOT NULL)')
			conn.commit()
			if self.is_default and _default_db_path().exists():
				cur.execute('SELECT COUNT(*) FROM llm_budgets')
				count_row = cur.fetchone()
				existing = int(count_row[0]) if count_row else 0
				if existing == 0:
					legacy = sqlite3.connect(str(_default_db_path()))
					legacy.row_factory = sqlite3.Row
					try:
						rows = legacy.execute('SELECT * FROM llm_budgets').fetchall()
					except sqlite3.Error:
						rows = []
					finally:
						legacy.close()
					for r in rows:
						cur.execute(
							'INSERT INTO llm_budgets (capability, daily_token_limit, updated_at) '
							'VALUES (%s, %s, %s) ON CONFLICT (capability) DO NOTHING',
							(str(r['capability']), int(r['daily_token_limit']), float(r['updated_at'])))
					if rows:
						conn.commit()

	def set_budget(self, capability: str, daily_token_limit: int) -> dict:
		cap = str(capability or '').strip()
		if not cap:
			raise ValueError('capability must be non-empty')
		limit = int(daily_token_limit or 0)
		if limit < 0:
			raise ValueError('daily_token_limit must be >= 0')
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'INSERT INTO llm_budgets (capability, daily_token_limit, updated_at) VALUES (%s, %s, %s) '
					'ON CONFLICT (capability) DO UPDATE SET daily_token_limit = EXCLUDED.daily_token_limit, '
					'updated_at = EXCLUDED.updated_at',
					(cap[:200], limit, time.time()))
				conn.commit()
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'INSERT INTO llm_budgets (capability, daily_token_limit, updated_at) VALUES (?, ?, ?) '
					'ON CONFLICT(capability) DO UPDATE SET daily_token_limit = excluded.daily_token_limit, '
					'updated_at = excluded.updated_at',
					(cap[:200], limit, time.time()))
		# Only the default store feeds the process cache; tmp/test
		# stores must not poison dispatch decisions for real budgets.
		if _CACHE is not None and (self.is_default or
								   (not self._pg and self.db_path == _default_db_path())):
			_CACHE[cap] = limit
		return {'capability': cap, 'daily_token_limit': limit}

	def budgets(self) -> list[dict]:
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('SELECT capability, daily_token_limit, updated_at FROM llm_budgets '
							'ORDER BY capability')
				return [{'capability': str(r[0]), 'daily_token_limit': int(r[1]),
						 'updated_at': float(r[2])} for r in cur.fetchall()]
		with self._connect() as conn:
			return [dict(r) for r in conn.execute('SELECT * FROM llm_budgets ORDER BY capability').fetchall()]

	def budget_for(self, capability: str) -> int | None:
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('SELECT daily_token_limit FROM llm_budgets WHERE capability = %s',
							(str(capability),))
				row = cur.fetchone()
			return int(row[0]) if row else None
		with self._connect() as conn:
			row = conn.execute('SELECT daily_token_limit FROM llm_budgets WHERE capability = ?',
							   (str(capability),)).fetchone()
		return int(row['daily_token_limit']) if row else None


def _tok(v: object) -> int:
	if isinstance(v, bool):
		return 0
	if isinstance(v, (int, float)):
		return int(v) if v == v and v not in (float('inf'), float('-inf')) else 0
	if isinstance(v, str):
		try:
			return int(float(v))
		except ValueError:
			return 0
	return 0


def estimate_run_tokens(result: object) -> int:
	"""Token estimate for one recorded run result (never raises)."""
	if isinstance(result, dict):
		usage = result.get('usage')
		if isinstance(usage, dict):
			total = _tok(usage.get('total_tokens'))
			if total:
				return total
			return (_tok(usage.get('prompt_tokens') or usage.get('input_tokens'))
					+ _tok(usage.get('completion_tokens') or usage.get('output_tokens')))
	try:
		return len(json.dumps(result, default=str)) // 4
	except Exception:
		return 0


def usage_today(capability: str, chat_store=None) -> int:
	if chat_store is None:
		from core.chat_store import get_chat_store

		chat_store = get_chat_store()
	if hasattr(chat_store, 'capability_runs_since'):
		runs = chat_store.capability_runs_since(str(capability), _today_start_ts(), limit=5000)
	else:
		runs = [r for r in chat_store.list_capability_runs(capability=str(capability), limit=200)
				if float(r.get('created_at') or 0) >= _today_start_ts()]
	return sum(estimate_run_tokens(r.get('result')) for r in runs)


_CACHE: dict[str, int] | None = None


def _default_db_path() -> Path:
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'llm_budgets.db'


def is_exceeded(capability: str, store: LlmBudgetStore | None = None,
				chat_store=None) -> bool:
	"""True when a budget exists for the capability and today's
	estimated usage exceeds it.

	Hot path: evaluate() calls this on every dispatch. With no
	explicit store, budgets come from a process cache and a missing
	budgets DB short-circuits to False — no file is created and no
	DB work happens for unbudgeted capabilities. Fail-open on infra
	errors (budgets are a guardrail, not an availability dependency)."""
	global _CACHE
	try:
		if store is None:
			if _CACHE is None:
				from core.pg_runtime import pg_enabled

				if not _default_db_path().exists() and not pg_enabled():
					return False
				_CACHE = {str(b['capability']): int(b['daily_token_limit'])
						 for b in LlmBudgetStore().budgets()}
			limit = _CACHE.get(str(capability))
		else:
			limit = store.budget_for(str(capability))
		if limit is None:
			return False
		return usage_today(str(capability), chat_store=chat_store) > limit
	except Exception:
		return False
