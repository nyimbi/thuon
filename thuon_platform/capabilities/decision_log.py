# capabilities/decision_log.py
"""Decision log with probability forecasts and outcome calibration.

Log a decision with a forecast (0-100%% chance of the stated outcome),
resolve it later, and read back calibration: Brier score per decision
and observed rates per forecast bucket.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path


def _db_path() -> Path:
	override = os.environ.get('THUON_DECISIONS_DB', '')
	if override:
		return Path(override)
	import re as _re

	from core.chat_store import data_dir

	env_name = _re.sub(r'[^A-Za-z0-9_-]', '', str(os.environ.get('THUON_ENV') or '').strip())
	fname = f'decisions.{env_name}.db' if env_name and env_name != 'default' else 'decisions.db'
	return data_dir() / fname


class DecisionStore:
	def __init__(self, db_path: Path | None = None):
		self.db_path = Path(db_path) if db_path else _db_path()
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		self._connect().executescript(
			"""
			CREATE TABLE IF NOT EXISTS decisions (
				id TEXT PRIMARY KEY, decision TEXT NOT NULL, forecast_pct REAL NOT NULL,
				rationale TEXT NOT NULL DEFAULT '', context TEXT NOT NULL DEFAULT '',
				status TEXT NOT NULL DEFAULT 'open', outcome TEXT NOT NULL DEFAULT '',
				actual TEXT NOT NULL DEFAULT '', brier REAL, created_at REAL NOT NULL,
				resolved_at REAL
			);
			"""
		)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		return conn

	def log(self, decision: str, forecast_pct: float = 50, rationale: str = '', context: str = '') -> dict:
		did = 'dec-' + uuid.uuid4().hex[:12]
		pct = max(0.0, min(100.0, float(forecast_pct or 50)))
		now = time.time()
		with self._lock, self._connect() as conn:
			conn.execute(
				'INSERT INTO decisions (id, decision, forecast_pct, rationale, context, status, created_at) VALUES (?,?,?,?,?,?,?)',
				(did, str(decision), pct, str(rationale or ''), str(context or ''), 'open', now),
			)
		return {'id': did, 'decision': str(decision), 'forecast_pct': pct,
				'rationale': str(rationale or ''), 'context': str(context or ''),
				'status': 'open', 'created_at': now}

	def resolve(self, decision_id: str, outcome: str, actual: str = '') -> dict | None:
		outcome_key = str(outcome or '').strip().lower()
		if outcome_key in ('yes', 'true', '1', 'y', 'happened'):
			y = 1.0
			label = 'yes'
		elif outcome_key in ('no', 'false', '0', 'n', 'not'):
			y = 0.0
			label = 'no'
		else:
			raise ValueError(f"outcome must be yes/no, got {outcome!r}")
		with self._lock, self._connect() as conn:
			row = conn.execute('SELECT * FROM decisions WHERE id = ?', (str(decision_id or ''),)).fetchone()
			if row is None:
				return None
			brier = round((float(row['forecast_pct']) / 100.0 - y) ** 2, 4)
			conn.execute(
				'UPDATE decisions SET status = ?, outcome = ?, actual = ?, brier = ?, resolved_at = ? WHERE id = ?',
				('resolved', label, str(actual or ''), brier, time.time(), str(decision_id)),
			)
			updated = conn.execute('SELECT * FROM decisions WHERE id = ?', (str(decision_id),)).fetchone()
		d = dict(updated)
		d['status'] = 'resolved'
		return d

	def list(self, status: str = 'open', limit: int = 50) -> list[dict]:
		with self._connect() as conn:
			if status == 'all':
				rows = conn.execute('SELECT * FROM decisions ORDER BY created_at DESC LIMIT ?', (int(limit),)).fetchall()
			else:
				rows = conn.execute(
					'SELECT * FROM decisions WHERE status = ? ORDER BY created_at DESC LIMIT ?',
					(str(status or 'open'), int(limit)),
				).fetchall()
		return [dict(r) for r in rows]

	def stats(self) -> dict:
		with self._connect() as conn:
			rows = conn.execute(
				"SELECT forecast_pct, brier, outcome FROM decisions WHERE status = 'resolved'"
			).fetchall()
			open_n = conn.execute("SELECT COUNT(*) AS n FROM decisions WHERE status = 'open'").fetchone()['n']
		agg: dict[int, list] = {}
		for r in rows:
			pct = float(r['forecast_pct'])
			b = 0 if pct < 25 else 1 if pct < 50 else 2 if pct < 75 else 3
			agg.setdefault(b, []).append(1.0 if r['outcome'] == 'yes' else 0.0)
		buckets = [{'range': ['0-25', '25-50', '50-75', '75-100'][b], 'count': len(agg.get(b, [])),
		            'observed_rate': round(sum(agg[b]) / len(agg[b]), 3) if agg.get(b) else None}
		           for b in (0, 1, 2, 3)]
		briers = [float(r['brier']) for r in rows if r['brier'] is not None]
		return {
			'open': int(open_n), 'resolved': len(rows),
			'mean_brier': round(sum(briers) / len(briers), 4) if briers else None,
			'mean_forecast_pct': round(sum(float(r['forecast_pct']) for r in rows) / len(rows), 1) if rows else None,
			'buckets': buckets,
		}


class DecisionLogCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def log(self, decision: str = '', forecast_pct: float = 50, rationale: str = '', context: str = '') -> dict:
		if not str(decision or '').strip():
			return {'status': 'error', 'error': 'decision is required'}
		row = DecisionStore().log(decision, forecast_pct=forecast_pct, rationale=rationale, context=context)
		return {**row, 'status': 'success', 'decision_status': row.get('status')}

	def resolve(self, decision_id: str = '', outcome: str = '', actual: str = '') -> dict:
		try:
			row = DecisionStore().resolve(decision_id, outcome, actual=actual)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		if row is None:
			return {'status': 'error', 'error': f'unknown decision {decision_id!r}'}
		return {**row, 'status': 'success', 'decision_status': row.get('status')}

	def list(self, status: str = 'open', limit: int = 50) -> dict:
		rows = DecisionStore().list(status=str(status or 'open'), limit=int(limit or 50))
		return {'status': 'success', 'decisions': rows, 'count': len(rows)}

	def stats(self) -> dict:
		return {'status': 'success', **DecisionStore().stats()}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'decision_log': {'description': 'Decision log with probability forecasts: log decisions with forecast %, resolve '
	                'outcomes, read calibration (Brier score + buckets).',
	 'method': 'log',
	 'params': [{'name': 'decision',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'The decision / predicted outcome'},
	            {'name': 'forecast_pct',
	             'type': 'number',
	             'required': False,
	             'default': 50,
	             'description': 'Forecast probability 0-100'},
	            {'name': 'rationale',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Why this forecast'},
	            {'name': 'context',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Context notes'}],
	 'deps': [],
	 'module': 'capabilities.decision_log',
	 'class': 'DecisionLogCap',
	 'category': 'analytics',
	 'builder': True,
	 'effects': 'write'},
}
