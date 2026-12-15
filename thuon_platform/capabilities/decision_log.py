# capabilities/decision_log.py
"""Decision log with probability forecasts and outcome calibration.

Log a decision with a forecast (0-100%% chance of the stated outcome),
resolve it later, and read back calibration: Brier score per decision
and observed rates per forecast bucket.
"""

from __future__ import annotations

import builtins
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


from core.pg_runtime import PgDualMixin


class DecisionStore(PgDualMixin):
	_pg_schema = 'decisions'

	def __init__(self, db_path: Path | None = None, pg_uri: str | None = None,
				 runtime=None):
		# THUON_DECISIONS_DB env pin keeps sqlite (test isolation).
		if not os.environ.get('THUON_DECISIONS_DB'):
			self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		else:
			self._pg_uri, self._runtime = pg_uri, runtime
			self._pg = pg_uri is not None or runtime is not None
			self._is_default_pg = False
		self.db_path = Path(db_path) if db_path else _db_path()
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, '
					'decision TEXT NOT NULL, forecast_pct DOUBLE PRECISION NOT NULL, '
					"rationale TEXT NOT NULL DEFAULT '', context TEXT NOT NULL DEFAULT '', "
					"status TEXT NOT NULL DEFAULT 'open', outcome TEXT NOT NULL DEFAULT '', "
					"actual TEXT NOT NULL DEFAULT '', brier DOUBLE PRECISION, "
					'created_at DOUBLE PRECISION NOT NULL, resolved_at DOUBLE PRECISION, '
					"expected_outcome TEXT NOT NULL DEFAULT '', review_at TEXT NOT NULL DEFAULT '', "
					"framework_ids TEXT NOT NULL DEFAULT '[]')")
				cur.execute("ALTER TABLE decisions ADD COLUMN IF NOT EXISTS expected_outcome TEXT NOT NULL DEFAULT ''")
				cur.execute("ALTER TABLE decisions ADD COLUMN IF NOT EXISTS review_at TEXT NOT NULL DEFAULT ''")
				cur.execute("ALTER TABLE decisions ADD COLUMN IF NOT EXISTS framework_ids TEXT NOT NULL DEFAULT '[]'")
				conn.commit()
			self._import_legacy_tables(['decisions'], 'decisions', self.db_path)
		else:
			conn = self._connect()
			conn.executescript(
				"""
				CREATE TABLE IF NOT EXISTS decisions (
					id TEXT PRIMARY KEY, decision TEXT NOT NULL, forecast_pct REAL NOT NULL,
					rationale TEXT NOT NULL DEFAULT '', context TEXT NOT NULL DEFAULT '',
					status TEXT NOT NULL DEFAULT 'open', outcome TEXT NOT NULL DEFAULT '',
					actual TEXT NOT NULL DEFAULT '', brier REAL, created_at REAL NOT NULL,
					resolved_at REAL, expected_outcome TEXT NOT NULL DEFAULT '',
					review_at TEXT NOT NULL DEFAULT '', framework_ids TEXT NOT NULL DEFAULT '[]'
				);
				"""
			)
			conn.commit()
			cols = {r[1] for r in conn.execute('PRAGMA table_info(decisions)').fetchall()}
			for _col, _ddl in (('expected_outcome', "TEXT NOT NULL DEFAULT ''"),
							   ('review_at', "TEXT NOT NULL DEFAULT ''"),
							   ('framework_ids', "TEXT NOT NULL DEFAULT '[]'")):
				if _col not in cols:
					conn.execute(f'ALTER TABLE decisions ADD COLUMN {_col} {_ddl}')
					conn.commit()

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		return conn

	def log(self, decision: str, forecast_pct: float = 50, rationale: str = '', context: str = '',
			expected_outcome: str = '', review_at: str = '', framework_ids=None) -> dict:
		import json as _json

		did = 'dec-' + uuid.uuid4().hex[:12]
		pct = max(0.0, min(100.0, float(forecast_pct or 50)))
		now = time.time()
		fw_list = [str(x) for x in (framework_ids or [])]
		with self._lock:
			self._modify(
				'INSERT INTO decisions (id, decision, forecast_pct, rationale, context, status, created_at, expected_outcome, review_at, framework_ids) VALUES (?,?,?,?,?,?,?,?,?,?)',
				'INSERT INTO decisions (id, decision, forecast_pct, rationale, context, status, created_at, expected_outcome, review_at, framework_ids) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
				(did, str(decision), pct, str(rationale or ''), str(context or ''), 'open', now,
				 str(expected_outcome or '')[:500], str(review_at or '')[:20],
				 _json.dumps(fw_list)),
			)
		return {'id': did, 'decision': str(decision), 'forecast_pct': pct,
				'rationale': str(rationale or ''), 'context': str(context or ''),
				'status': 'open', 'created_at': now,
				'expected_outcome': str(expected_outcome or ''),
				'review_at': str(review_at or ''), 'framework_ids': fw_list}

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
		with self._lock:
			row = self._query_one(
				'SELECT * FROM decisions WHERE id = ?', 'SELECT * FROM decisions WHERE id = %s',
				(str(decision_id or ''),))
			if row is None:
				return None
			brier = round((float(row['forecast_pct']) / 100.0 - y) ** 2, 4)
			self._modify(
				'UPDATE decisions SET status = ?, outcome = ?, actual = ?, brier = ?, resolved_at = ? WHERE id = ?',
				'UPDATE decisions SET status = %s, outcome = %s, actual = %s, brier = %s, resolved_at = %s WHERE id = %s',
				('resolved', label, str(actual or ''), brier, time.time(), str(decision_id)),
			)
			updated = self._query_one(
				'SELECT * FROM decisions WHERE id = ?', 'SELECT * FROM decisions WHERE id = %s',
				(str(decision_id),))
		d = dict(updated) if updated else {}
		d['status'] = 'resolved'
		try:
			import json as _json

			d['framework_ids'] = _json.loads(d.get('framework_ids') or '[]')
		except Exception:
			pass
		return d

	def list(self, status: str = 'open', limit: int = 50) -> builtins.list[dict]:
		import json as _json

		if status == 'all':
			rows = self._query(
				'SELECT * FROM decisions ORDER BY created_at DESC LIMIT ?',
				'SELECT * FROM decisions ORDER BY created_at DESC LIMIT %s', (int(limit),))
		else:
			rows = self._query(
				'SELECT * FROM decisions WHERE status = ? ORDER BY created_at DESC LIMIT ?',
				'SELECT * FROM decisions WHERE status = %s ORDER BY created_at DESC LIMIT %s',
				(str(status or 'open'), int(limit)))
		for d in rows:
			try:
				d['framework_ids'] = _json.loads(d.get('framework_ids') or '[]')
			except Exception:
				pass
		return rows

	def stats(self) -> dict:
		rows = self._query(
			"SELECT forecast_pct, brier, outcome FROM decisions WHERE status = 'resolved'",
			"SELECT forecast_pct, brier, outcome FROM decisions WHERE status = 'resolved'")
		open_row = self._query_one(
			"SELECT COUNT(*) AS n FROM decisions WHERE status = 'open'",
			"SELECT COUNT(*) AS n FROM decisions WHERE status = 'open'")
		open_n = open_row['n'] if open_row else 0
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
