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
	def __init__(self, db_path: Path | str | None = None):
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'llm_budgets.db'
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
		return conn

	def set_budget(self, capability: str, daily_token_limit: int) -> dict:
		cap = str(capability or '').strip()
		if not cap:
			raise ValueError('capability must be non-empty')
		limit = int(daily_token_limit or 0)
		if limit < 0:
			raise ValueError('daily_token_limit must be >= 0')
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO llm_budgets (capability, daily_token_limit, updated_at) VALUES (?, ?, ?) '
				'ON CONFLICT(capability) DO UPDATE SET daily_token_limit = excluded.daily_token_limit, '
				'updated_at = excluded.updated_at',
				(cap[:200], limit, time.time()))
		return {'capability': cap, 'daily_token_limit': limit}

	def budgets(self) -> list[dict]:
		with self._connect() as conn:
			return [dict(r) for r in conn.execute('SELECT * FROM llm_budgets ORDER BY capability').fetchall()]

	def budget_for(self, capability: str) -> int | None:
		with self._connect() as conn:
			row = conn.execute('SELECT daily_token_limit FROM llm_budgets WHERE capability = ?',
							   (str(capability),)).fetchone()
		return int(row['daily_token_limit']) if row else None


def estimate_run_tokens(result: object) -> int:
	"""Token estimate for one recorded run result."""
	if isinstance(result, dict):
		usage = result.get('usage')
		if isinstance(usage, dict):
			total = usage.get('total_tokens')
			if isinstance(total, (int, float)):
				return int(total)
			prompt = usage.get('prompt_tokens') or usage.get('input_tokens') or 0
			completion = usage.get('completion_tokens') or usage.get('output_tokens') or 0
			if prompt or completion:
				return int(prompt) + int(completion)
	try:
		return len(json.dumps(result, default=str)) // 4
	except Exception:
		return 0


def usage_today(capability: str, chat_store=None) -> int:
	if chat_store is None:
		from core.chat_store import get_chat_store

		chat_store = get_chat_store()
	if hasattr(chat_store, 'capability_runs_since'):
		runs = chat_store.capability_runs_since(str(capability), _today_start_ts(), limit=500)
	else:
		runs = [r for r in chat_store.list_capability_runs(capability=str(capability), limit=200)
				if float(r.get('created_at') or 0) >= _today_start_ts()]
	return sum(estimate_run_tokens(r.get('result')) for r in runs)


def is_exceeded(capability: str, store: LlmBudgetStore | None = None,
				chat_store=None) -> bool:
	"""True when a budget exists for the capability and today's
	estimated usage exceeds it. Fail-open on any infra error."""
	try:
		store = store or LlmBudgetStore()
		limit = store.budget_for(str(capability))
		if limit is None:
			return False
		return usage_today(str(capability), chat_store=chat_store) > limit
	except Exception:
		return False
