# core/approvals.py
"""Pending human approvals for pipelines (Wait/human-in-the-loop).

Durable SQLite-backed store: approvals survive process restarts
(created_at + timeout persisted, decisions recorded), while the
blocking wait itself lives on an in-process Event — a decided
approval wakes the blocked run thread immediately. Multi-approver
policies: single, sequential, parallel (all must approve),
first_response (any decision wins).
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Approval:
	id: str
	message: str
	created_at: float
	timeout_s: float = 0
	on_timeout: str = 'reject'
	decision: bool | None = None
	decided_at: float | None = None
	group_id: str = ''
	approver: str = ''
	policy: str = 'single'
	status: str = 'pending'
	_event: threading.Event = field(default_factory=threading.Event, repr=False)


def _default_db_path() -> Path:
	override = os.environ.get('THUON_APPROVALS_DB', '')
	if override:
		return Path(override)
	import re as _re

	from core.chat_store import data_dir

	env_name = _re.sub(r'[^A-Za-z0-9_-]', '', str(os.environ.get('THUON_ENV') or '').strip())
	fname = f'approvals.{env_name}.db' if env_name and env_name != 'default' else 'approvals.db'
	return data_dir() / fname


class ApprovalStore:
	"""Approvals + standing rules. Dual-backend: embedded PG by default
	in production (no explicit path/env pin, PG available, no data-dir
	env override); SQLite otherwise. Legacy approvals.db imported once
	on first PG start while the PG approvals table is empty."""

	def __init__(self, db_path: Path | None = None, pg_uri: str | None = None,
				 runtime=None):
		self.db_path = Path(db_path) if db_path else _default_db_path()
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		self._events: dict[str, threading.Event] = {}
		self._pg_uri = pg_uri
		self._runtime = runtime
		if pg_uri is None and runtime is None and db_path is None:
			if (not os.environ.get('THUON_APPROVALS_DB')
					and not os.environ.get('THUON_DATA_DIR')
					and not os.environ.get('THUON_CHAT_DATA_DIR')):
				from core.pg_runtime import get_pg_runtime, pg_enabled

				if pg_enabled():
					self._runtime = get_pg_runtime()
		self._pg = self._pg_uri is not None or self._runtime is not None
		self._is_default_pg = (self._pg and pg_uri is None and db_path is None
							   and not os.environ.get('THUON_APPROVALS_DB'))
		if self._pg:
			self._init_pg_schema()
			if self._is_default_pg:
				self._import_legacy_sqlite()
		else:
			self._connect().executescript(
				"""
				CREATE TABLE IF NOT EXISTS approvals (
					id TEXT PRIMARY KEY, message TEXT NOT NULL, created_at REAL NOT NULL,
					timeout_s REAL NOT NULL DEFAULT 0, on_timeout TEXT NOT NULL DEFAULT 'reject',
					decision INTEGER, decided_at REAL, group_id TEXT NOT NULL DEFAULT '',
					approver TEXT NOT NULL DEFAULT '', policy TEXT NOT NULL DEFAULT 'single',
					status TEXT NOT NULL DEFAULT 'pending'
				);
				CREATE INDEX IF NOT EXISTS idx_appr_pending ON approvals(status, created_at);
				CREATE TABLE IF NOT EXISTS approval_rules (
					id TEXT PRIMARY KEY, capability TEXT NOT NULL, method TEXT NOT NULL DEFAULT '',
					scope TEXT NOT NULL DEFAULT '', expires_at REAL NOT NULL DEFAULT 0,
					created_at REAL NOT NULL
				);
				"""
			)

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('ApprovalStore: PG mode without uri/runtime')
		return psycopg.connect(uri)

	def _init_pg_schema(self) -> None:
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(
				'CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, '
				'message TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL, '
				'timeout_s DOUBLE PRECISION NOT NULL DEFAULT 0, '
				'on_timeout TEXT NOT NULL DEFAULT \'reject\', decision INTEGER, '
				'decided_at DOUBLE PRECISION, group_id TEXT NOT NULL DEFAULT \'\', '
				'approver TEXT NOT NULL DEFAULT \'\', policy TEXT NOT NULL DEFAULT \'single\', '
				'status TEXT NOT NULL DEFAULT \'pending\')')
			cur.execute('CREATE INDEX IF NOT EXISTS idx_appr_pending ON approvals(status, created_at)')
			cur.execute(
				'CREATE TABLE IF NOT EXISTS approval_rules (id TEXT PRIMARY KEY, '
				'capability TEXT NOT NULL, method TEXT NOT NULL DEFAULT \'\', '
				'scope TEXT NOT NULL DEFAULT \'\', expires_at DOUBLE PRECISION NOT NULL DEFAULT 0, '
				'created_at DOUBLE PRECISION NOT NULL)')
			conn.commit()

	def _import_legacy_sqlite(self) -> int:
		if not self.db_path.exists():
			return 0
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute('SELECT COUNT(*) FROM approvals')
			row = cur.fetchone()
			if row and int(row[0]) > 0:
				return 0
		sconn = sqlite3.connect(str(self.db_path))
		sconn.row_factory = sqlite3.Row
		total = 0
		try:
			with self._pg_connect() as conn, conn.cursor() as cur:
				for table in ('approvals', 'approval_rules'):
					try:
						rows = [dict(r) for r in sconn.execute(f'SELECT * FROM {table}').fetchall()]
					except sqlite3.Error:
						continue
					for d in rows:
						from typing import Any, cast

						cols = list(d.keys())
						ph = ', '.join(['%s'] * len(cols))
						cur.execute(
							cast(Any, f'INSERT INTO {table} ({", ".join(cols)}) VALUES ({ph}) '
							'ON CONFLICT DO NOTHING'),
							tuple(d[c] for c in cols))
						total += 1
				conn.commit()
		finally:
			sconn.close()
		return total

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		return conn

	def _query(self, sqlite_sql: str, pg_sql: str, params=()) -> list[dict]:
		if self._pg:
			from typing import Any, cast

			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				cur.execute(cast(Any, pg_sql), params)
				return [dict(r) for r in cur.fetchall()]
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(sqlite_sql, params).fetchall()]

	def _query_one(self, sqlite_sql: str, pg_sql: str, params=()) -> dict | None:
		rows = self._query(sqlite_sql, pg_sql, params)
		return rows[0] if rows else None

	def _modify(self, sqlite_sql: str, pg_sql: str, params=()) -> int:
		if self._pg:
			from typing import Any, cast

			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(cast(Any, pg_sql), params)
				affected = cur.rowcount
				conn.commit()
			return affected
		with self._connect() as conn:
			cur = conn.execute(sqlite_sql, params)
			return cur.rowcount

	def _notify(self, approval: Approval) -> None:
		try:
			from core.notification_bus import get_notification_bus

			# Single channel: the bus. Telegram delivery is a bus handler
			# (core.telegram.handle_notification, subscribed in web_app);
			# handlers dispatch off-thread so create() never stalls on a
			# slow Telegram API.
			get_notification_bus().publish(
				'approval_requested', approval.message,
				body=f'Approval {approval.id} — decide at /approvals',
				url='/approvals',
				data={'approval_id': approval.id},
			)
		except Exception:
			pass  # notifications are best-effort; the wait still works

	def create(self, message: str, timeout_s: float = 0, on_timeout: str = 'reject',
			   group_id: str = '', approver: str = '', policy: str = 'single') -> Approval:
		approval = Approval(
			id='appr-' + uuid.uuid4().hex[:12],
			message=str(message or 'Approval required'),
			created_at=time.time(),
			timeout_s=float(timeout_s or 0),
			on_timeout=str(on_timeout or 'reject'),
			group_id=str(group_id or ''),
			approver=str(approver or ''),
			policy=str(policy or 'single'),
		)
		with self._lock:
			self._events[approval.id] = approval._event
			self._modify(
				'INSERT INTO approvals (id, message, created_at, timeout_s, on_timeout, decision, decided_at, group_id, approver, policy, status) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
				'INSERT INTO approvals (id, message, created_at, timeout_s, on_timeout, decision, decided_at, group_id, approver, policy, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(approval.id, approval.message, approval.created_at, approval.timeout_s,
				 approval.on_timeout, approval.decision, approval.decided_at,
				 approval.group_id, approval.approver, approval.policy, approval.status),
			)
		self._notify(approval)
		return approval

	# -- Standing approval rules (effects policy) -------------------------

	def create_rule(self, capability: str, method: str = '', scope: str = '',
					days: float = 0) -> dict:
		"""Pre-approve irreversible executions of (capability, method).

		method='' covers every method of the capability. Scope is a
		free-text narrowing note (e.g. the one channel/recipient the
		approval was granted for); expiry is days from now (0=never)."""
		rule_id = 'rule-' + uuid.uuid4().hex[:12]
		expires = time.time() + float(days) * 86400 if days else 0.0
		with self._lock:
			self._modify(
				'INSERT INTO approval_rules (id, capability, method, scope, expires_at, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO approval_rules (id, capability, method, scope, expires_at, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s)',
				(rule_id, str(capability), str(method or ''), str(scope or ''), expires, time.time()))
		return self._rule_row(rule_id) or {}

	def _rule_row(self, rule_id: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM approval_rules WHERE id = ?', 'SELECT * FROM approval_rules WHERE id = %s',
			(str(rule_id),))

	def find_rule(self, capability: str, method: str = '') -> dict | None:
		"""Exact-method rule wins over the capability wildcard; expired
		rules are ignored (and pruned lazily on read)."""
		now = time.time()
		self._modify(
			'DELETE FROM approval_rules WHERE expires_at > 0 AND expires_at <= ?',
			'DELETE FROM approval_rules WHERE expires_at > 0 AND expires_at <= %s',
			(now,))
		row = self._query_one(
			'SELECT * FROM approval_rules WHERE capability = ? AND method = ? '
			'ORDER BY created_at DESC LIMIT 1',
			'SELECT * FROM approval_rules WHERE capability = %s AND method = %s '
			'ORDER BY created_at DESC LIMIT 1',
			(str(capability), str(method or '')))
		if row is None and method:
			row = self._query_one(
				'SELECT * FROM approval_rules WHERE capability = ? AND method = ? '
				'ORDER BY created_at DESC LIMIT 1',
				'SELECT * FROM approval_rules WHERE capability = %s AND method = %s '
				'ORDER BY created_at DESC LIMIT 1',
				(str(capability), ''))
		return row

	def list_rules(self) -> list[dict]:
		sql = 'SELECT * FROM approval_rules ORDER BY created_at'
		return self._query(sql, sql)

	def delete_rule(self, rule_id: str) -> bool:
		with self._lock:
			return self._modify(
				'DELETE FROM approval_rules WHERE id = ?', 'DELETE FROM approval_rules WHERE id = %s',
				(str(rule_id),)) > 0

	def _refresh(self, approval: Approval) -> Approval:
		row = self._query_one(
			'SELECT * FROM approvals WHERE id = ?', 'SELECT * FROM approvals WHERE id = %s',
			(approval.id,))
		if row:
			approval.decision = None if row['decision'] is None else bool(row['decision'])
			approval.decided_at = row['decided_at']
			approval.status = row['status']
		return approval

	def wait(self, approval: Approval) -> dict:
		"""Block until decided or the persisted deadline passes."""
		event = approval._event
		if approval.timeout_s and approval.timeout_s > 0:
			remaining = (approval.created_at + approval.timeout_s) - time.time()
			finished = event.wait(timeout=max(0.0, remaining))
		else:
			finished = event.wait()
		self._refresh(approval)
		timed_out = not finished or approval.decision is None
		if timed_out and approval.status == 'pending':
			with self._lock:
				self._modify(
					"UPDATE approvals SET status = 'timed_out' WHERE id = ? AND status = 'pending'",
					"UPDATE approvals SET status = 'timed_out' WHERE id = %s AND status = 'pending'",
					(approval.id,),
				)
			approval.status = 'timed_out'
		with self._lock:
			self._events.pop(approval.id, None)
		return {
			'status': 'success', 'approval_id': approval.id, 'message': approval.message,
			'approved': bool(approval.decision) if not timed_out else None,
			'timed_out': timed_out, 'waited_s': round(time.time() - approval.created_at, 3),
			'group_id': approval.group_id, 'approver': approval.approver,
			'policy': approval.policy,
		}

	def request(self, message: str, timeout_s: float = 0, on_timeout: str = 'reject') -> dict:
		return self.wait(self.create(message, timeout_s=timeout_s, on_timeout=on_timeout))

	def request_many(self, items: list[dict], policy: str = 'sequential',
					 timeout_s: float = 0, on_timeout: str = 'reject') -> dict:
		"""Multi-approver wait. items: [{approver, message}].

		sequential: ask one at a time, stop at first rejection.
		parallel: ask all, require all approvals.
		first_response: first decision (approve or reject) wins.
		"""
		policy = str(policy or 'sequential').lower()
		group_id = 'grp-' + uuid.uuid4().hex[:12]
		decisions: list[dict] = []

		def _to(out: dict, approver: str) -> dict:
			return {'approval_id': out['approval_id'], 'approver': approver,
					'approved': out['approved'], 'timed_out': out['timed_out']}

		if policy == 'sequential':
			approved = True
			for item in items:
				approvals = self.create(item.get('message') or 'Approval required',
										timeout_s=timeout_s, on_timeout=on_timeout,
										group_id=group_id, approver=str(item.get('approver') or ''),
										policy=policy)
				out = self.wait(approvals)
				if out['timed_out']:
					out['approved'] = str(on_timeout or 'reject').lower() == 'approve'
				decisions.append(_to(out, str(item.get('approver') or '')))
				if not out['approved']:
					approved = False
					break
			return {'status': 'success', 'group_id': group_id, 'policy': policy,
					'approved': approved and len(decisions) == len(items), 'decisions': decisions}

		created = [
			(str(it.get('approver') or ''), self.create(
				it.get('message') or 'Approval required', timeout_s=timeout_s,
				on_timeout=on_timeout, group_id=group_id,
				approver=str(it.get('approver') or ''), policy=policy))
			for it in items
		]
		if policy == 'first_response':
			deadline = (created[0][1].created_at + timeout_s) if items and timeout_s else None
			winner = None
			while winner is None:
				for approver, approvals in created:
					self._refresh(approvals)
					if approvals.decision is not None:
						winner = (approver, approvals)
						break
				if winner is None:
					if deadline is not None and time.time() >= deadline:
						break
					time.sleep(0.05)
			decisions = []
			approved = False
			for approver, approvals in created:
				self._refresh(approvals)
				if winner is not None and approvals.id == winner[1].id:
					approved = bool(approvals.decision)
					decisions.append({'approval_id': approvals.id, 'approver': approver,
									  'approved': approved, 'timed_out': False})
				elif approvals.decision is not None:
					decisions.append({'approval_id': approvals.id, 'approver': approver,
									  'approved': bool(approvals.decision), 'timed_out': False})
				else:
					with self._lock:
						self._modify(
							"UPDATE approvals SET status = 'timed_out' WHERE id = ? AND status = 'pending'",
							"UPDATE approvals SET status = 'timed_out' WHERE id = %s AND status = 'pending'",
							(approvals.id,),
						)
						self._events.pop(approvals.id, None)
					decisions.append({'approval_id': approvals.id, 'approver': approver,
									  'approved': None, 'timed_out': True})
			if winner is None:
				approved = str(on_timeout or 'reject').lower() == 'approve'
			return {'status': 'success', 'group_id': group_id, 'policy': policy,
					'approved': approved, 'decisions': decisions}

		# parallel: wait for every created approval
		approved = True
		for approver, approvals in created:
			out = self.wait(approvals)
			if out['timed_out']:
				out['approved'] = str(on_timeout or 'reject').lower() == 'approve'
			if not out['approved']:
				approved = False
			decisions.append(_to(out, approver))
		return {'status': 'success', 'group_id': group_id, 'policy': policy,
				'approved': approved, 'decisions': decisions}

	def decide(self, approval_id: str, approve: bool) -> bool:
		with self._lock:
			changed = self._modify(
				"UPDATE approvals SET decision = ?, decided_at = ?, status = ? WHERE id = ? AND status = 'pending'",
				"UPDATE approvals SET decision = %s, decided_at = %s, status = %s WHERE id = %s AND status = 'pending'",
				(1 if approve else 0, time.time(), 'approved' if approve else 'rejected', str(approval_id or '')),
			) > 0
			event = self._events.get(str(approval_id or ''))
		if event is not None:
			event.set()
		return changed

	def _rows(self, where: str, limit: int | None = None) -> list[dict]:
		sql = f'SELECT * FROM approvals {where} ORDER BY created_at DESC'
		if limit:
			sql += f' LIMIT {int(limit)}'
		rows = self._query(sql, sql)
		now = time.time()
		out = []
		for d in rows:
			d['decision'] = None if d['decision'] is None else bool(d['decision'])
			d['enabled'] = d['status'] == 'pending'
			d['age_s'] = round(now - float(d['created_at']), 1)
			out.append(d)
		return out

	def pending(self) -> list[dict]:
		return self._rows("WHERE status = 'pending'")

	def recent(self, limit: int = 20) -> list[dict]:
		return self._rows("WHERE status != 'pending'", limit=limit)

	def get(self, approval_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM approvals WHERE id = ?', 'SELECT * FROM approvals WHERE id = %s',
			(str(approval_id or ''),))
		if d is None:
			return None
		d['decision'] = None if d['decision'] is None else bool(d['decision'])
		return d


_store_lock = threading.Lock()


def get_approval_store() -> ApprovalStore:
	# PG cutover mirrors ApprovalStore.__init__ gating: THUON_APPROVALS_DB
	# or a data-dir env override pins the SQLite path singleton.
	land_as_pg = (not os.environ.get('THUON_APPROVALS_DB')
				  and not os.environ.get('THUON_DATA_DIR')
				  and not os.environ.get('THUON_CHAT_DATA_DIR'))
	if land_as_pg:
		from core.pg_runtime import pg_enabled

		if pg_enabled():
			store = getattr(get_approval_store, '_instance', None)
			if store is None or not store._pg:
				with _store_lock:
					store = getattr(get_approval_store, '_instance', None)
					if store is None or not store._pg:
						store = ApprovalStore()
						get_approval_store._instance = store  # type: ignore[attr-defined]
			return store
	path = _default_db_path()
	store = getattr(get_approval_store, '_instance', None)
	if store is None or store._pg or store.db_path != path:
		with _store_lock:
			store = getattr(get_approval_store, '_instance', None)
			if store is None or store._pg or store.db_path != path:
				store = ApprovalStore(path)
				get_approval_store._instance = store  # type: ignore[attr-defined]
	return store
