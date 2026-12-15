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
	def __init__(self, db_path: Path | None = None):
		self.db_path = Path(db_path) if db_path else _default_db_path()
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		self._events: dict[str, threading.Event] = {}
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

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		return conn

	def _notify(self, approval: Approval) -> None:
		try:
			from core.notification_bus import get_notification_bus

			get_notification_bus().publish(
				'approval_requested', approval.message,
				body=f'Approval {approval.id} — decide at /approvals',
				url='/approvals',
			)
		except Exception:
			pass  # notifications are best-effort; the wait still works
		try:
			from core.telegram import approval_keyboard, configured as _tg_configured, default_chat_id, send_message

			if _tg_configured() and default_chat_id():
				# Async: a slow Telegram API (30s timeout) must not stall
				# create() or the pipeline thread waiting on this approval.
				def _send() -> None:
					try:
						result = send_message(f'Approval needed: {approval.message}\n{approval.id}',
						                      reply_markup=approval_keyboard(approval.id))
						if result.get('status') != 'success':
							import logging

							logging.getLogger('thuon.approvals').warning(
								'Telegram approval notify failed for %s: %s', approval.id, result.get('error'))
					except Exception as exc:
						import logging

						logging.getLogger('thuon.approvals').warning('Telegram approval notify raised: %s', exc)

				threading.Thread(target=_send, daemon=True, name=f'tg-notify-{approval.id}').start()
		except Exception:
			pass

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
			with self._connect() as conn:
				conn.execute(
					'INSERT INTO approvals (id, message, created_at, timeout_s, on_timeout, decision, decided_at, group_id, approver, policy, status) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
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
			with self._connect() as conn:
				conn.execute(
					'INSERT INTO approval_rules (id, capability, method, scope, expires_at, created_at) '
					'VALUES (?, ?, ?, ?, ?, ?)',
					(rule_id, str(capability), str(method or ''), str(scope or ''), expires, time.time()))
		return self._rule_row(rule_id) or {}

	def _rule_row(self, rule_id: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM approval_rules WHERE id = ?', (str(rule_id),)).fetchone()
		return dict(row) if row else None

	def find_rule(self, capability: str, method: str = '') -> dict | None:
		"""Exact-method rule wins over the capability wildcard; expired
		rules are ignored (and pruned lazily on read)."""
		now = time.time()
		with self._connect() as conn:
			conn.execute('DELETE FROM approval_rules WHERE expires_at > 0 AND expires_at <= ?', (now,))
			row = conn.execute(
				'SELECT * FROM approval_rules WHERE capability = ? AND method = ? '
				'ORDER BY created_at DESC LIMIT 1', (str(capability), str(method or ''))).fetchone()
			if row is None and method:
				row = conn.execute(
					'SELECT * FROM approval_rules WHERE capability = ? AND method = ? '
					'ORDER BY created_at DESC LIMIT 1', (str(capability), '')).fetchone()
		return dict(row) if row else None

	def list_rules(self) -> list[dict]:
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(
				'SELECT * FROM approval_rules ORDER BY created_at').fetchall()]

	def delete_rule(self, rule_id: str) -> bool:
		with self._lock:
			with self._connect() as conn:
				cur = conn.execute('DELETE FROM approval_rules WHERE id = ?', (str(rule_id),))
				return cur.rowcount > 0

	def _refresh(self, approval: Approval) -> Approval:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM approvals WHERE id = ?', (approval.id,)).fetchone()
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
				with self._connect() as conn:
					conn.execute(
						"UPDATE approvals SET status = 'timed_out' WHERE id = ? AND status = 'pending'",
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
						with self._connect() as conn:
							conn.execute(
								"UPDATE approvals SET status = 'timed_out' WHERE id = ? AND status = 'pending'",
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
			with self._connect() as conn:
				cur = conn.execute(
					"UPDATE approvals SET decision = ?, decided_at = ?, status = ? WHERE id = ? AND status = 'pending'",
					(1 if approve else 0, time.time(), 'approved' if approve else 'rejected', str(approval_id or '')),
				)
				changed = cur.rowcount > 0
			event = self._events.get(str(approval_id or ''))
		if event is not None:
			event.set()
		return changed

	def _rows(self, where: str, limit: int | None = None) -> list[dict]:
		sql = f'SELECT * FROM approvals {where} ORDER BY created_at DESC'
		if limit:
			sql += f' LIMIT {int(limit)}'
		with self._connect() as conn:
			rows = conn.execute(sql).fetchall()
		now = time.time()
		out = []
		for row in rows:
			d = dict(row)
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
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM approvals WHERE id = ?', (str(approval_id or ''),)).fetchone()
		if row is None:
			return None
		d = dict(row)
		d['decision'] = None if d['decision'] is None else bool(d['decision'])
		return d


_store_lock = threading.Lock()


def get_approval_store() -> ApprovalStore:
	path = _default_db_path()
	store = getattr(get_approval_store, '_instance', None)
	if store is None or store.db_path != path:
		with _store_lock:
			store = getattr(get_approval_store, '_instance', None)
			if store is None or store.db_path != path:
				store = ApprovalStore(path)
				get_approval_store._instance = store  # type: ignore[attr-defined]
	return store
