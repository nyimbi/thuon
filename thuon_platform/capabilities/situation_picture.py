# capabilities/situation_picture.py
"""Situation picture + advisory learning (adopted from PersonalOS concepts).

Aggregates local signals — pending approvals, failed runs, due/overdue
schedules, overdue tasks, unconfigured connectors — into one prioritised
picture with a human-readable summary. Advisories are deduped by
fingerprint, persisted, and their acceptance rate per kind is tracked
(EMA-style) so repeated dismissals demote a kind and accepts promote it.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path


def _db_path() -> Path:
	override = os.environ.get('THUON_SITUATION_DB', '')
	if override:
		return Path(override)
	import re as _re

	from core.chat_store import data_dir

	env_name = _re.sub(r'[^A-Za-z0-9_-]', '', str(os.environ.get('THUON_ENV') or '').strip())
	fname = f'situation.{env_name}.db' if env_name and env_name != 'default' else 'situation.db'
	return data_dir() / fname


from core.pg_runtime import PgDualMixin


class SituationStore(PgDualMixin):
	_pg_schema = 'situation'

	def __init__(self, db_path: Path | None = None, pg_uri: str | None = None,
				 runtime=None):
		# THUON_SITUATION_DB env pin keeps sqlite (test isolation).
		if not os.environ.get('THUON_SITUATION_DB'):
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
					'CREATE TABLE IF NOT EXISTS suggestions (id TEXT PRIMARY KEY, '
					'fingerprint TEXT NOT NULL, kind TEXT NOT NULL, message TEXT NOT NULL, '
					"priority DOUBLE PRECISION NOT NULL DEFAULT 50, "
					"status TEXT NOT NULL DEFAULT 'proposed', "
					"action_json TEXT NOT NULL DEFAULT '{}', "
					'created_at DOUBLE PRECISION NOT NULL, decided_at DOUBLE PRECISION)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_sugg_fp ON suggestions(fingerprint, status)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS kind_stats (kind TEXT PRIMARY KEY, '
					'accepted INTEGER NOT NULL DEFAULT 0, dismissed INTEGER NOT NULL DEFAULT 0)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS watermarks (source TEXT PRIMARY KEY, '
					'last_seen DOUBLE PRECISION NOT NULL DEFAULT 0)')
				conn.commit()
			for _t in ('suggestions', 'kind_stats', 'watermarks'):
				self._import_legacy_tables([_t], _t, self.db_path)
		else:
			self._connect().executescript(
				"""
				CREATE TABLE IF NOT EXISTS suggestions (
					id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, kind TEXT NOT NULL,
					message TEXT NOT NULL, priority REAL NOT NULL DEFAULT 50,
					status TEXT NOT NULL DEFAULT 'proposed', action_json TEXT NOT NULL DEFAULT '{}',
					created_at REAL NOT NULL, decided_at REAL
				);
				CREATE INDEX IF NOT EXISTS idx_sugg_fp ON suggestions(fingerprint, status);
				CREATE TABLE IF NOT EXISTS kind_stats (
					kind TEXT PRIMARY KEY, accepted INTEGER NOT NULL DEFAULT 0,
					dismissed INTEGER NOT NULL DEFAULT 0
				);
				CREATE TABLE IF NOT EXISTS watermarks (
					source TEXT PRIMARY KEY, last_seen REAL NOT NULL DEFAULT 0
				);
				"""
			)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		return conn

	def _rate_kind(self, kind: str) -> float:
		row = self._query_one(
			'SELECT accepted, dismissed FROM kind_stats WHERE kind = ?',
			'SELECT accepted, dismissed FROM kind_stats WHERE kind = %s', (kind,))
		if row is None or (row['accepted'] + row['dismissed']) == 0:
			return 0.5
		return row['accepted'] / (row['accepted'] + row['dismissed'])

	def suggest(self, kind: str, fingerprint: str, message: str, base_priority: float, action: dict | None = None) -> dict:
		"""Create-or-refresh a proposed advisory; returns the row as dict
		with effective priority adjusted by this kind's acceptance rate."""
		with self._lock:
			rate = self._rate_kind(kind)
			effective = round(min(100.0, float(base_priority) * (0.5 + rate)), 1)
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute(
						"SELECT * FROM suggestions WHERE fingerprint = %s AND status = 'proposed'",
						(fingerprint,))
					existing = cur.fetchone()
					cols = [d.name for d in cur.description] if existing else []
					existing_d = dict(zip(cols, existing, strict=False)) if existing else None
					if existing_d:
						cur.execute(
							'UPDATE suggestions SET message = %s, priority = %s, action_json = %s WHERE id = %s',
							(message, effective, json.dumps(action or {}, default=str), existing_d['id']))
						sid = existing_d['id']
					else:
						sid = 'sugg-' + hashlib.sha256(fingerprint.encode()).hexdigest()[:12]
						cur.execute(
							'INSERT INTO suggestions (id, fingerprint, kind, message, priority, status, action_json, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
							(sid, fingerprint, kind, message, effective, 'proposed',
							 json.dumps(action or {}, default=str), time.time()))
					conn.commit()
				row = self._query_one(
					'SELECT * FROM suggestions WHERE id = ?', 'SELECT * FROM suggestions WHERE id = %s',
					(sid,))
			else:
				with self._connect() as conn:
					existing = conn.execute(
						"SELECT * FROM suggestions WHERE fingerprint = ? AND status = 'proposed'",
						(fingerprint,),
					).fetchone()
					if existing:
						conn.execute(
							'UPDATE suggestions SET message = ?, priority = ?, action_json = ? WHERE id = ?',
							(message, effective, json.dumps(action or {}, default=str), existing['id']),
						)
						sid = existing['id']
					else:
						sid = 'sugg-' + hashlib.sha256(fingerprint.encode()).hexdigest()[:12]
						conn.execute(
							'INSERT INTO suggestions (id, fingerprint, kind, message, priority, status, action_json, created_at) VALUES (?,?,?,?,?,?,?,?)',
							(sid, fingerprint, kind, message, effective, 'proposed',
							 json.dumps(action or {}, default=str), time.time()),
						)
					row = conn.execute('SELECT * FROM suggestions WHERE id = ?', (sid,)).fetchone()
					row = dict(row) if row else {}
			d = dict(row)
			d['action'] = json.loads(d.pop('action_json') or '{}')
			d['acceptance_rate'] = round(rate, 3)
			return d

	def decide(self, suggestion_id: str, accepted: bool) -> bool:
		with self._lock:
			row = self._query_one(
				'SELECT kind, status FROM suggestions WHERE id = ?',
				'SELECT kind, status FROM suggestions WHERE id = %s',
				(str(suggestion_id or ''),))
			if row is None or row['status'] != 'proposed':
				return False
			self._modify(
				'UPDATE suggestions SET status = ?, decided_at = ? WHERE id = ?',
				'UPDATE suggestions SET status = %s, decided_at = %s WHERE id = %s',
				('accepted' if accepted else 'dismissed', time.time(), str(suggestion_id)),
			)
			col = 'accepted' if accepted else 'dismissed'
			self._modify(
				f'INSERT INTO kind_stats (kind, accepted, dismissed) VALUES (?, ?, ?) '
				f'ON CONFLICT(kind) DO UPDATE SET {col} = {col} + 1',
				f'INSERT INTO kind_stats (kind, accepted, dismissed) VALUES (%s, %s, %s) '
				f'ON CONFLICT (kind) DO UPDATE SET {col} = kind_stats.{col} + 1',
				(row['kind'], 1 if accepted else 0, 0 if accepted else 1),
			)
		return True

	def list_suggestions(self, status: str = 'proposed', limit: int = 50) -> list[dict]:
		if status == 'all':
			rows = self._query(
				'SELECT * FROM suggestions ORDER BY priority DESC, created_at DESC LIMIT ?',
				'SELECT * FROM suggestions ORDER BY priority DESC, created_at DESC LIMIT %s',
				(int(limit),))
		else:
			rows = self._query(
				'SELECT * FROM suggestions WHERE status = ? ORDER BY priority DESC, created_at DESC LIMIT ?',
				'SELECT * FROM suggestions WHERE status = %s ORDER BY priority DESC, created_at DESC LIMIT %s',
				(status, int(limit)))
		out = []
		for d in rows:
			d['action'] = json.loads(d.pop('action_json') or '{}')
			out.append(d)
		return out

	def watermark(self, source: str, seen_ts: float) -> float:
		with self._lock:
			row = self._query_one(
				'SELECT last_seen FROM watermarks WHERE source = ?',
				'SELECT last_seen FROM watermarks WHERE source = %s', (source,))
			prev = float(row['last_seen']) if row else 0.0
			self._modify(
				'INSERT INTO watermarks (source, last_seen) VALUES (?, ?) ON CONFLICT(source) DO UPDATE SET last_seen = excluded.last_seen',
				'INSERT INTO watermarks (source, last_seen) VALUES (%s, %s) ON CONFLICT (source) DO UPDATE SET last_seen = EXCLUDED.last_seen',
				(source, max(prev, float(seen_ts or 0))),
			)
		return prev


def _signals(window_hours: float) -> tuple[list[dict], dict]:
	"""Collect raw advisory candidates + per-source watermark maxima."""
	now = time.time()
	candidates: list[dict] = []
	watermarks: dict[str, float] = {}

	def _note(source: str, ts):
		try:
			watermarks[source] = max(watermarks[source], float(ts or 0))
		except Exception:
			pass

	try:
		from core.approvals import get_approval_store

		for item in get_approval_store().pending():
			age = now - float(item.get('created_at') or now)
			candidates.append({
				'kind': 'approval_waiting', 'fingerprint': f"approval:{item.get('id')}",
				'message': f"Approval waiting {int(age // 60)}m: {item.get('message')}",
				'priority': 90 if age > 3600 else 70,
				'action': {'type': 'open', 'url': '/approvals'}})
			_note('approvals', item.get('created_at'))
	except Exception:
		pass

	try:
		from core.pipeline_checkpoint_store import get_checkpoint_store

		for run in get_checkpoint_store().list_runs(status='failed', limit=10):
			candidates.append({
				'kind': 'run_failed', 'fingerprint': f"run:{run.get('id')}",
				'message': f"Pipeline {run.get('pipeline_name')} failed: {str(run.get('error') or '')[:120]}",
				'priority': 80, 'action': {'type': 'open', 'url': f"/pipelines/runs/{run.get('id')}"}})
			_note('failed_runs', run.get('updated_at') or run.get('started_at'))
	except Exception:
		pass

	try:
		from core.job_scheduler import JobStore

		horizon = now + float(window_hours or 24) * 3600
		for job in JobStore().list():
			if not job.get('enabled'):
				continue
			nxt = job.get('next_run_at')
			if nxt is None:
				continue
			if nxt < now:
				candidates.append({
					'kind': 'schedule_overdue', 'fingerprint': f"job:{job.get('id')}:{int(nxt)}",
					'message': f"Schedule overdue: {job.get('name')} ({job.get('schedule')})",
					'priority': 85, 'action': {'type': 'open', 'url': '/pipelines'}})
			elif nxt <= horizon:
				candidates.append({
					'kind': 'schedule_soon', 'fingerprint': f"job:{job.get('id')}:{int(nxt)}",
					'message': f"Due soon: {job.get('name')} ({job.get('schedule')})",
					'priority': 50, 'action': {'type': 'open', 'url': '/pipelines'}})
			_note('schedules', nxt)
	except Exception:
		pass

	try:
		from core.task_store import get_task_store

		store = get_task_store()
		overdue = store.overdue()
		if overdue:
			candidates.append({
				'kind': 'tasks_overdue', 'fingerprint': f"tasks:overdue:{len(overdue)}",
				'message': f"{len(overdue)} overdue task(s), first: {overdue[0].get('title')}",
				'priority': min(95, 60 + len(overdue) * 5), 'action': {'type': 'open', 'url': '/tasks'}})
			for t in overdue:
				_note('tasks', t.get('updated_at') or t.get('created_at'))
		today = store.due_today()
		if today:
			candidates.append({
				'kind': 'tasks_today', 'fingerprint': f"tasks:today:{len(today)}",
				'message': f"{len(today)} task(s) due today",
				'priority': 55, 'action': {'type': 'open', 'url': '/tasks'}})
	except Exception:
		pass

	try:
		from core.connectors import GoogleWorkspace, MicrosoftGraph, SlackApi, ZoomClient, build_connector_catalog
		from core.bundle import app_root

		conn_path = app_root() / 'data' / 'connectors.json'
		entries = json.loads(conn_path.read_text(encoding='utf-8')) if conn_path.is_file() else []
		statuses = {
			'google_workspace': GoogleWorkspace().status(),
			'microsoft_graph': MicrosoftGraph().status(),
			'slack_api': SlackApi().status(),
			'zoom_meetings': ZoomClient().status(),
		}
		merged = build_connector_catalog(entries, {k: {'configured': bool(v.get('configured'))} for k, v in statuses.items()})
		waiting = [c['id'] for c in merged if c.get('capability') and not c.get('configured')]
		if waiting:
			candidates.append({
				'kind': 'connector_unconfigured',
				'fingerprint': 'connectors:unconfigured:' + ','.join(sorted(waiting)),
				'message': f"{len(waiting)} connector(s) available but not signed in: {', '.join(waiting[:6])}",
				'priority': 30, 'action': {'type': 'open', 'url': '/connectors'}})
	except Exception:
		pass

	try:
		from datetime import date as _date

		from capabilities.decision_log import DecisionStore
		from core.obligations import ObligationStore

		today_iso = _date.today().isoformat()
		horizon_iso = _date.fromordinal(_date.today().toordinal()
										+ int(float(window_hours or 24) // 24) + 1).isoformat()
		obl_store = ObligationStore()
		for ob in obl_store.sweep_lapsed(today_iso):
			candidates.append({
				'kind': 'obligation_lapsed', 'fingerprint': f"obligation:{ob.get('id')}",
				'message': f"Obligation lapsed: {ob.get('title')} (due {ob.get('due_date') or ob.get('grace_until')})",
				'priority': 90, 'action': {'type': 'open', 'url': '/strategy'}})
			_note('obligations', ob.get('created_at'))
		for ob in obl_store.open_obligations():
			due = str(ob.get('due_date') or '')
			if due and due < today_iso:
				candidates.append({
					'kind': 'obligation_overdue', 'fingerprint': f"obligation:{ob.get('id')}",
					'message': f"Obligation overdue: {ob.get('title')} (due {due})",
					'priority': 70, 'action': {'type': 'open', 'url': '/strategy'}})
			_note('obligations', ob.get('created_at'))
		for dec in DecisionStore().list(status='open', limit=200):
			review_at = str(dec.get('review_at') or '')[:10]
			if review_at and review_at <= horizon_iso:
				candidates.append({
					'kind': 'decision_review_due',
					'fingerprint': f"decision:{dec.get('id')}",
					'message': f"Decision review {'due' if review_at <= today_iso else 'coming'} {review_at}: {str(dec.get('decision') or '')[:80]}",
					'priority': 85 if review_at <= today_iso else 60,
					'action': {'type': 'open', 'url': '/strategy'}})
			_note('decisions', dec.get('created_at'))
	except Exception:
		pass

	try:
		from core.meeting_followthrough import MeetingFollowthroughStore

		for act in MeetingFollowthroughStore().radar(days=0)['overdue']:
			candidates.append({
				'kind': 'action_overdue',
				'fingerprint': f"followthrough:{act.get('id')}",
				'message': (f"Follow-through overdue: {act.get('text')} "
							f"(owner {act.get('owner') or 'unassigned'}, "
							f"due {act.get('due_date')}, "
							f"from {act.get('meeting_title') or 'a meeting'})"),
				'priority': 70,
				'action': {'type': 'open', 'url': '/capability/meeting_followthrough'}})
			_note('followthrough', act.get('created_at'))
	except Exception:
		pass

	try:
		from core.proactive_scan import ProactiveScanStore

		latest = ProactiveScanStore().latest()
		if latest:
			sev_priority = {'high': 85, 'warning': 65, 'info': 40}
			for finding in latest.get('findings') or []:
				kind = str(finding.get('kind') or 'finding')
				candidates.append({
					'kind': f'proactive_{kind}',
					'fingerprint': f"proactive:{kind}:{finding.get('message')}"[:160],
					'message': f"Proactive scan: {finding.get('message')}",
					'priority': sev_priority.get(str(finding.get('severity') or 'info'), 40),
					'action': {'type': 'open', 'url': '/capability/proactive_scan'}})
				_note('proactive_scan', latest.get('created_at'))
	except Exception:
		pass

	try:
		from core.agent_terminal import get_agent_terminal_manager

		manager = get_agent_terminal_manager()
		waiting_sessions = [
			s for s in manager.list_sessions()
			if str(s.get('state') or '').lower() in ('waiting', 'waiting_user', 'awaiting_input', 'blocked')
		]
		for s in waiting_sessions:
			candidates.append({
				'kind': 'terminal_waiting', 'fingerprint': f"session:{s.get('id')}",
				'message': f"Terminal session waiting: {s.get('label') or s.get('id')}",
				'priority': 75, 'action': {'type': 'open', 'url': '/capability/agent_terminal'}})
			_note('terminals', s.get('updated_at'))
	except Exception:
		pass

	return candidates, watermarks


class SituationPictureCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def build(self, window_hours: int = 24) -> dict:
		store = SituationStore()
		candidates, watermarks = _signals(float(window_hours or 24))
		advisories = []
		for cand in candidates:
			advisories.append(store.suggest(
				cand['kind'], cand['fingerprint'], cand['message'], cand['priority'], cand.get('action')))
		new_since = {}
		for source, latest in watermarks.items():
			new_since[source] = store.watermark(source, latest)
		advisories.sort(key=lambda a: -float(a.get('priority') or 0))
		lines = [f"Situation: {len(advisories)} advisory(ies)"]
		for a in advisories[:10]:
			lines.append(f"- [{a['priority']}] {a['message']}")
		return {
			'status': 'success', 'advisories': advisories, 'count': len(advisories),
			'summary': '\n'.join(lines), 'watermarks': watermarks, 'new_since': new_since,
			'window_hours': float(window_hours or 24),
		}

	def decide(self, suggestion_id: str = '', accepted: str = 'true') -> dict:
		ok = SituationStore().decide(str(suggestion_id or ''), str(accepted or '').strip().lower() in ('true', '1', 'yes'))
		return {'status': 'success' if ok else 'error', 'decided': ok, 'suggestion_id': str(suggestion_id or '')}

	def list_suggestions(self, status: str = 'proposed') -> dict:
		rows = SituationStore().list_suggestions(status=str(status or 'proposed'))
		return {'status': 'success', 'suggestions': rows, 'count': len(rows)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'situation_picture': {'description': 'Fused situation picture + advisory learning: aggregates approvals, failed runs, '
	                'due schedules, overdue tasks, unconfigured connectors and waiting terminals into '
	                'prioritised advisories (deduped, acceptance-tracked).',
	 'method': 'build',
	 'params': [{'name': 'window_hours',
	             'type': 'int',
	             'required': False,
	             'default': 24,
	             'description': 'Schedule lookahead window in hours'}],
	 'deps': [],
	 'module': 'capabilities.situation_picture',
	 'class': 'SituationPictureCap',
	 'category': 'research',
	 'builder': True,
	 'effects': 'write'},
}
