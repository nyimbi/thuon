# core/agent_terminal.py
"""
Agent terminal manager: spawn, watch, drive and resume coding-agent
sessions from Thuon, on a tmux substrate.

Design (from docs/research/agent-terminal-management/):
- Uniform terminal adapter over tmux (F-AGENTTERM-05): sessions survive
  client disconnect, die with the tmux server; the manager owns the
  registry and resume logic (F-AGENTTERM-06/18).
- Bounded persistent scrollback (5,000 lines / 8 MiB, T3's bound) stored
  server-side; capture via capture-pane snapshots.
- Worktree-per-session for code agents (F-AGENTTERM-15) — isolation of
  edits, never presented as confinement (F-AGENTTERM-16).
- Harness resume commands recorded at spawn (Claude --resume, Codex
  exec resume, Goose -r) so `resume` continues the same conversation.
- Structured events (e.g. Claude hooks POSTed to /events) update state:
  Stop -> idle, PermissionRequest -> waiting (F-AGENTTERM-08).

tmux runs on an isolated socket (-L thuon-agents) so Thuon sessions never
collide with the user's own tmux server.
"""

import io
import json
import os
import re
import shlex
import sqlite3
import subprocess
import threading
import time
import uuid
import zipfile
from pathlib import Path

from core.chat_store import data_dir

_LOCK = threading.Lock()
_SOCKET = 'thoun-agents'
_MAX_LINES = 5000
_MAX_BYTES = 8 * 1024 * 1024
_SENSITIVE_RE = re.compile(r'(API[_-]?KEY|SECRET|TOKEN|PASSWORD|PASSWD)', re.I)
_PRESETS: dict[str, list[str]] = {
	'shell': [],  # resolved from $SHELL at spawn time
	'zsh': ['zsh'],
	'bash': ['bash'],
	'claude': ['claude'],
	'codex': ['codex'],
	'opencode': ['opencode'],
	'kimi': ['kimi'],
	'pi': ['pi'],
	'qwen': ['qwen'],
	'gemini': ['gemini'],
	'copilot': ['copilot'],
	'crush': ['crush'],
	'aider': ['aider'],
	'goose': ['goose'],
}


def _new_id() -> str:
	return f'at-{uuid.uuid4().hex[:10]}'


def _resume_command(kind: str, command: list[str], harness_session_id: str) -> list[str]:
	if not harness_session_id:
		return list(command)
	if kind == 'claude':
		return ['claude', '--resume', harness_session_id]
	if kind == 'codex':
		return ['codex', 'exec', 'resume', harness_session_id]
	if kind == 'goose':
		return [*command, '-r']
	return list(command)


class _SubprocessRunner:
	def run(self, args: list[str], timeout: int = 30) -> tuple[int, str, str]:
		try:
			proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
		except subprocess.TimeoutExpired:
			return 124, '', f'timed out after {timeout}s: {args[0] if args else "?"}'
		except OSError as exc:
			return 127, '', str(exc)
		return proc.returncode, proc.stdout or '', proc.stderr or ''


from core.pg_runtime import PgDualMixin


class AgentTerminalManager(PgDualMixin):
	_pg_schema = 'agents'
	def __init__(self, db_path: Path | None = None, runner=None, worktrees_root: Path | None = None,
				 pg_uri: str | None = None, runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		root = data_dir()
		self.db_path = Path(db_path) if db_path else root / 'agent_terminals.db'
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self.worktrees_root = Path(worktrees_root) if worktrees_root else root / 'agent_worktrees'
		# Logs sit next to the DB so test managers (tmp db) stay isolated.
		self.logs_root = self.db_path.parent / 'agent_logs'
		self.runner = runner or _SubprocessRunner()
		self._seen: dict[str, tuple[str, float]] = {}
		self._last_auto: dict[str, float] = {}
		self._goal_handled: dict[str, str] = {}
		self._wait_notified: dict[str, str] = {}
		self._goal_notified: dict[str, str] = {}
		self._rule_seen: dict[tuple[str, str], tuple[str, float]] = {}
		self._supervisor_seen: dict[str, str] = {}
		self._proactive_seen: dict[str, str] = {}
		self._supervising: set[str] = set()
		self.interviewer_fn = None  # injectable interviewer for tests: fn(context)->dict
		self.supervisor_fn = None  # injectable decision fn for tests: fn(context)->dict
		self.critic_fn = None  # injectable critic fn for tests: fn(context+proposed)->dict
		self.plan_reviewer_fn = None  # injectable plan reviewer for tests: fn(context)->dict
		self._plan_reviewing: set[str] = set()
		self.spec_reviewer_fn = None  # injectable PRD reviewer for tests: fn(context)->dict
		self._spec_reviewing: set[str] = set()
		self.competitive_research_fn = None  # injectable: fn(rec, intent, level)->dict
		self.domain_research_fn = None  # injectable: fn(rec, intent, level)->dict
		self._comp_researching: set[str] = set()
		self._supervisor_llm = None
		self._supervisor_llm_model = ''
		self._dispatch_lock = threading.Lock()  # guards _supervising check-add and LLM selection
		self._watcher_started = False
		self._init_schema()

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path))
		conn.row_factory = sqlite3.Row
		return conn

	def _init_pg_schema(self) -> None:
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(
				'CREATE TABLE IF NOT EXISTS agent_sessions (id TEXT PRIMARY KEY, '
				"label TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'shell', "
				"command TEXT NOT NULL DEFAULT '[]', resume_command TEXT NOT NULL DEFAULT '[]', "
				"cwd TEXT NOT NULL DEFAULT '', worktree_path TEXT NOT NULL DEFAULT '', "
				"branch TEXT NOT NULL DEFAULT '', tmux_name TEXT NOT NULL DEFAULT '', "
				'cols INTEGER NOT NULL DEFAULT 80, rows INTEGER NOT NULL DEFAULT 24, '
				"project_id TEXT NOT NULL DEFAULT '', harness_session_id TEXT NOT NULL DEFAULT '', "
				"state TEXT NOT NULL DEFAULT 'running', scrollback TEXT NOT NULL DEFAULT '', "
				"events TEXT NOT NULL DEFAULT '[]', created_at DOUBLE PRECISION NOT NULL, "
				'updated_at DOUBLE PRECISION NOT NULL, '
				'auto_continue INTEGER NOT NULL DEFAULT 0, '
				"auto_continue_text TEXT NOT NULL DEFAULT 'continue', "
				'auto_resume_goal INTEGER NOT NULL DEFAULT 1, '
				'idle_seconds INTEGER NOT NULL DEFAULT 20, '
				"log_path TEXT NOT NULL DEFAULT '', pinned INTEGER NOT NULL DEFAULT 0, "
				'archived INTEGER NOT NULL DEFAULT 0, deleted_at DOUBLE PRECISION NOT NULL DEFAULT 0, '
				'last_output_at DOUBLE PRECISION NOT NULL DEFAULT 0, '
				'auto_resume_dead INTEGER NOT NULL DEFAULT 0, '
				'stalled_seconds INTEGER NOT NULL DEFAULT 180, '
				'max_auto_per_hour INTEGER NOT NULL DEFAULT 20, '
				f"socket_name TEXT NOT NULL DEFAULT '{_SOCKET}', "
				'supervisor_enabled INTEGER NOT NULL DEFAULT 0, '
				'supervisor_threshold DOUBLE PRECISION NOT NULL DEFAULT 0.75, '
				'supervisor_dry_run INTEGER NOT NULL DEFAULT 0, '
				"supervisor_model TEXT NOT NULL DEFAULT '', "
				'supervisor_proactive INTEGER NOT NULL DEFAULT 1, '
				'plan_first INTEGER NOT NULL DEFAULT 0, '
				'plan_max_rounds INTEGER NOT NULL DEFAULT 3, '
				'plan_ready_threshold DOUBLE PRECISION NOT NULL DEFAULT 0.75, '
				'spec_first INTEGER NOT NULL DEFAULT 0, '
				'spec_max_rounds INTEGER NOT NULL DEFAULT 4, '
				'spec_ready_threshold DOUBLE PRECISION NOT NULL DEFAULT 0.8, '
				"competitive_research_level TEXT NOT NULL DEFAULT 'deep', "
				"domain_research_level TEXT NOT NULL DEFAULT 'deep')")
			cur.execute(
				'CREATE TABLE IF NOT EXISTS agent_meta (key TEXT PRIMARY KEY, '
				"value TEXT NOT NULL DEFAULT '')")
			cur.execute(
				'CREATE TABLE IF NOT EXISTS launch_templates (id TEXT PRIMARY KEY, '
				"name TEXT NOT NULL DEFAULT '', project_id TEXT NOT NULL DEFAULT '', "
				"payload TEXT NOT NULL DEFAULT '{}', is_default INTEGER NOT NULL DEFAULT 0, "
				'created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL)')
			cur.execute(
				'CREATE TABLE IF NOT EXISTS watcher_rules (id TEXT PRIMARY KEY, '
				"name TEXT NOT NULL DEFAULT '', scope_session_id TEXT NOT NULL DEFAULT '', "
				"pattern TEXT NOT NULL DEFAULT '', action TEXT NOT NULL DEFAULT 'notify', "
				"action_text TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1, "
				'cooldown_seconds INTEGER NOT NULL DEFAULT 60, created_at DOUBLE PRECISION NOT NULL)')
			cur.execute(
				'CREATE TABLE IF NOT EXISTS supervisor_log (id TEXT PRIMARY KEY, '
				'ts DOUBLE PRECISION NOT NULL, session_id TEXT NOT NULL, '
				"model TEXT NOT NULL DEFAULT '', action TEXT NOT NULL DEFAULT 'none', "
				"outcome TEXT NOT NULL DEFAULT 'escalated', text TEXT NOT NULL DEFAULT '', "
				"key TEXT NOT NULL DEFAULT '', option_indexes TEXT NOT NULL DEFAULT '[]', "
				"choice_kind TEXT NOT NULL DEFAULT '', confidence DOUBLE PRECISION NOT NULL DEFAULT 0, "
				"reason TEXT NOT NULL DEFAULT '', blocked INTEGER NOT NULL DEFAULT 0)")
			cur.execute('CREATE INDEX IF NOT EXISTS idx_supervisor_log ON supervisor_log(session_id, ts DESC)')
			cur.execute(
				'CREATE TABLE IF NOT EXISTS session_intents (session_id TEXT PRIMARY KEY, '
				"philosophy TEXT NOT NULL DEFAULT '', customers TEXT NOT NULL DEFAULT '', "
				"goal TEXT NOT NULL DEFAULT '', deliverables TEXT NOT NULL DEFAULT '', "
				"constraints TEXT NOT NULL DEFAULT '', success_criteria TEXT NOT NULL DEFAULT '', "
				"autonomy TEXT NOT NULL DEFAULT 'standard', context TEXT NOT NULL DEFAULT '', "
				"transcript TEXT NOT NULL DEFAULT '[]', created_at DOUBLE PRECISION NOT NULL, "
				'updated_at DOUBLE PRECISION NOT NULL)')
			cur.execute(
				'CREATE TABLE IF NOT EXISTS intent_interviews (id TEXT PRIMARY KEY, '
				'session_id TEXT NOT NULL, '
				"transcript TEXT NOT NULL DEFAULT '[]', current_question TEXT NOT NULL DEFAULT '', "
				'done INTEGER NOT NULL DEFAULT 0, created_at DOUBLE PRECISION NOT NULL, '
				'updated_at DOUBLE PRECISION NOT NULL)')
			from typing import Any, cast

			for _tbl, _body_col, _path_col in (
					('session_plans', 'current_plan', 'plan_path'),
					('session_specs', 'current_spec', 'spec_path')):
				cur.execute(cast(Any,
					f'CREATE TABLE IF NOT EXISTS {_tbl} (session_id TEXT PRIMARY KEY, '
					f"status TEXT NOT NULL DEFAULT 'none', rounds INTEGER NOT NULL DEFAULT 0, "
					f"{_body_col} TEXT NOT NULL DEFAULT '', critiques TEXT NOT NULL DEFAULT '[]', "
					f"last_score DOUBLE PRECISION NOT NULL DEFAULT 0, "
					f"last_verdict TEXT NOT NULL DEFAULT '', last_digest TEXT NOT NULL DEFAULT '', "
					f"{_path_col} TEXT NOT NULL DEFAULT '', "
					f'created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL)'))
			for _tbl in ('domain_research', 'competitive_research'):
				cur.execute(cast(Any,
					f'CREATE TABLE IF NOT EXISTS {_tbl} (session_id TEXT PRIMARY KEY, '
					f"query TEXT NOT NULL DEFAULT '', level TEXT NOT NULL DEFAULT 'deep', "
					f"report TEXT NOT NULL DEFAULT '', sources TEXT NOT NULL DEFAULT '[]', "
					f"status TEXT NOT NULL DEFAULT '', path TEXT NOT NULL DEFAULT '', "
					f'created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL)'))
			cur.execute(
				'CREATE TABLE IF NOT EXISTS followups (id TEXT PRIMARY KEY, '
				'session_id TEXT NOT NULL, '
				"trigger TEXT NOT NULL DEFAULT 'after_seconds', pattern TEXT NOT NULL DEFAULT '', "
				"delay_seconds INTEGER NOT NULL DEFAULT 2, text TEXT NOT NULL DEFAULT '', "
				"action_kind TEXT NOT NULL DEFAULT 'prompt', template_id TEXT NOT NULL DEFAULT '', "
				'enabled INTEGER NOT NULL DEFAULT 1, done INTEGER NOT NULL DEFAULT 0, '
				'run_at DOUBLE PRECISION NOT NULL DEFAULT 0, created_at DOUBLE PRECISION NOT NULL)')
			conn.commit()
		for _t in ('agent_sessions', 'agent_meta', 'launch_templates', 'watcher_rules',
				   'supervisor_log', 'session_intents', 'intent_interviews', 'session_plans',
				   'session_specs', 'domain_research', 'competitive_research', 'followups'):
			self._import_legacy_tables([_t], _t, self.db_path)

	def _init_schema(self) -> None:
		if self._pg:
			self._init_pg_schema()
			return
		with _LOCK, self._connect() as conn:
			conn.executescript(
				"""
				CREATE TABLE IF NOT EXISTS agent_sessions (
					id TEXT PRIMARY KEY, label TEXT NOT NULL DEFAULT '',
					kind TEXT NOT NULL DEFAULT 'shell', command TEXT NOT NULL DEFAULT '[]',
					resume_command TEXT NOT NULL DEFAULT '[]',
					cwd TEXT NOT NULL DEFAULT '', worktree_path TEXT NOT NULL DEFAULT '',
					branch TEXT NOT NULL DEFAULT '', tmux_name TEXT NOT NULL DEFAULT '',
					cols INTEGER NOT NULL DEFAULT 80, rows INTEGER NOT NULL DEFAULT 24,
					project_id TEXT NOT NULL DEFAULT '', harness_session_id TEXT NOT NULL DEFAULT '',
					state TEXT NOT NULL DEFAULT 'running', scrollback TEXT NOT NULL DEFAULT '',
					events TEXT NOT NULL DEFAULT '[]',
					created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				"""
			)
			existing = {r[1] for r in conn.execute("PRAGMA table_info(agent_sessions)").fetchall()}
			for col, ddl in (
				('auto_continue', 'INTEGER NOT NULL DEFAULT 0'),
				('auto_continue_text', "TEXT NOT NULL DEFAULT 'continue'"),
				('auto_resume_goal', 'INTEGER NOT NULL DEFAULT 1'),
				('idle_seconds', 'INTEGER NOT NULL DEFAULT 20'),
				('log_path', "TEXT NOT NULL DEFAULT ''"),
				('pinned', 'INTEGER NOT NULL DEFAULT 0'),
				('archived', 'INTEGER NOT NULL DEFAULT 0'),
				('deleted_at', 'REAL NOT NULL DEFAULT 0'),
				('last_output_at', 'REAL NOT NULL DEFAULT 0'),
				('auto_resume_dead', 'INTEGER NOT NULL DEFAULT 0'),
				('stalled_seconds', 'INTEGER NOT NULL DEFAULT 180'),
				('max_auto_per_hour', 'INTEGER NOT NULL DEFAULT 20'),
				('socket_name', f"TEXT NOT NULL DEFAULT '{_SOCKET}'"),
				('supervisor_enabled', 'INTEGER NOT NULL DEFAULT 0'),
				('supervisor_threshold', 'REAL NOT NULL DEFAULT 0.75'),
				('supervisor_dry_run', 'INTEGER NOT NULL DEFAULT 0'),
				('supervisor_model', "TEXT NOT NULL DEFAULT ''"),
				('supervisor_proactive', 'INTEGER NOT NULL DEFAULT 1'),
				('plan_first', 'INTEGER NOT NULL DEFAULT 0'),
				('plan_max_rounds', 'INTEGER NOT NULL DEFAULT 3'),
				('plan_ready_threshold', 'REAL NOT NULL DEFAULT 0.75'),
				('spec_first', 'INTEGER NOT NULL DEFAULT 0'),
				('spec_max_rounds', 'INTEGER NOT NULL DEFAULT 4'),
				('spec_ready_threshold', 'REAL NOT NULL DEFAULT 0.8'),
				('competitive_research_level', "TEXT NOT NULL DEFAULT 'deep'"),
				('domain_research_level', "TEXT NOT NULL DEFAULT 'deep'"),
			):
				if col not in existing:
					conn.execute(f'ALTER TABLE agent_sessions ADD COLUMN {col} {ddl}')
			conn.executescript(
				"""
				CREATE TABLE IF NOT EXISTS agent_meta (
					key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT ''
				);
				CREATE TABLE IF NOT EXISTS launch_templates (
					id TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '',
					project_id TEXT NOT NULL DEFAULT '', payload TEXT NOT NULL DEFAULT '{}',
					is_default INTEGER NOT NULL DEFAULT 0,
					created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS watcher_rules (
					id TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '',
					scope_session_id TEXT NOT NULL DEFAULT '', pattern TEXT NOT NULL DEFAULT '',
					action TEXT NOT NULL DEFAULT 'notify', action_text TEXT NOT NULL DEFAULT '',
					enabled INTEGER NOT NULL DEFAULT 1, cooldown_seconds INTEGER NOT NULL DEFAULT 60,
					created_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS supervisor_log (
					id TEXT PRIMARY KEY, ts REAL NOT NULL, session_id TEXT NOT NULL,
					model TEXT NOT NULL DEFAULT '', action TEXT NOT NULL DEFAULT 'none',
					outcome TEXT NOT NULL DEFAULT 'escalated', text TEXT NOT NULL DEFAULT '',
					key TEXT NOT NULL DEFAULT '', option_indexes TEXT NOT NULL DEFAULT '[]',
					choice_kind TEXT NOT NULL DEFAULT '', confidence REAL NOT NULL DEFAULT 0,
					reason TEXT NOT NULL DEFAULT '', blocked INTEGER NOT NULL DEFAULT 0
				);
				CREATE INDEX IF NOT EXISTS idx_supervisor_log ON supervisor_log(session_id, ts DESC);
				CREATE TABLE IF NOT EXISTS session_intents (
					session_id TEXT PRIMARY KEY, philosophy TEXT NOT NULL DEFAULT '',
					customers TEXT NOT NULL DEFAULT '', goal TEXT NOT NULL DEFAULT '',
					deliverables TEXT NOT NULL DEFAULT '', constraints TEXT NOT NULL DEFAULT '',
					success_criteria TEXT NOT NULL DEFAULT '', autonomy TEXT NOT NULL DEFAULT 'standard',
					context TEXT NOT NULL DEFAULT '', transcript TEXT NOT NULL DEFAULT '[]',
					created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS intent_interviews (
					id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
					transcript TEXT NOT NULL DEFAULT '[]', current_question TEXT NOT NULL DEFAULT '',
					done INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS session_plans (
					session_id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'none',
					rounds INTEGER NOT NULL DEFAULT 0, current_plan TEXT NOT NULL DEFAULT '',
					critiques TEXT NOT NULL DEFAULT '[]', last_score REAL NOT NULL DEFAULT 0,
					last_verdict TEXT NOT NULL DEFAULT '', last_digest TEXT NOT NULL DEFAULT '',
					plan_path TEXT NOT NULL DEFAULT '',
					created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS session_specs (
					session_id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'none',
					rounds INTEGER NOT NULL DEFAULT 0, current_spec TEXT NOT NULL DEFAULT '',
					critiques TEXT NOT NULL DEFAULT '[]', last_score REAL NOT NULL DEFAULT 0,
					last_verdict TEXT NOT NULL DEFAULT '', last_digest TEXT NOT NULL DEFAULT '',
					spec_path TEXT NOT NULL DEFAULT '',
					created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS domain_research (
					session_id TEXT PRIMARY KEY, query TEXT NOT NULL DEFAULT '',
					level TEXT NOT NULL DEFAULT 'deep', report TEXT NOT NULL DEFAULT '',
					sources TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT '',
					path TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS competitive_research (
					session_id TEXT PRIMARY KEY, query TEXT NOT NULL DEFAULT '',
					level TEXT NOT NULL DEFAULT 'deep', report TEXT NOT NULL DEFAULT '',
					sources TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT '',
					path TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS followups (
					id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
					trigger TEXT NOT NULL DEFAULT 'after_seconds', pattern TEXT NOT NULL DEFAULT '',
					delay_seconds INTEGER NOT NULL DEFAULT 2, text TEXT NOT NULL DEFAULT '',
					action_kind TEXT NOT NULL DEFAULT 'prompt', template_id TEXT NOT NULL DEFAULT '',
					enabled INTEGER NOT NULL DEFAULT 1, done INTEGER NOT NULL DEFAULT 0,
					run_at REAL NOT NULL DEFAULT 0, created_at REAL NOT NULL
				);
				"""
			)
			plan_cols = {r[1] for r in conn.execute("PRAGMA table_info(session_plans)").fetchall()}
			if 'plan_path' not in plan_cols:
				conn.execute("ALTER TABLE session_plans ADD COLUMN plan_path TEXT NOT NULL DEFAULT ''")
			spec_cols = {r[1] for r in conn.execute("PRAGMA table_info(session_specs)").fetchall()}
			if 'spec_path' not in spec_cols:
				conn.execute("ALTER TABLE session_specs ADD COLUMN spec_path TEXT NOT NULL DEFAULT ''")
			intent_cols = {r[1] for r in conn.execute("PRAGMA table_info(session_intents)").fetchall()}
			if 'philosophy' not in intent_cols:
				conn.execute("ALTER TABLE session_intents ADD COLUMN philosophy TEXT NOT NULL DEFAULT ''")
			if 'customers' not in intent_cols:
				conn.execute("ALTER TABLE session_intents ADD COLUMN customers TEXT NOT NULL DEFAULT ''")

	# ── tmux primitive ────────────────────────────────────────────────────

	def _tmux(self, *args: str, socket: str | None = None) -> tuple[int, str, str]:
		sock = _SOCKET if socket is None else socket
		base = ['tmux', '-L', sock] if sock else ['tmux']
		return self.runner.run([*base, *args])

	def _tmux_for(self, rec: dict, *args: str) -> tuple[int, str, str]:
		return self._tmux(*args, socket=rec.get('socket_name', _SOCKET))

	def _meta_get(self, key: str, default: str = '') -> str:
		row = self._query_one(
			'SELECT value FROM agent_meta WHERE key = ?', 'SELECT value FROM agent_meta WHERE key = %s',
			(key,))
		return row['value'] if row else default

	def _meta_set(self, key: str, value: str) -> None:
		with _LOCK:
			self._modify(
				'INSERT INTO agent_meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value',
				'INSERT INTO agent_meta(key, value) VALUES(%s, %s) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value',
				(key, value))

	def get_autopilot_paused(self) -> bool:
		return self._meta_get('autopilot_paused', '0') == '1'

	def set_autopilot_paused(self, paused: bool) -> bool:
		self._meta_set('autopilot_paused', '1' if paused else '0')
		return bool(paused)

	def available(self) -> bool:
		try:
			rc, _out, _err = self._tmux('-V')
			return rc == 0
		except Exception:
			return False

	def available_harnesses(self) -> list[dict]:
		"""Preset harness kinds with their command binary and install status."""
		import shutil

		out = []
		for kind, cmd in _PRESETS.items():
			binary = cmd[0] if cmd else (os.environ.get('SHELL') or '/bin/zsh')
			out.append({
				'kind': kind,
				'command': binary,
				'available': True if not cmd else shutil.which(binary) is not None,
			})
		return out

	def _session_alive(self, tmux_name: str, socket: str | None = None) -> bool:
		rc, out, _err = self._tmux('list-sessions', '-F', '#{session_name}', socket=socket)
		return rc == 0 and tmux_name in [ln.strip() for ln in out.splitlines()]

	# ── CRUD ──────────────────────────────────────────────────────────────

	def _insert_session(self, record: dict) -> None:
		cols = ('id, label, kind, command, resume_command, cwd, worktree_path, branch, tmux_name, cols, rows, '
		        'project_id, harness_session_id, state, scrollback, events, auto_continue, auto_continue_text, '
		        'auto_resume_goal, idle_seconds, log_path, pinned, archived, deleted_at, last_output_at, '
		        'auto_resume_dead, stalled_seconds, max_auto_per_hour, socket_name, '
		        'supervisor_enabled, supervisor_threshold, supervisor_dry_run, supervisor_model, '
		        'supervisor_proactive, plan_first, plan_max_rounds, plan_ready_threshold, '
		        'spec_first, spec_max_rounds, spec_ready_threshold, competitive_research_level, '
		        'domain_research_level, created_at, updated_at')
		vals = [
			record['id'], record['label'], record['kind'], json.dumps(record.get('command') or []),
			json.dumps(record.get('resume_command') or []), record.get('cwd', ''), record.get('worktree_path', ''),
			record.get('branch', ''), record.get('tmux_name', ''), int(record.get('cols') or 80),
			int(record.get('rows') or 24), record.get('project_id', ''), record.get('harness_session_id', ''),
			record.get('state', 'running'), record.get('scrollback', ''), json.dumps(record.get('events') or []),
			int(record.get('auto_continue') or 0), record.get('auto_continue_text', 'continue'),
			int(record.get('auto_resume_goal') if record.get('auto_resume_goal') is not None else 1),
			int(record.get('idle_seconds') if record.get('idle_seconds') is not None else 20),
			record.get('log_path', ''), int(record.get('pinned') or 0), int(record.get('archived') or 0),
			float(record.get('deleted_at') or 0), float(record.get('last_output_at') or record.get('created_at') or 0),
			int(record.get('auto_resume_dead') or 0),
			int(record.get('stalled_seconds') if record.get('stalled_seconds') is not None else 180),
			int(record.get('max_auto_per_hour') if record.get('max_auto_per_hour') is not None else 20),
			record.get('socket_name', _SOCKET),
			int(record.get('supervisor_enabled') or 0),
			float(record.get('supervisor_threshold') if record.get('supervisor_threshold') is not None else 0.75),
			int(record.get('supervisor_dry_run') or 0), str(record.get('supervisor_model') or ''),
			int(record.get('supervisor_proactive') if record.get('supervisor_proactive') is not None else 1),
			int(record.get('plan_first') or 0),
			int(record.get('plan_max_rounds') if record.get('plan_max_rounds') is not None else 3),
			float(record.get('plan_ready_threshold') if record.get('plan_ready_threshold') is not None else 0.75),
			int(record.get('spec_first') or 0),
			int(record.get('spec_max_rounds') if record.get('spec_max_rounds') is not None else 4),
			float(record.get('spec_ready_threshold') if record.get('spec_ready_threshold') is not None else 0.8),
			str(record.get('competitive_research_level') or 'deep'),
			str(record.get('domain_research_level') or 'deep'),
			float(record['created_at']), float(record['updated_at']),
		]
		ph_q = ', '.join('?' for _ in vals)
		ph_s = ', '.join('%s' for _ in vals)
		with _LOCK:
			self._modify(
				f'INSERT INTO agent_sessions ({cols}) VALUES ({ph_q})',
				f'INSERT INTO agent_sessions ({cols}) VALUES ({ph_s})',
				vals)

	def create_session(self, label: str = '', kind: str = 'shell', command: list[str] | str | None = None,
	                   cwd: str = '', worktree: bool = False, branch: str = '',
	                   cols: int = 80, rows: int = 24, env: dict | None = None,
	                   project_id: str = '', harness_session_id: str = '',
	                   auto_continue: bool = False, auto_continue_text: str = 'continue',
	                   auto_resume_goal: bool = True, idle_seconds: int = 20,
	                   auto_resume_dead: bool = False, stalled_seconds: int = 180,
	                   max_auto_per_hour: int = 20, initial_prompt: str = '',
	                   supervisor_enabled: bool = False, supervisor_threshold: float = 0.75,
	                   supervisor_dry_run: bool = False, supervisor_model: str = '',
	                   supervisor_proactive: bool = True, plan_first: bool = False,
	                   plan_max_rounds: int = 3, plan_ready_threshold: float = 0.75,
	                   spec_first: bool = False, spec_max_rounds: int = 4,
	                   spec_ready_threshold: float = 0.8,
	                   competitive_research_level: str = 'deep',
	                   domain_research_level: str = 'deep') -> dict:
		kind = (kind or 'shell').strip().lower()
		if isinstance(command, str) and command.strip():
			cmd = shlex.split(command)
		elif isinstance(command, list) and command:
			cmd = [str(c) for c in command]
		elif kind in _PRESETS and _PRESETS[kind]:
			cmd = list(_PRESETS[kind])
		elif kind == 'shell':
			cmd = [os.environ.get('SHELL') or '/bin/zsh']
		else:
			cmd = [kind]
		work_dir = Path(cwd).expanduser() if cwd else Path.home()
		if not work_dir.is_dir():
			raise ValueError(f'cwd does not exist: {work_dir}')
		session_id = _new_id()
		tmux_name = f'thon-{session_id}'
		branch_name = ''
		worktree_path = ''
		if worktree:
			branch_name = branch.strip() or f'thuon/{session_id}'
			self.worktrees_root.mkdir(parents=True, exist_ok=True)
			wt_path = self.worktrees_root / session_id
			rc, _o, err = self.runner.run(
				['git', '-C', str(work_dir), 'worktree', 'add', str(wt_path), '-b', branch_name, 'HEAD'])
			if rc != 0:
				raise ValueError(f'git worktree add failed: {err.strip()[:300]}')
			worktree_path = str(wt_path)
			work_dir = wt_path
		env_args: list[str] = []
		merged_env = dict(env or {})
		for key in sorted(os.environ):
			if _SENSITIVE_RE.search(key) and key not in merged_env:
				env_args += ['-e', f'{key}=']
		for key, value in merged_env.items():
			env_args += ['-e', f'{key}={value}']
		args = ['new-session', '-d', '-s', tmux_name, '-x', str(int(cols)), '-y', str(int(rows)),
		        '-c', str(work_dir), *env_args, shlex.join(cmd)]
		rc, _o, err = self._tmux(*args)
		if rc != 0:
			raise RuntimeError(f'tmux new-session failed: {err.strip()[:300]}')
		resume_cmd = _resume_command(kind, cmd, harness_session_id)
		self.logs_root.mkdir(parents=True, exist_ok=True)
		log_path = str(self.logs_root / f'{session_id}.log')
		now = time.time()
		record = {
			'id': session_id, 'label': (label or kind).strip()[:200], 'kind': kind,
			'command': cmd, 'resume_command': resume_cmd, 'cwd': str(work_dir),
			'worktree_path': worktree_path, 'branch': branch_name, 'tmux_name': tmux_name,
			'cols': int(cols), 'rows': int(rows), 'project_id': project_id or '',
			'harness_session_id': harness_session_id or '', 'state': 'running',
			'scrollback': '', 'events': [{'type': 'spawned', 'ts': now, 'command': cmd}],
			'auto_continue': 1 if auto_continue else 0,
			'auto_continue_text': (auto_continue_text or 'continue').strip()[:200] or 'continue',
			'auto_resume_goal': 1 if auto_resume_goal else 0,
			'idle_seconds': max(0, int(20 if idle_seconds is None else idle_seconds)),
			'log_path': log_path,
			'auto_resume_dead': 1 if auto_resume_dead else 0,
			'stalled_seconds': max(10, int(180 if stalled_seconds is None else stalled_seconds)),
			'max_auto_per_hour': max(0, int(20 if max_auto_per_hour is None else max_auto_per_hour)),
			'supervisor_enabled': 1 if supervisor_enabled else 0,
			'supervisor_threshold': min(1.0, max(0.0, float(0.75 if supervisor_threshold is None else supervisor_threshold))),
			'supervisor_dry_run': 1 if supervisor_dry_run else 0,
			'supervisor_model': (supervisor_model or '').strip()[:200],
			'supervisor_proactive': 1 if supervisor_proactive else 0,
			'plan_first': 1 if plan_first else 0,
			'plan_max_rounds': max(1, int(3 if plan_max_rounds is None else plan_max_rounds)),
			'plan_ready_threshold': min(1.0, max(0.0, float(0.75 if plan_ready_threshold is None else plan_ready_threshold))),
			'spec_first': 1 if spec_first else 0,
			'spec_max_rounds': max(1, int(4 if spec_max_rounds is None else spec_max_rounds)),
			'spec_ready_threshold': min(1.0, max(0.0, float(0.8 if spec_ready_threshold is None else spec_ready_threshold))),
			'competitive_research_level': (competitive_research_level or 'deep').strip().lower() or 'deep',
			'domain_research_level': (domain_research_level or 'deep').strip().lower() or 'deep',
			'last_output_at': now,
			'created_at': now, 'updated_at': now,
		}
		self._insert_session(record)
		self._start_pipe(record)
		if initial_prompt and str(initial_prompt).strip():
			self.create_followup(session_id, 'after_seconds', delay_seconds=3,
			                     text=str(initial_prompt)[:4000])
		return self.get_session(session_id) or record

	def get_session(self, session_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM agent_sessions WHERE id = ?', 'SELECT * FROM agent_sessions WHERE id = %s',
			(session_id,))
		if d is None:
			return None
		for key in ('command', 'resume_command', 'events'):
			try:
				d[key] = json.loads(d.get(key) or '[]')
			except Exception:
				d[key] = []
		return d

	def list_sessions(self, project_id: str | None = None, q: str = '', state: str = '',
	                  harness: str = '', include_archived: bool = False,
	                  include_deleted: bool = False) -> list[dict]:
		ph = '%s' if self._pg else '?'
		clauses: list[str] = []
		params: list[object] = []
		if project_id:
			clauses.append(f'project_id = {ph}')
			params.append(project_id)
		if state:
			clauses.append(f'state = {ph}')
			params.append(state)
		if harness:
			clauses.append(f'kind = {ph}')
			params.append(harness)
		if not include_archived:
			clauses.append('COALESCE(archived, 0) = 0')
		if not include_deleted:
			clauses.append('COALESCE(deleted_at, 0) = 0')
		if q:
			clauses.append(f'(label LIKE {ph} OR cwd LIKE {ph} OR branch LIKE {ph} OR kind LIKE {ph} OR tmux_name LIKE {ph})')
			params += [f'%{q}%'] * 5
		where = (' WHERE ' + ' AND '.join(clauses)) if clauses else ''
		sql = f'SELECT * FROM agent_sessions{where} ORDER BY COALESCE(pinned, 0) DESC, updated_at DESC'
		rows = self._query(sql, sql, params)
		out = []
		for d in rows:
			d.pop('scrollback', None)
			for key in ('command', 'resume_command', 'events'):
				try:
					d[key] = json.loads(d.get(key) or '[]')
				except Exception:
					d[key] = []
			out.append(d)
		return out

	def update_session_meta(self, session_id: str, label: str | None = None,
	                        project_id: str | None = None, pinned: bool | None = None,
	                        archived: bool | None = None) -> dict:
		rec = self._require(session_id)
		updates: dict[str, object] = {}
		if label is not None:
			updates['label'] = str(label).strip()[:200] or rec.get('label', '')
		if project_id is not None:
			updates['project_id'] = str(project_id)
		if pinned is not None:
			updates['pinned'] = 1 if pinned else 0
		if archived is not None:
			updates['archived'] = 1 if archived else 0
		if updates:
			ph = '%s' if self._pg else '?'
			assignments = ', '.join(f'{k} = {ph}' for k in updates)
			sql = f'UPDATE agent_sessions SET {assignments}, updated_at = {ph} WHERE id = {ph}'
			with _LOCK:
				self._modify(sql, sql, (*updates.values(), time.time(), session_id))
		return self.get_session(session_id) or rec

	def delete_session(self, session_id: str, purge: bool = False) -> bool:
		rec = self.get_session(session_id)
		if rec is None:
			return False
		self.kill_session(session_id)
		if purge:
			with _LOCK:
				return self._modify(
					'DELETE FROM agent_sessions WHERE id = ?', 'DELETE FROM agent_sessions WHERE id = %s',
					(session_id,)) > 0
		with _LOCK:
			return self._modify(
				'UPDATE agent_sessions SET deleted_at = ?, updated_at = ? WHERE id = ?',
				'UPDATE agent_sessions SET deleted_at = %s, updated_at = %s WHERE id = %s',
				(time.time(), time.time(), session_id)) > 0

	def restore_session(self, session_id: str) -> dict:
		self._require(session_id)
		with _LOCK:
			self._modify(
				'UPDATE agent_sessions SET deleted_at = 0, archived = 0, updated_at = ? WHERE id = ?',
				'UPDATE agent_sessions SET deleted_at = 0, archived = 0, updated_at = %s WHERE id = %s',
				(time.time(), session_id))
		return self.capture(session_id)

	# ── Interaction ───────────────────────────────────────────────────────

	def _require(self, session_id: str) -> dict:
		rec = self.get_session(session_id)
		if rec is None:
			raise ValueError(f'unknown agent session {session_id!r}')
		return rec

	def _append_event(self, rec: dict, event: dict) -> None:
		# Re-read under the lock: `rec` is a snapshot taken before tmux/LLM
		# work, so appending to it would silently drop events (and revert
		# state) written concurrently by the watcher/supervisor/user.
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('SELECT events, state FROM agent_sessions WHERE id = %s FOR UPDATE',
				            (rec['id'],))
				row = cur.fetchone()
				if row is not None:
					try:
						events = json.loads(row[0] or '[]')
						if not isinstance(events, list):
							events = []
					except Exception:
						events = []
					current_state = row[1] or 'running'
				else:
					events = list(rec.get('events') or [])
					current_state = rec.get('state') or 'running'
				events.append(event)
				events = events[-200:]
				state = current_state
				etype = str(event.get('type') or '')
				if etype == 'stop':
					state = 'idle'
				elif etype in ('permission_request', 'waiting'):
					state = 'waiting'
				elif etype in ('done', 'detected_done'):
					state = 'done'
				elif etype in ('error', 'detected_error'):
					state = 'error'
				elif etype in ('stalled', 'detected_stalled'):
					state = 'stalled'
				elif etype in ('looping', 'detected_looping'):
					state = 'looping'
				elif etype in ('session_start', 'prompt_sent', 'resumed', 'output_resumed', 'goal_resumed', 'auto_continue', 'auto_rule', 'followup_sent', 'typed', 'supervisor_sent', 'selection_applied'):
					state = 'running'
				cur.execute(
					'UPDATE agent_sessions SET events = %s, state = %s, updated_at = %s WHERE id = %s',
					(json.dumps(events, default=str), state, time.time(), rec['id']))
				conn.commit()
			return
		with _LOCK, self._connect() as conn:
			row = conn.execute('SELECT events, state FROM agent_sessions WHERE id = ?',
			                   (rec['id'],)).fetchone()
			if row is not None:
				try:
					events = json.loads(row['events'] or '[]')
					if not isinstance(events, list):
						events = []
				except Exception:
					events = []
				current_state = row['state'] or 'running'
			else:
				events = list(rec.get('events') or [])
				current_state = rec.get('state') or 'running'
			events.append(event)
			events = events[-200:]
			state = current_state
			etype = str(event.get('type') or '')
			if etype == 'stop':
				state = 'idle'
			elif etype in ('permission_request', 'waiting'):
				state = 'waiting'
			elif etype in ('done', 'detected_done'):
				state = 'done'
			elif etype in ('error', 'detected_error'):
				state = 'error'
			elif etype in ('stalled', 'detected_stalled'):
				state = 'stalled'
			elif etype in ('looping', 'detected_looping'):
				state = 'looping'
			elif etype in ('session_start', 'prompt_sent', 'resumed', 'output_resumed', 'goal_resumed', 'auto_continue', 'auto_rule', 'followup_sent', 'typed', 'supervisor_sent', 'selection_applied'):
				state = 'running'
			conn.execute(
				'UPDATE agent_sessions SET events = ?, state = ?, updated_at = ? WHERE id = ?',
				(json.dumps(events, default=str), state, time.time(), rec['id']),
			)

	def record_event(self, session_id: str, event_type: str, label: str = '', data: dict | None = None) -> dict:
		rec = self._require(session_id)
		self._append_event(rec, {'type': event_type, 'label': label, 'data': data or {}, 'ts': time.time()})
		return self.get_session(session_id) or rec

	def capture(self, session_id: str) -> dict:
		rec = self._require(session_id)
		alive = self._session_alive(rec['tmux_name'], rec.get('socket_name', _SOCKET))
		text = ''
		if alive:
			rc, out, _err = self._tmux_for(rec, 'capture-pane', '-p', '-e', '-t', rec['tmux_name'], '-S', f'-{_MAX_LINES}')
			if rc == 0:
				text = out
		# Bound persisted scrollback: last N lines / bytes (T3 constants).
		lines = text.splitlines()
		if len(lines) > _MAX_LINES:
			lines = lines[-_MAX_LINES:]
		bounded = '\n'.join(lines)
		encoded = bounded.encode('utf-8', errors='ignore')
		if len(encoded) > _MAX_BYTES:
			bounded = encoded[-_MAX_BYTES:].decode('utf-8', errors='ignore')
		now = time.time()
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'SELECT state, scrollback, last_output_at, created_at FROM agent_sessions WHERE id = %s FOR UPDATE',
					(rec['id'],))
				prow = cur.fetchone()
				row = {'state': prow[0], 'scrollback': prow[1], 'last_output_at': prow[2],
					   'created_at': prow[3]} if prow else None
				state = (row['state'] if row else rec.get('state')) or 'running'
				if not alive and state not in ('killed', 'dead'):
					state = 'dead'
				last_output_at = float(
					(row['last_output_at'] if row else rec.get('last_output_at'))
					or (row['created_at'] if row else rec.get('created_at')) or now)
				stripped = bounded.strip()
				prev = (row['scrollback'] if row else rec.get('scrollback')) or ''
				if alive and stripped and stripped != prev.strip():
					last_output_at = now
				cur.execute(
					'UPDATE agent_sessions SET scrollback = %s, state = %s, last_output_at = %s, updated_at = %s WHERE id = %s',
					(bounded, state, last_output_at, now, rec['id']))
				conn.commit()
			out_rec = self.get_session(session_id) or rec
			out_rec['scrollback'] = bounded
			out_rec['alive'] = alive
			out_rec['needs_attention'] = state in ('waiting', 'error', 'stalled', 'looping')
			out_rec['classification'] = self.classify(bounded, state)
			out_rec['autopilot_paused'] = self.get_autopilot_paused()
			return out_rec
		with _LOCK, self._connect() as conn:
			# Re-read under the lock: `rec` predates the tmux capture, so a
			# kill/event landing meanwhile must not be overwritten here.
			row = conn.execute(
				'SELECT state, scrollback, last_output_at, created_at FROM agent_sessions WHERE id = ?',
				(rec['id'],)).fetchone()
			state = (row['state'] if row else rec.get('state')) or 'running'
			if not alive and state not in ('killed', 'dead'):
				state = 'dead'
			last_output_at = float(
				(row['last_output_at'] if row else rec.get('last_output_at'))
				or (row['created_at'] if row else rec.get('created_at')) or now)
			stripped = bounded.strip()
			prev = (row['scrollback'] if row else rec.get('scrollback')) or ''
			if alive and stripped and stripped != prev.strip():
				last_output_at = now
			conn.execute(
				'UPDATE agent_sessions SET scrollback = ?, state = ?, last_output_at = ?, updated_at = ? WHERE id = ?',
				(bounded, state, last_output_at, now, rec['id']),
			)
		out_rec = self.get_session(session_id) or rec
		out_rec['scrollback'] = bounded
		out_rec['alive'] = alive
		out_rec['needs_attention'] = state in ('waiting', 'error', 'stalled', 'looping')
		out_rec['classification'] = self.classify(bounded, state)
		out_rec['autopilot_paused'] = self.get_autopilot_paused()
		return out_rec

	def prompt(self, session_id: str, text: str, enter: bool = True) -> dict:
		rec = self._require(session_id)
		if text:
			rc, _o, err = self._tmux_for(rec, 'send-keys', '-t', rec['tmux_name'], '-l', '--', text)
			if rc != 0:
				raise RuntimeError(f'send-keys failed: {err.strip()[:300]}')
		if enter:
			self._tmux_for(rec, 'send-keys', '-t', rec['tmux_name'], 'Enter')
		self._append_event(rec, {'type': 'prompt_sent', 'ts': time.time(), 'preview': (text or '')[:200]})
		return self.capture(session_id)

	def send_text(self, session_id: str, text: str) -> dict:
		"""Send literal typed characters without Enter (direct-typing mode)."""
		rec = self._require(session_id)
		if not text:
			raise ValueError('text must not be empty')
		rc, _o, err = self._tmux_for(rec, 'send-keys', '-t', rec['tmux_name'], '-l', '--', text)
		if rc != 0:
			raise RuntimeError(f'send-keys failed: {err.strip()[:300]}')
		self._append_event(rec, {'type': 'typed', 'ts': time.time(), 'preview': text[:80]})
		return self.capture(session_id)

	def send_keys(self, session_id: str, keys: list[str]) -> dict:
		rec = self._require(session_id)
		clean = [str(k) for k in (keys or []) if str(k).strip()]
		if not clean:
			raise ValueError('keys must be a non-empty list')
		rc, _o, err = self._tmux_for(rec, 'send-keys', '-t', rec['tmux_name'], '--', *clean)
		if rc != 0:
			raise RuntimeError(f'send-keys failed: {err.strip()[:300]}')
		self._append_event(rec, {'type': 'keys_sent', 'ts': time.time(), 'keys': clean})
		return self.capture(session_id)

	def interrupt(self, session_id: str) -> dict:
		rec = self._require(session_id)
		self._tmux_for(rec, 'send-keys', '-t', rec['tmux_name'], 'C-c')
		self._append_event(rec, {'type': 'interrupt', 'ts': time.time()})
		return self.capture(session_id)

	def clear_history(self, session_id: str) -> dict:
		rec = self._require(session_id)
		self._tmux_for(rec, 'clear-history', '-t', rec['tmux_name'])
		self._tmux_for(rec, 'send-keys', '-t', rec['tmux_name'], '-l', '--', 'clear')
		self._tmux_for(rec, 'send-keys', '-t', rec['tmux_name'], 'Enter')
		self._append_event(rec, {'type': 'history_cleared', 'ts': time.time()})
		return self.capture(session_id)

	def restart(self, session_id: str) -> dict:
		self.kill_session(session_id)
		fresh = self.get_session(session_id) or {}
		with _LOCK:
			self._modify(
				'UPDATE agent_sessions SET deleted_at = 0, archived = 0 WHERE id = ?',
				'UPDATE agent_sessions SET deleted_at = 0, archived = 0 WHERE id = %s',
				(session_id,))
		out = self.resume(session_id)
		self._append_event(fresh, {'type': 'restarted', 'ts': time.time()})
		return out

	def resize(self, session_id: str, cols: int, rows: int) -> dict:
		rec = self._require(session_id)
		try:
			cols, rows = int(cols), int(rows)
		except (TypeError, ValueError) as exc:
			raise ValueError(f'cols/rows must be integers, got {cols!r}x{rows!r}') from exc
		if not (1 <= cols <= 1000 and 1 <= rows <= 1000):
			raise ValueError(f'cols/rows out of range (1..1000): {cols}x{rows}')
		self._tmux_for(rec, 'set-option', '-t', rec['tmux_name'], 'window-size', 'manual')
		self._tmux_for(rec, 'resize-window', '-t', rec['tmux_name'], '-x', str(cols), '-y', str(rows))
		with _LOCK:
			self._modify(
				'UPDATE agent_sessions SET cols = ?, rows = ?, updated_at = ? WHERE id = ?',
				'UPDATE agent_sessions SET cols = %s, rows = %s, updated_at = %s WHERE id = %s',
				(cols, rows, time.time(), rec['id']))
		return self.capture(session_id)

	def kill(self, session_id: str) -> dict:
		return self.kill_session(session_id)

	def kill_session(self, session_id: str) -> dict:
		rec = self._require(session_id)
		self._stop_pipe(rec)
		self._tmux_for(rec, 'kill-session', '-t', rec['tmux_name'])
		self._append_event(rec, {'type': 'killed', 'ts': time.time()})
		with _LOCK:
			self._modify(
				"UPDATE agent_sessions SET state = 'killed', updated_at = ? WHERE id = ?",
				"UPDATE agent_sessions SET state = 'killed', updated_at = %s WHERE id = %s",
				(time.time(), rec['id']))
		return self.get_session(session_id) or rec

	def resume(self, session_id: str) -> dict:
		rec = self._require(session_id)
		if self._session_alive(rec['tmux_name'], rec.get('socket_name', _SOCKET)):
			return self.capture(session_id)
		cmd = rec.get('resume_command') or rec.get('command') or []
		if not cmd:
			raise RuntimeError('no command recorded for resume')
		args = ['new-session', '-d', '-s', rec['tmux_name'], '-x', str(rec['cols']), '-y', str(rec['rows']),
		        '-c', rec['cwd'], shlex.join(cmd)]
		rc, _o, err = self._tmux_for(rec, *args)
		if rc != 0:
			raise RuntimeError(f'resume failed: {err.strip()[:300]}')
		note = f"\n--- Thuon resumed session ({rec['kind']}) at {time.strftime('%H:%M:%S')} ---\n"
		scrollback = ((rec.get('scrollback') or '') + note)[-_MAX_BYTES:]
		with _LOCK:
			self._modify(
				"UPDATE agent_sessions SET scrollback = ?, state = 'running', updated_at = ? WHERE id = ?",
				"UPDATE agent_sessions SET scrollback = %s, state = 'running', updated_at = %s WHERE id = %s",
				(scrollback, time.time(), rec['id']))
		self._append_event(rec, {'type': 'resumed', 'ts': time.time(), 'command': cmd})
		self._start_pipe(self.get_session(session_id) or rec)
		return self.capture(session_id)


	# ── Output logging (tmux pipe-pane → per-session log file) ─────────────

	def _start_pipe(self, rec: dict) -> None:
		log_path = rec.get('log_path') or str(self.logs_root / f"{rec['id']}.log")
		try:
			Path(log_path).parent.mkdir(parents=True, exist_ok=True)
			Path(log_path).touch(exist_ok=True)
			self._tmux_for(rec, 'pipe-pane', '-o', '-t', rec['tmux_name'], f'cat >> {shlex.quote(log_path)}')
		except Exception:
			pass

	def _stop_pipe(self, rec: dict) -> None:
		try:
			self._tmux_for(rec, 'pipe-pane', '-t', rec['tmux_name'])
		except Exception:
			pass

	def log_text(self, session_id: str, tail_chars: int = 200_000) -> str:
		rec = self._require(session_id)
		path = Path(rec.get('log_path') or self.logs_root / f"{session_id}.log")
		if not path.exists():
			return ''
		data = path.read_text(encoding='utf-8', errors='replace')
		return data[-tail_chars:]

	# ── Autopilot settings ────────────────────────────────────────────────

	def update_settings(self, session_id: str, auto_continue: bool | None = None,
	                    auto_continue_text: str | None = None, auto_resume_goal: bool | None = None,
	                    idle_seconds: int | None = None, auto_resume_dead: bool | None = None,
	                    stalled_seconds: int | None = None,
	                    max_auto_per_hour: int | None = None,
	                    supervisor_enabled: bool | None = None,
	                    supervisor_threshold: float | None = None,
	                    supervisor_dry_run: bool | None = None,
	                    supervisor_model: str | None = None,
	                    supervisor_proactive: bool | None = None,
	                    plan_first: bool | None = None,
	                    plan_max_rounds: int | None = None,
	                    plan_ready_threshold: float | None = None,
	                    spec_first: bool | None = None,
	                    spec_max_rounds: int | None = None,
	                    spec_ready_threshold: float | None = None,
	                    competitive_research_level: str | None = None,
	                    domain_research_level: str | None = None) -> dict:
		rec = self._require(session_id)
		updates: dict[str, object] = {}
		if auto_continue is not None:
			updates['auto_continue'] = 1 if auto_continue else 0
		if auto_continue_text is not None:
			updates['auto_continue_text'] = str(auto_continue_text).strip()[:200] or 'continue'
		if auto_resume_goal is not None:
			updates['auto_resume_goal'] = 1 if auto_resume_goal else 0
		if idle_seconds is not None:
			updates['idle_seconds'] = max(0, int(idle_seconds))
		if auto_resume_dead is not None:
			updates['auto_resume_dead'] = 1 if auto_resume_dead else 0
		if stalled_seconds is not None:
			updates['stalled_seconds'] = max(10, int(stalled_seconds))
		if max_auto_per_hour is not None:
			updates['max_auto_per_hour'] = max(0, int(max_auto_per_hour))
		if supervisor_enabled is not None:
			updates['supervisor_enabled'] = 1 if supervisor_enabled else 0
		if supervisor_threshold is not None:
			updates['supervisor_threshold'] = min(1.0, max(0.0, float(supervisor_threshold)))
		if supervisor_dry_run is not None:
			updates['supervisor_dry_run'] = 1 if supervisor_dry_run else 0
		if supervisor_model is not None:
			updates['supervisor_model'] = str(supervisor_model).strip()[:200]
		if supervisor_proactive is not None:
			updates['supervisor_proactive'] = 1 if supervisor_proactive else 0
		if plan_first is not None:
			updates['plan_first'] = 1 if plan_first else 0
		if plan_max_rounds is not None:
			updates['plan_max_rounds'] = max(1, int(plan_max_rounds))
		if plan_ready_threshold is not None:
			updates['plan_ready_threshold'] = min(1.0, max(0.0, float(plan_ready_threshold)))
		if spec_first is not None:
			updates['spec_first'] = 1 if spec_first else 0
		if spec_max_rounds is not None:
			updates['spec_max_rounds'] = max(1, int(spec_max_rounds))
		if spec_ready_threshold is not None:
			updates['spec_ready_threshold'] = min(1.0, max(0.0, float(spec_ready_threshold)))
		if competitive_research_level is not None:
			updates['competitive_research_level'] = str(competitive_research_level).strip().lower() or 'deep'
		if domain_research_level is not None:
			updates['domain_research_level'] = str(domain_research_level).strip().lower() or 'deep'
		if updates:
			ph = '%s' if self._pg else '?'
			assignments = ', '.join(f'{k} = {ph}' for k in updates)
			sql = f'UPDATE agent_sessions SET {assignments}, updated_at = {ph} WHERE id = {ph}'
			with _LOCK:
				self._modify(sql, sql, (*updates.values(), time.time(), session_id))
		return self.get_session(session_id) or rec

	# ── Intent profiles + structured interview ──────────────────────────
	# The supervisor optimises for the user's intent, not just the last
	# prompt. An intent is extracted by interview (AI asks one question
	# at a time) or filled in directly via the form.

	_INTENT_FIELDS = ('philosophy', 'customers', 'goal', 'deliverables', 'constraints', 'success_criteria', 'autonomy', 'context')
	_AUTONOMIES = ('cautious', 'standard', 'autonomous')
	_INTERVIEW_FIRST = ('In one or two sentences, what outcome should this agent achieve? '
	                    'Describe the goal (the end state), not the steps.')

	def get_intent(self, session_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM session_intents WHERE session_id = ?',
			'SELECT * FROM session_intents WHERE session_id = %s', (session_id,))
		if d is None:
			return None
		try:
			d['transcript'] = json.loads(d.get('transcript') or '[]')
		except Exception:
			d['transcript'] = []
		return d

	def save_intent(self, session_id: str, fields: dict, transcript: list | None = None) -> dict:
		self._require(session_id)
		clean = {k: str((fields or {}).get(k) or '')[:2000] for k in self._INTENT_FIELDS}
		if clean.get('autonomy') not in self._AUTONOMIES:
			clean['autonomy'] = 'standard'
		now = time.time()
		existing = self.get_intent(session_id)
		transcript_json = json.dumps(transcript if transcript is not None else (existing or {}).get('transcript') or [], default=str)
		with _LOCK:
			self._modify(
				'INSERT INTO session_intents(session_id, philosophy, customers, goal, deliverables, constraints, success_criteria, autonomy, context, transcript, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) '
				'ON CONFLICT(session_id) DO UPDATE SET philosophy=excluded.philosophy, customers=excluded.customers, goal=excluded.goal, deliverables=excluded.deliverables, constraints=excluded.constraints, success_criteria=excluded.success_criteria, autonomy=excluded.autonomy, context=excluded.context, transcript=excluded.transcript, updated_at=excluded.updated_at',
				'INSERT INTO session_intents(session_id, philosophy, customers, goal, deliverables, constraints, success_criteria, autonomy, context, transcript, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) '
				'ON CONFLICT (session_id) DO UPDATE SET philosophy=EXCLUDED.philosophy, customers=EXCLUDED.customers, goal=EXCLUDED.goal, deliverables=EXCLUDED.deliverables, constraints=EXCLUDED.constraints, success_criteria=EXCLUDED.success_criteria, autonomy=EXCLUDED.autonomy, context=EXCLUDED.context, transcript=EXCLUDED.transcript, updated_at=EXCLUDED.updated_at',
				(session_id, clean['philosophy'], clean['customers'], clean['goal'], clean['deliverables'], clean['constraints'],
				 clean['success_criteria'], clean['autonomy'], clean['context'], transcript_json,
				 now if existing is None else existing['created_at'], now))
		return self.get_intent(session_id) or {}

	def delete_intent(self, session_id: str) -> bool:
		with _LOCK:
			return self._modify(
				'DELETE FROM session_intents WHERE session_id = ?',
				'DELETE FROM session_intents WHERE session_id = %s', (session_id,)) > 0

	def _active_interview(self, session_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM intent_interviews WHERE session_id = ? AND done = 0 ORDER BY created_at DESC LIMIT 1',
			'SELECT * FROM intent_interviews WHERE session_id = %s AND done = 0 ORDER BY created_at DESC LIMIT 1',
			(session_id,))
		if d is None:
			return None
		try:
			d['transcript'] = json.loads(d.get('transcript') or '[]')
		except Exception:
			d['transcript'] = []
		return d

	def start_interview(self, session_id: str) -> dict:
		self._require(session_id)
		with _LOCK:
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute(
						'UPDATE intent_interviews SET done = 1, updated_at = %s WHERE session_id = %s AND done = 0',
						(time.time(), session_id))
					iid = f'iv-{uuid.uuid4().hex[:10]}'
					now = time.time()
					cur.execute(
						'INSERT INTO intent_interviews(id, session_id, transcript, current_question, done, created_at, updated_at) VALUES (%s, %s, %s, %s, 0, %s, %s)',
						(iid, session_id, '[]', self._INTERVIEW_FIRST, now, now))
					conn.commit()
			else:
				with self._connect() as conn:
					conn.execute('UPDATE intent_interviews SET done = 1, updated_at = ? WHERE session_id = ? AND done = 0',
					             (time.time(), session_id))
					iid = f'iv-{uuid.uuid4().hex[:10]}'
					now = time.time()
					conn.execute('INSERT INTO intent_interviews(id, session_id, transcript, current_question, done, created_at, updated_at) '
					             'VALUES (?, ?, ?, ?, 0, ?, ?)', (iid, session_id, '[]', self._INTERVIEW_FIRST, now, now))
		return {'interview_id': iid, 'session_id': session_id, 'question': self._INTERVIEW_FIRST,
		        'transcript': [], 'turn': 0, 'done': False}

	def _next_interview_step(self, rec: dict, transcript: list) -> dict:
		"""Ask the interviewer model for the next question, or completion."""
		context = {
			'session': {k: rec.get(k) for k in ('id', 'label', 'kind', 'cwd', 'branch', 'project_id')},
			'transcript': transcript,
			'existing_intent': self.get_intent(rec['id']),
		}
		if self.interviewer_fn is not None:
			raw = self.interviewer_fn(context)
			return raw if isinstance(raw, dict) else {}
		model = self._supervisor_model_for(rec)
		if self._supervisor_llm is None or self._supervisor_llm_model != model:
			from core.ai_engine import OllamaModel
			self._supervisor_llm = OllamaModel(model_name=model or None)
			self._supervisor_llm_model = model
		history = '\n'.join(f"Q: {t.get('q')}\nA: {t.get('a')}" for t in transcript)
		prompt = (
			'You are interviewing a user to extract the intent for a coding-agent terminal session in Thuon, '
			'so a supervisor agent can later watch the agent and keep it progressing toward the user\'s goal.\n'
			f"Session: {context['session']}\nInterview so far:\n{history or '(no answers yet)'}\n"
			'Cover only what is missing, in this order: product philosophy (the category-defining belief and design '
			'axioms — what this product refuses to be), who exactly the customers are (segments; buyer vs user vs payer), '
			'primary goal/outcome, concrete deliverables, constraints and '
			'non-goals, how success will be recognised, and autonomy (cautious = ask before acting beyond routine '
			'approvals; standard = routine approvals and list choices; autonomous = also propose next steps).\n'
			'Ask exactly ONE short next question if anything important is still unclear. '
			'When the answers are enough to act on, finish instead.\n'
			'Reply with ONLY JSON: {"done":false,"question":"..."} or '
			'{"done":true,"intent":{"philosophy":"...","customers":"...","goal":"...","deliverables":"...","constraints":"...","success_criteria":"...","autonomy":"cautious|standard|autonomous","context":"..."}}'
		)
		parsed = self._parse_supervisor_json(self._supervisor_llm.generate_text(prompt))
		return parsed if isinstance(parsed, dict) else {}

	def interview_answer(self, session_id: str, answer: str) -> dict:
		rec = self._require(session_id)
		interview = self._active_interview(session_id)
		if interview is None:
			interview = {'id': '', 'transcript': [], 'current_question': self._INTERVIEW_FIRST}
			started = self.start_interview(session_id)
			interview['id'] = started['interview_id']
		transcript = list(interview.get('transcript') or [])
		transcript.append({'q': interview.get('current_question') or self._INTERVIEW_FIRST,
		                   'a': str(answer or '')[:2000], 'ts': time.time()})
		step = {}
		try:
			step = self._next_interview_step(rec, transcript)
		except Exception:
			step = {}
		intent_fields = step.get('intent') if isinstance(step.get('intent'), dict) else {}
		done = bool(step.get('done')) or len(transcript) >= 8
		now = time.time()
		if done:
			if not str(intent_fields.get('goal') or '').strip():
				intent_fields = {**intent_fields, 'goal': str(transcript[0].get('a') or '')}
			intent = self.save_intent(session_id, intent_fields, transcript=transcript)
			if interview.get('id'):
				with _LOCK:
					self._modify(
						'UPDATE intent_interviews SET transcript = ?, done = 1, updated_at = ? WHERE id = ?',
						'UPDATE intent_interviews SET transcript = %s, done = 1, updated_at = %s WHERE id = %s',
						(json.dumps(transcript, default=str), now, interview['id']))
			return {'done': True, 'question': '', 'transcript': transcript, 'intent': intent}
		question = str(step.get('question') or '').strip() or 'Any constraints or things the agent must not do?'
		if interview.get('id'):
			with _LOCK:
				self._modify(
					'UPDATE intent_interviews SET transcript = ?, current_question = ?, updated_at = ? WHERE id = ?',
					'UPDATE intent_interviews SET transcript = %s, current_question = %s, updated_at = %s WHERE id = %s',
					(json.dumps(transcript, default=str), question, now, interview['id']))
		return {'done': False, 'question': question, 'transcript': transcript, 'intent': None}

	# ── Specification-first loop: PRD draft -> completeness review ──────
	# The PRD must be complete (iterated until ready) before any plan is
	# developed from it. Every draft/critique is written to docs/specs/.

	_SPEC_MARKER = 'PRD_READY_FOR_REVIEW'
	_SPEC_SECTIONS = (
		'0) Research foundation — from the domain deep-research report (docs/specs/, conducted before this PRD): '
		'(a) the core problem from FIRST PRINCIPLES — what workers in this domain are fundamentally trying to achieve, '
		'the inputs/constraints/physics/economics/incentives shaping it; (b) evidenced pain points with root causes; '
		'(c) what has been tried, what worked, what failed and why, and what has NOT been tried; '
		'(d) the THEORETICAL UNDERPINNINGS explicated — the relevant theory/science/principles and models, their '
		'assumptions and limits, stated clearly enough that design choices can be derived from them; '
		'(e) WHO THE CUSTOMERS ARE — segments, buyer vs user vs payer, scale and constraints. '
		'Trace every claim in this section to the research report; do not invent evidence.\n'
		'1) Product philosophy — FIRST, before features: the category-defining belief/inversion this product is built on, '
		'numbered design axioms (falsifiable principles, e.g. "every fact is an immutable event"), and what this product '
		'refuses to be. A reader must be able to state the philosophy back nontrivially and see its consequences.\n'
		'2) Market context and DEEP COMPETITIVE RESEARCH — direct competitors, indirect alternatives, and the status quo '
		'(paper/Excel/manual). Include a feature-by-feature comparison, competitor intelligence (scale, pricing, known '
		'weaknesses), and the gaps nobody serves. Identify the best-in-class leaders (top 2-3 per segment) and build a '
		'FEATURE PARITY MATRIX against them: every material capability they offer must be listed and marked Adopt, Exceed, '
		'or Waive (with a one-line rationale) — a silent omission is a completeness defect; parity-or-better with the best '
		'in the business is the floor, not the goal. Cite sources with URLs; never invent statistics — mark unknowns as unknown.\n'
		'3) Jobs to be done — per user segment: functional, emotional, and social jobs; the job map (trigger -> define -> '
		'locate -> execute -> evaluate); switching forces (push from the old way, pull toward this, anxiety, habit); '
		'what "progress" means in the customer\'s own terms.\n'
		'4) Pain points, evidenced — each pain with root cause, severity/frequency, and evidence (source or user signal); '
		'finish with a pain-point -> design-response traceability list so every pain maps to a requirement.\n'
		'5) TRIZ analysis of the core problem — state the central contradiction (improving X worsens Y), the Ideal Final '
		'Result, resources already available in the system/environment, and 3-5 candidate inventive principles applied '
		'(separation in time/space/condition, universality, dynamism, feedback, prior action, ...), ending with the '
		'concrete design moves the contradiction resolution dictates.\n'
		'6) Innovation and differentiation — what is genuinely novel versus table stakes, which competitive gaps and TRIZ '
		'results it exploits, candidate moats, and how each novelty claim will be validated. '
		'The MOAT must be deep and wide and must NOT be bridgeable with just code: name each moat mechanism '
		'(proprietary data/feedback loops, network effects, distribution partnerships, regulatory licences/accreditation, '
		'exclusive integrations or data rights, brand/trust, workflow embedding and switching costs, operational know-how, '
		'capital/complexity barriers), explain why a well-funded competitor copying the features still cannot close it, '
		'estimate time/cost-to-bridge, and show how the moat compounds with usage. A feature list or "better AI" is not a moat.\n'
		'7) Clear-eyed goals — goals and non-goals, tradeoffs consciously accepted, and what failure looks like '
		'(kill criteria: evidence that would prove the thesis wrong).\n'
		'8) Users and actors, and what each needs\n'
		'9) Functional requirements — numbered, testable statements (FR-1, FR-2, ...), each traceable to a job/pain above\n'
		'10) Non-functional requirements (performance, security, reliability, UX)\n'
		'11) Constraints and assumptions\n'
		'12) Open questions — surface unknowns explicitly as TBD; do not hide them\n'
		'13) Success metrics and acceptance criteria (how we will know it is done)\n'
		'14) Scope boundaries, dependencies, and risks'
	)
	# Sections the completeness gate requires (keyword evidence in the text).
	_SPEC_REQUIRED = (
		('first-principles domain research', ('first-principles', 'first principles')),
		('theoretical underpinnings', ('theoretical underpinning', 'theoretical foundation', 'theory of')),
		('target customers', ('target customer', 'customer segment', 'who the customer')),
		('product philosophy', ('philosoph',)),
		('competitive research', ('competitive', 'competitor')),
		('best-in-class feature parity', ('feature parity', 'parity matrix', 'best-in-class', 'best in class')),
		('defensible moat (beyond code)', ('moat',)),
		('jobs to be done', ('jobs to be done', 'job to be done', 'jtbd')),
		('pain points', ('pain point',)),
		('TRIZ analysis', ('triz',)),
		('innovation/differentiation', ('innovation', 'differentiat', 'novel')),
		('goals and non-goals', ('non-goal', 'non goal')),
		('functional requirements', ('functional requirement', 'fr-')),
		('non-functional requirements', ('non-functional', 'nonfunctional', 'nfr')),
		('acceptance criteria', ('acceptance criteria', 'success criteria')),
		('open questions', ('open question', 'tbd')),
	)

	def _spec_missing_sections(self, spec_text: str) -> list[str]:
		lower = (spec_text or '').lower()
		missing = [label for label, keys in self._SPEC_REQUIRED
		           if not any(k in lower for k in keys)]
		if lower.count('http') < 2:
			missing.append('cited competitor/market sources (URLs)')
		return missing

	# ── Competitive deep research (Thuon capability, cached per session) ──

	def get_domain_research(self, session_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM domain_research WHERE session_id = ?',
			'SELECT * FROM domain_research WHERE session_id = %s', (session_id,))
		if d is None:
			return None
		try:
			d['sources'] = json.loads(d.get('sources') or '[]')
		except Exception:
			d['sources'] = []
		return d

	def _domain_query(self, intent: dict) -> str:
		return (
			'Deep domain research to precede a product specification. Investigate from FIRST PRINCIPLES:\n'
			f'Intent:\n{self._intent_text(intent)}\n'
			'Answer, with cited sources for every factual claim (mark unknowns as unknown):\n'
			'1) WHO are the workers/customers in this domain — segments, buyer vs user vs payer, scale, '
			'constraints, and current working reality?\n'
			'2) From first principles: what fundamental problem are these workers trying to solve? '
			'Decompose to primitives: the outcome wanted, inputs, physical/economic/informational '
			'constraints, incentives, and failure modes. Why is it hard?\n'
			'3) Pain points with evidence: severity, frequency, cost, root causes, and who bears them.\n'
			'4) What has been TRIED to solve this (products, features, processes, workarounds — including '
			'failed or abandoned attempts), what worked, what did not and why, and what has NOT been tried.\n'
			'5) THEORETICAL UNDERPINNINGS: the relevant theory/science/models/principles (domain science, '
			'operations, economics, psychology, engineering) explicated clearly — assumptions, limits, and '
			'what design choices they dictate.\n'
			'6) Competitive landscape summary (direct, indirect, status quo) as input to a later deep-dive.'
		)

	def run_domain_research(self, session_id: str, level: str | None = None,
	                        force: bool = False) -> dict:
		rec = self._require(session_id)
		intent = self.get_intent(session_id)
		if not intent or not (intent.get('goal') or '').strip():
			raise ValueError('record an intent first (Intent panel or interview)')
		cached = self.get_domain_research(session_id)
		if cached and not force:
			return cached
		lvl = str(level or rec.get('domain_research_level') or 'deep').strip().lower()
		if lvl not in ('shallow', 'medium', 'deep', 'comprehensive', 'academic', 'phd', 'quick'):
			lvl = 'deep'
		query = self._domain_query(intent)
		if self.domain_research_fn is not None:
			result = self.domain_research_fn(rec, intent, lvl)
		else:
			from capabilities.deep_researcher import DeepResearcher
			from core.ai_engine import OllamaModel
			from core.search_engine import DuckDuckGoSearch
			model = self._supervisor_model_for(rec)
			researcher = DeepResearcher(OllamaModel(model_name=model or None), DuckDuckGoSearch())
			result = researcher.research(query, level=lvl)
		report, sources = self._format_competitive_report(
			result if isinstance(result, dict) else {}, query, lvl,
			title='Domain research (first principles)')
		status = str((result or {}).get('status') or 'success') if isinstance(result, dict) else 'error'
		path = ''
		try:
			path = self._write_spec_file(
				rec, f'{self._plan_slug(rec)}-domain-research.md',
				self._plan_file_header(rec, 'Domain research (first principles)',
				                       [f'level: {lvl}', f'status: {status}']) + report + '\n')
		except Exception:
			path = ''
		now = time.time()
		with _LOCK:
			self._modify(
				'INSERT INTO domain_research(session_id, query, level, report, sources, status, path, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(session_id) DO UPDATE SET query=excluded.query, level=excluded.level, report=excluded.report, sources=excluded.sources, status=excluded.status, path=excluded.path, updated_at=excluded.updated_at',
				'INSERT INTO domain_research(session_id, query, level, report, sources, status, path, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (session_id) DO UPDATE SET query=EXCLUDED.query, level=EXCLUDED.level, report=EXCLUDED.report, sources=EXCLUDED.sources, status=EXCLUDED.status, path=EXCLUDED.path, updated_at=EXCLUDED.updated_at',
				(session_id, query[:2000], lvl, report, json.dumps(sources, default=str), status,
				 path, now if cached is None else cached['created_at'], now))
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'domain_research_done', 'ts': now, 'level': lvl,
			'path': path, 'sources': len(sources), 'status': status})
		self.log_supervisor_decision(session_id, {
			'action': 'domain_research', 'text': path, 'confidence': 1.0,
			'reason': f'domain deep research ({lvl}) preceding specification',
			'model': self._supervisor_model_for(rec), 'ts': now},
			'sent' if status in ('success', 'degraded') else 'error')
		return self.get_domain_research(session_id) or {}

	def get_competitive_research(self, session_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM competitive_research WHERE session_id = ?',
			'SELECT * FROM competitive_research WHERE session_id = %s', (session_id,))
		if d is None:
			return None
		try:
			d['sources'] = json.loads(d.get('sources') or '[]')
		except Exception:
			d['sources'] = []
		return d

	def _competitive_query(self, intent: dict, domain_report: str = '') -> str:
		parts = [f"Competitive landscape research for a product with this intent:\n{self._intent_text(intent)}"]
		if domain_report:
			parts.append('Domain research already conducted (build on it, do not redo domain basics):\n'
			             + domain_report[:3000])
		parts.append(
			'Research direct competitors, indirect alternatives, and the status quo (manual/paper/Excel/spreadsheets). '
			'For each: what it does, pricing if public, scale/reach, known weaknesses, and gaps nobody serves. '
			'Finish with the whitespace: unmet jobs and pains a new entrant could own. '
			'Cite every factual claim with a source URL; mark unknowns as unknown instead of guessing.')
		return '\n'.join(parts)

	def _format_competitive_report(self, result: dict, query: str, level: str,
	                               title: str = 'Competitive research') -> tuple[str, list]:
		result = result if isinstance(result, dict) else {}
		answer = str(result.get('answer') or result.get('summary') or result.get('report') or '')
		sources_raw = result.get('sources') or []
		sources: list[dict] = []
		for s in sources_raw if isinstance(sources_raw, list) else []:
			if isinstance(s, dict):
				url = str(s.get('url') or '')
				if url:
					sources.append({'title': str(s.get('title') or '')[:200], 'url': url[:1000]})
			elif s:
				sources.append({'title': '', 'url': str(s)[:1000]})
		if not sources:
			for url in dict.fromkeys(re.findall(r'https?://[^\s)\]]+', answer)):
				sources.append({'title': '', 'url': url.rstrip('.,')})
		lines = [
			f'# {title} (Thuon deep-research capability)', '',
			f'- Level: {level} · Status: {result.get("status") or "success"}'
			f' · Elapsed: {result.get("elapsed_seconds") or "?"}s',
			f'- Query: {query}', '',
			'## Findings', '', answer.strip() or '(no answer text returned)', '',
		]
		findings = result.get('key_findings') or result.get('findings') or []
		if isinstance(findings, list) and findings:
			lines += ['## Key findings', ''] + [f'- {f}' for f in findings] + ['']
		if sources:
			lines += ['## Sources', ''] + [
				f"- {s['title'] + ' — ' if s.get('title') else ''}{s['url']}" for s in sources] + ['']
		trail = result.get('tool_calls') or []
		if isinstance(trail, list) and trail:
			lines += ['## Research trail', ''] + [
				f"- {t.get('tool') or t.get('name') or 'tool'}" for t in trail[:15] if isinstance(t, dict)] + ['']
		return '\n'.join(lines), sources

	def run_competitive_research(self, session_id: str, level: str | None = None,
	                             force: bool = False) -> dict:
		rec = self._require(session_id)
		intent = self.get_intent(session_id)
		if not intent or not (intent.get('goal') or '').strip():
			raise ValueError('record an intent first (Intent panel or interview)')
		cached = self.get_competitive_research(session_id)
		if cached and not force:
			return cached
		lvl = str(level or rec.get('competitive_research_level') or 'deep').strip().lower()
		if lvl not in ('shallow', 'medium', 'deep', 'comprehensive', 'academic', 'phd', 'quick'):
			lvl = 'deep'
		_domain = self.get_domain_research(session_id)
		query = self._competitive_query(intent, (_domain or {}).get('report') or '')
		if self.competitive_research_fn is not None:
			result = self.competitive_research_fn(rec, intent, lvl)
		else:
			from capabilities.deep_researcher import DeepResearcher
			from core.ai_engine import OllamaModel
			from core.search_engine import DuckDuckGoSearch
			model = self._supervisor_model_for(rec)
			researcher = DeepResearcher(OllamaModel(model_name=model or None), DuckDuckGoSearch())
			result = researcher.research(query, level=lvl)
		report, sources = self._format_competitive_report(
			result if isinstance(result, dict) else {}, query, lvl)
		status = str((result or {}).get('status') or 'success') if isinstance(result, dict) else 'error'
		path = ''
		try:
			path = self._write_spec_file(
				rec, f'{self._plan_slug(rec)}-competitive-research.md',
				self._plan_file_header(rec, 'Competitive research (deep research)',
				                       [f'level: {lvl}', f'status: {status}']) + report + '\n')
		except Exception:
			path = ''
		now = time.time()
		with _LOCK:
			self._modify(
				'INSERT INTO competitive_research(session_id, query, level, report, sources, status, path, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(session_id) DO UPDATE SET query=excluded.query, level=excluded.level, report=excluded.report, sources=excluded.sources, status=excluded.status, path=excluded.path, updated_at=excluded.updated_at',
				'INSERT INTO competitive_research(session_id, query, level, report, sources, status, path, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (session_id) DO UPDATE SET query=EXCLUDED.query, level=EXCLUDED.level, report=EXCLUDED.report, sources=EXCLUDED.sources, status=EXCLUDED.status, path=EXCLUDED.path, updated_at=EXCLUDED.updated_at',
				(session_id, query[:2000], lvl, report, json.dumps(sources, default=str), status,
				 path, now if cached is None else cached['created_at'], now))
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'competitive_research_done', 'ts': now, 'level': lvl,
			'path': path, 'sources': len(sources), 'status': status})
		self.log_supervisor_decision(session_id, {
			'action': 'competitive_research', 'text': path, 'confidence': 1.0,
			'reason': f'deep research ({lvl}) for PRD competitive analysis',
			'model': self._supervisor_model_for(rec), 'ts': now},
			'sent' if status in ('success', 'degraded') else 'error')
		return self.get_competitive_research(session_id) or {}

	def _start_competitive_research(self, rec: dict) -> str:
		sid = rec['id']
		cached = self.get_competitive_research(sid)
		if cached:
			return 'cached'
		if sid in self._comp_researching:
			return 'started'
		if self.competitive_research_fn is not None:
			self.run_competitive_research(sid)
			return 'cached'
		self._comp_researching.add(sid)

		def _work():
			try:
				# Domain research precedes competitive research.
				if not self.get_domain_research(sid):
					self.run_domain_research(sid)
				self.run_competitive_research(sid)
			except Exception as exc:
				self.log_supervisor_decision(sid, {
					'action': 'competitive_research', 'confidence': 0,
					'reason': f'research error: {exc}'[:300],
					'model': self._supervisor_model_for(rec), 'ts': time.time()}, 'error')
			finally:
				self._comp_researching.discard(sid)
			# If a spec request is waiting on this, dispatch it now.
			try:
				spec = self.get_spec(sid)
				research = self.get_competitive_research(sid)
				domain = self.get_domain_research(sid)
				if spec and spec.get('status') == 'researching' and research:
					intent = self.get_intent(sid)
					self._dispatch_spec_request(self.get_session(sid) or rec, intent,
					                            research.get('report') or '',
					                            domain_report=(domain or {}).get('report') or '',
					                            source='after_research')
			except Exception:
				pass

		threading.Thread(target=_work, daemon=True, name=f'thuon-comp-research-{sid}').start()
		return 'started'

	def get_spec(self, session_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM session_specs WHERE session_id = ?',
			'SELECT * FROM session_specs WHERE session_id = %s', (session_id,))
		if d is None:
			return None
		try:
			d['critiques'] = json.loads(d.get('critiques') or '[]')
		except Exception:
			d['critiques'] = []
		return d

	def _save_spec(self, session_id: str, **fields) -> dict:
		now = time.time()
		existing = self.get_spec(session_id)
		data = {
			'status': fields.get('status', (existing or {}).get('status') or 'none'),
			'rounds': int(fields.get('rounds', (existing or {}).get('rounds') or 0)),
			'current_spec': fields.get('current_spec', (existing or {}).get('current_spec') or ''),
			'critiques': fields.get('critiques', (existing or {}).get('critiques') or []),
			'last_score': float(fields.get('last_score', (existing or {}).get('last_score') or 0)),
			'last_verdict': fields.get('last_verdict', (existing or {}).get('last_verdict') or ''),
			'last_digest': fields.get('last_digest', (existing or {}).get('last_digest') or ''),
			'spec_path': fields.get('spec_path', (existing or {}).get('spec_path') or ''),
		}
		with _LOCK:
			self._modify(
				'INSERT INTO session_specs(session_id, status, rounds, current_spec, critiques, last_score, last_verdict, last_digest, spec_path, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(session_id) DO UPDATE SET status=excluded.status, rounds=excluded.rounds, current_spec=excluded.current_spec, critiques=excluded.critiques, last_score=excluded.last_score, last_verdict=excluded.last_verdict, last_digest=excluded.last_digest, spec_path=excluded.spec_path, updated_at=excluded.updated_at',
				'INSERT INTO session_specs(session_id, status, rounds, current_spec, critiques, last_score, last_verdict, last_digest, spec_path, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (session_id) DO UPDATE SET status=EXCLUDED.status, rounds=EXCLUDED.rounds, current_spec=EXCLUDED.current_spec, critiques=EXCLUDED.critiques, last_score=EXCLUDED.last_score, last_verdict=EXCLUDED.last_verdict, last_digest=EXCLUDED.last_digest, spec_path=EXCLUDED.spec_path, updated_at=EXCLUDED.updated_at',
				(session_id, data['status'], data['rounds'], data['current_spec'],
				 json.dumps(data['critiques'], default=str), data['last_score'], data['last_verdict'],
				 data['last_digest'], data['spec_path'],
				 now if existing is None else existing['created_at'], now))
		return self.get_spec(session_id) or {}

	def _write_spec_file(self, rec: dict, filename: str, content: str) -> str:
		root = Path(rec.get('cwd') or Path.home())
		dest = root / 'docs' / 'specs' / filename
		dest.parent.mkdir(parents=True, exist_ok=True)
		dest.write_text(content, encoding='utf-8')
		return str(dest)

	def _compose_spec_request(self, intent: dict | None, research_report: str = '',
	                          domain_report: str = '') -> str:
		domain_section = ''
		if domain_report:
			domain_section = (
				'\nDomain research ALREADY CONDUCTED for you by Thuon\'s deep-research capability '
				'(full report in docs/specs/): ground the PRD\'s research-foundation, JTBD, pain-point, '
				'and theory sections in it; do not invent worker problems or evidence not in it:\n'
				+ domain_report[:6000] + '\n'
			)
		research_section = ''
		if research_report:
			research_section = (
				'\nCompetitive research ALREADY CONDUCTED for you by Thuon\'s deep-research capability '
				'(also saved in docs/specs/): use it as the source for PRD section 1 — cite its sources, '
				'and do not invent competitors, prices, or statistics that are not in it:\n'
				+ research_report[:6000] + '\n'
			)
		return (
			'Write a PRD (product requirements document) for the work below. '
			'Write the specification ONLY — do not implement anything yet.\n'
			f'Intent:\n{self._intent_text(intent)}\n'
			+ domain_section + research_section +
			'The PRD must contain these sections:\n'
			+ self._SPEC_SECTIONS + '\n'
			'Requirements must be testable statements an implementer could verify one by one. '
			'Where information is missing, list it openly under Open questions (TBD) instead of inventing answers.\n'
			f'End your reply with a line containing exactly: {self._SPEC_MARKER}'
		)

	def _dispatch_spec_request(self, rec: dict, intent: dict, research_report: str = '',
	                           domain_report: str = '', source: str = 'manual') -> dict:
		session_id = rec['id']
		self._save_spec(session_id, status='drafting', rounds=0, critiques=[],
		                current_spec='', last_score=0, last_verdict='', last_digest='')
		try:
			path = self._write_spec_file(
				rec, f'{self._plan_slug(rec)}-prd-request.md',
				self._plan_file_header(rec, 'PRD request', [f'source: {source}'])
				+ self._intent_text(intent) + '\n\n## Request sent to agent\n\n'
				+ self._compose_spec_request(intent, research_report, domain_report) + '\n')
			self._save_spec(session_id, spec_path=path)
		except Exception:
			pass
		out = self.prompt(session_id, self._compose_spec_request(intent, research_report, domain_report), enter=True)
		try:
			digest = str(hash('\n'.join(self._plain_tail(out.get('scrollback') or '', 120))))
			self._save_spec(session_id, last_digest=digest)
		except Exception:
			pass
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'spec_requested', 'ts': time.time(), 'source': source,
			'competitive_research': bool(research_report), 'domain_research': bool(domain_report)})
		return self.get_spec(session_id) or {}

	def request_spec(self, session_id: str, source: str = 'manual') -> dict:
		rec = self._require(session_id)
		intent = self.get_intent(session_id)
		if not intent or not (intent.get('goal') or '').strip():
			raise ValueError('record an intent first (Intent panel or interview)')
		# Deep research precedes everything: domain research first
		# (first-principles, theory, customers), then competitive
		# research — both cached, both written to docs/specs/.
		domain = self.get_domain_research(session_id)
		research = self.get_competitive_research(session_id)
		if domain and research:
			return self._dispatch_spec_request(rec, intent, research.get('report') or '',
			                                   domain_report=domain.get('report') or '', source=source)
		if self.domain_research_fn is not None or self.competitive_research_fn is not None:
			if not domain and self.domain_research_fn is not None:
				domain = self.run_domain_research(session_id)
			if not research and self.competitive_research_fn is not None:
				research = self.run_competitive_research(session_id)
			if domain or research:
				return self._dispatch_spec_request(
					rec, intent, (research or {}).get('report') or '',
					domain_report=(domain or {}).get('report') or '', source=source)
		self._save_spec(session_id, status='researching', rounds=0, critiques=[],
		                current_spec='', last_score=0, last_verdict='', last_digest='')
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'spec_research_started', 'ts': time.time(), 'source': source,
			'level': rec.get('competitive_research_level') or 'deep'})
		self._start_competitive_research(rec)
		return self.get_spec(session_id) or {}

	def approve_spec(self, session_id: str, source: str = 'manual') -> dict:
		rec = self._require(session_id)
		spec = self.get_spec(session_id)
		if not spec or not (spec.get('current_spec') or '').strip():
			raise ValueError('no PRD to approve yet')
		self._save_spec(session_id, status='approved')
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'spec_approved', 'ts': time.time(), 'source': source,
			'score': spec.get('last_score') or 0})
		self.log_supervisor_decision(session_id, {
			'action': 'spec_approve', 'text': 'PRD approved; developing implementation plan',
			'confidence': float(spec.get('last_score') or 0),
			'reason': f'PRD approved ({source}); developing plan', 'model': 'manual',
			'ts': time.time()}, 'sent')
		# A complete PRD is the input to planning.
		self.request_plan(session_id, source='spec_approved')
		return self.get_spec(session_id) or {}

	def revise_spec(self, session_id: str, issues: list | None = None) -> dict:
		rec = self._require(session_id)
		spec = self.get_spec(session_id)
		if not spec:
			raise ValueError('no PRD to revise')
		if not issues:
			last = (spec.get('critiques') or [{}])[-1]
			issues = last.get('issues') or ['address the supervisor completeness critique and resubmit the PRD']
		issues_txt = '\n'.join(f'- {i}' for i in issues)
		self.prompt(session_id,
		            'Revise the PRD (completeness review) — do not implement yet. Address:\n'
		            f'{issues_txt}\n'
		            f'End the revised PRD with a line containing exactly: {self._SPEC_MARKER}',
		            enter=True)
		self._save_spec(session_id, status='drafting', last_digest='')
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'spec_revision_requested', 'ts': time.time(), 'source': 'manual',
			'issues': list(issues)[:3]})
		return self.get_spec(session_id) or {}

	def abandon_spec(self, session_id: str) -> dict:
		rec = self._require(session_id)
		spec = self.get_spec(session_id) or {}
		path = spec.get('spec_path') or ''
		try:
			path = self._write_spec_file(
				rec, f'{self._plan_slug(rec)}-prd.md',
				self._plan_file_header(rec, 'PRD (abandoned)', ['status: abandoned'])
				+ (spec.get('current_spec') or '(no PRD text recorded)') + '\n')
		except Exception:
			pass
		return self._save_spec(session_id, status='abandoned', spec_path=path)

	def _validate_spec_review(self, raw, rec: dict, spec_text: str = '') -> dict:
		threshold = rec.get('spec_ready_threshold')
		threshold = 0.8 if threshold is None else min(1.0, max(0.0, float(threshold)))
		out = {'verdict': 'revise', 'score': 0.0, 'issues': ['reviewer response unusable'],
		       'strengths': [], 'summary': '', 'threshold': threshold}
		if not isinstance(raw, dict):
			return out
		verdict = str(raw.get('verdict') or 'revise').strip().lower()
		if verdict not in ('ready', 'revise'):
			verdict = 'revise'
		try:
			score = min(1.0, max(0.0, float(raw.get('score') or 0)))
		except (TypeError, ValueError):
			score = 0.0
		def _strs(v):
			if isinstance(v, list):
				return [str(x)[:300] for x in v[:8] if str(x).strip()]
			return [str(v)[:300]] if v else []
		if verdict == 'ready' and score < threshold:
			verdict = 'revise'
		out.update({'verdict': verdict, 'score': score, 'issues': _strs(raw.get('issues')),
		            'strengths': _strs(raw.get('strengths')), 'summary': str(raw.get('summary') or '')[:500]})
		if out['verdict'] == 'revise' and not out['issues']:
			out['issues'] = ['revise: fill the gaps named in the summary and resubmit the PRD']
		# Deterministic completeness gate: a ready verdict cannot paper
		# over missing mandatory sections or uncited market claims.
		missing = self._spec_missing_sections(spec_text) if spec_text else []
		if missing:
			out['verdict'] = 'revise'
			gate_issues = [f'Missing required PRD section: {label}' for label in missing]
			out['issues'] = gate_issues + [i for i in out['issues'] if i not in gate_issues]
		return out

	def _decide_spec_review(self, rec: dict, spec_text: str, tail_lines: list[str]) -> dict:
		intent = self.get_intent(rec['id'])
		research = self.get_competitive_research(rec['id']) if rec.get('id') else None
		domain = self.get_domain_research(rec['id']) if rec.get('id') else None
		context = {
			'session': {k: rec.get(k) for k in ('id', 'label', 'kind', 'cwd', 'branch', 'state')},
			'intent': ({k: intent.get(k) for k in self._INTENT_FIELDS} if intent else None),
			'spec': spec_text,
			'round': int((self.get_spec(rec['id']) or {}).get('rounds') or 0) + 1,
			'competitive_research': (research or {}).get('report') or '',
			'domain_research': (domain or {}).get('report') or '',
		}
		if self.spec_reviewer_fn is not None:
			return self._validate_spec_review(self.spec_reviewer_fn(context), rec, spec_text)
		model = self._supervisor_model_for(rec)
		if self._supervisor_llm is None or self._supervisor_llm_model != model:
			from core.ai_engine import OllamaModel
			self._supervisor_llm = OllamaModel(model_name=model or None)
			self._supervisor_llm_model = model
		prompt = (
			'You are the supervisory agent reviewing a PRD (product requirements document) written by another agent. '
			'Judge COMPLETENESS only; do not implement or rewrite it.\n'
			f"Session: {context['session']}\nIntent:\n{self._intent_text(intent)}\n"
			f'PRD (round {context["round"]}):\n---\n{spec_text[-8000:]}\n---\n'
			+ (f'Domain deep-research report (Thuon capability — cross-check the PRD\'s first-principles problem, '
			   f'worker pain points, prior attempts, theory, and customer claims against it; invented evidence is blocking):\n'
			   f'---\n{context["domain_research"][:4000]}\n---\n' if context['domain_research'] else '')
			+ (f'Deep-research competitive report (Thuon capability — cross-check the PRD\'s competitive claims '
			   f'against it; invented competitors/prices or missing citations are blocking issues):\n'
			   f'---\n{context["competitive_research"][:4000]}\n---\n' if context['competitive_research'] else '')
			+ 'Completeness checklist: (0) product philosophy crystal-clear FIRST — a category-defining thesis with '
			'numbered design axioms and what the product refuses to be; (1) deep competitive research — direct/indirect/'
			'status-quo alternatives, feature-by-feature comparison against the best-in-class leaders with a parity '
			'matrix (every material leader feature Adopt/Exceed/Waive-with-rationale; silent omissions are defects), '
			'pricing, sourced gaps (uncited claims are defects); '
			'(2) jobs to be done per segment (functional/emotional/social, forces, job map); (3) pain points evidenced '
			'(root cause, severity, source) with pain->response traceability; (4) TRIZ analysis — the core contradiction, '
			'Ideal Final Result, available resources, inventive principles applied, resulting design moves; '
			'(5) innovation/differentiation derived from the gaps and TRIZ results, with a deep, wide moat that cannot '
			'be bridged with just code (data/network effects, distribution, regulation, exclusive access, trust/embedding) '
			'— a feature list or "better AI" is NOT a moat and is a blocking defect; '
			'(6) clear-eyed goals — non-goals, accepted tradeoffs, kill criteria; then users/actors, numbered testable '
			'functional requirements, non-functional requirements, constraints/assumptions, open questions surfaced as TBD '
			'(hiding unknowns = incomplete), measurable success/acceptance criteria, scope/dependencies/risks.\n'
			'Verdict "ready" only if an implementer could build from it without inventing requirements. '
			'Otherwise list each missing section, vague requirement, or unanswered question as an actionable issue.\n'
			'Reply with ONLY JSON: {"verdict":"ready"|"revise","score":0.0,"strengths":["..."],"issues":["..."],"summary":"short"}'
		)
		raw = self._parse_supervisor_json(self._supervisor_llm.generate_text(prompt))
		review = self._validate_spec_review(raw, rec, spec_text)
		review['model'] = model or getattr(self._supervisor_llm, 'model_name', '')
		return review

	def _review_spec(self, full: dict, tail_lines: list[str], digest: str) -> str:
		"""Review the current PRD draft; revise, approve-to-plan, or escalate."""
		sid = full['id']
		spec = self.get_spec(sid)
		if not spec:
			return 'escalate'
		fresh = self.get_session(sid) or full
		spec_text = self._extract_plan_text(tail_lines)
		now = time.time()
		review = self._decide_spec_review(fresh, spec_text, tail_lines)
		rounds = int(spec.get('rounds') or 0) + 1
		critiques = list(spec.get('critiques') or []) + [{
			'round': rounds, 'ts': now, 'verdict': review['verdict'], 'score': review['score'],
			'issues': review['issues'], 'strengths': review.get('strengths') or [],
			'summary': review.get('summary') or '', 'model': review.get('model') or '',
		}]
		self._append_event(fresh, {'type': 'spec_reviewed', 'ts': now, 'round': rounds,
		                           'verdict': review['verdict'], 'score': review['score'],
		                           'issues': review['issues'][:3]})
		round_path = ''
		try:
			intent0 = self.get_intent(sid)
			critique_md = (
				f"\n\n## Supervisor completeness review — round {rounds}\n\n"
				f"- Verdict: **{review['verdict']}** · score {review['score']} · model {review.get('model') or ''}\n"
				f"- Summary: {review.get('summary') or ''}\n")
			if review.get('strengths'):
				critique_md += '\nStrengths:\n' + '\n'.join(f"- {s}" for s in review['strengths']) + '\n'
			if review['issues']:
				critique_md += '\nGaps/issues to address:\n' + '\n'.join(f'- {i}' for i in review['issues']) + '\n'
			round_path = self._write_spec_file(
				fresh, f'{self._plan_slug(fresh)}-prd-round-{rounds}.md',
				self._plan_file_header(fresh, f'PRD — round {rounds}',
				                       [f'verdict: {review["verdict"]}', f'score: {review["score"]}'])
				+ f"## Intent\n\n{self._intent_text(intent0)}\n\n## PRD (round {rounds})\n\n{spec_text}\n"
				+ critique_md)
		except Exception:
			round_path = ''
		base_decision = {'action': 'spec_review', 'confidence': review['score'],
		                 'reason': review.get('summary') or '; '.join(review['issues'])[:300],
		                 'model': review.get('model') or '', 'ts': now, 'text': spec_text[:200]}
		max_rounds = max(1, int(fresh.get('spec_max_rounds') or 4))
		if review['verdict'] == 'ready':
			final_path = round_path
			try:
				intent_r = self.get_intent(sid)
				final_path = self._write_spec_file(
					fresh, f'{self._plan_slug(fresh)}-prd.md',
					self._plan_file_header(fresh, 'PRD (complete)',
					                       ['status: ready', f'score: {review["score"]}', f'round: {rounds}'])
					+ f"## Intent\n\n{self._intent_text(intent_r)}\n\n## PRD\n\n{spec_text}\n\n"
					+ f"## Supervisor review\n\nVerdict **ready** (score {review['score']}): "
					+ f"{review.get('summary') or ''}\n")
			except Exception:
				pass
			if fresh.get('spec_first'):
				self._save_spec(sid, status='approved', rounds=rounds, current_spec=spec_text,
				                critiques=critiques, last_score=review['score'],
				                last_verdict='ready', last_digest=digest, spec_path=final_path)
				self._append_event(self.get_session(sid) or fresh, {
					'type': 'spec_approved', 'ts': now, 'source': 'supervisor', 'score': review['score']})
				self.log_supervisor_decision(sid, {**base_decision, 'action': 'spec_approve',
				                                   'text': 'PRD complete; developing implementation plan'}, 'sent')
				self.request_plan(sid, source='spec_ready')
			else:
				self._save_spec(sid, status='ready', rounds=rounds, current_spec=spec_text,
				                critiques=critiques, last_score=review['score'],
				                last_verdict='ready', last_digest=digest, spec_path=final_path)
				self._append_event(self.get_session(sid) or fresh, {
					'type': 'spec_ready', 'ts': now, 'score': review['score']})
				self.log_supervisor_decision(sid, base_decision, 'escalated')
			return 'sent' if fresh.get('spec_first') else 'escalate'
		if rounds >= max_rounds:
			self._save_spec(sid, status='needs_human', rounds=rounds, current_spec=spec_text,
			                critiques=critiques, last_score=review['score'],
			                last_verdict='revise', last_digest=digest, spec_path=round_path)
			self._append_event(self.get_session(sid) or fresh, {
				'type': 'waiting', 'ts': now,
				'label': f'PRD needs human review after {rounds} round(s)'})
			self._notify('PRD needs your review',
			             f"{fresh.get('label') or sid}: PRD scored {review['score']} after {rounds} round(s).", sid)
			self.log_supervisor_decision(sid, base_decision, 'escalated')
			return 'escalate'
		self._save_spec(sid, status='revising', rounds=rounds, current_spec=spec_text,
		                critiques=critiques, last_score=review['score'],
		                last_verdict='revise', last_digest=digest, spec_path=round_path)
		issues_txt = '\n'.join(f'- {i}' for i in review['issues'])
		self.prompt(sid,
		            'Your PRD is incomplete. Revise it (still specification only — do not implement) to address:\n'
		            f'{issues_txt}\n'
		            f'End the revised PRD with a line containing exactly: {self._SPEC_MARKER}',
		            enter=True)
		self._append_event(self.get_session(sid) or fresh, {
			'type': 'spec_revision_requested', 'ts': now, 'round': rounds,
			'issues': review['issues'][:3]})
		self._save_spec(sid, status='drafting')
		self.log_supervisor_decision(sid, base_decision, 'sent')
		return 'sent'

	def _start_spec_review(self, full: dict, tail_lines: list[str], digest: str) -> str:
		sid = full['id']
		if sid in self._spec_reviewing:
			return 'started'
		self._spec_reviewing.add(sid)

		def _work() -> str:
			try:
				result = self._review_spec(self.get_session(sid) or full, tail_lines, digest)
			except Exception as exc:
				result = 'escalate'
				self.log_supervisor_decision(sid, {
					'action': 'spec_review', 'confidence': 0,
					'reason': f'spec review error: {exc}'[:300],
					'model': self._supervisor_model_for(full), 'ts': time.time()}, 'error')
			finally:
				self._spec_reviewing.discard(sid)
			return result

		if self.spec_reviewer_fn is not None:
			return _work()
		threading.Thread(target=_work, daemon=True, name=f'thuon-spec-review-{sid}').start()
		return 'started'

	# ── Plan-first loop: draft -> supervisor review -> revise/implement ──

	_PLAN_MARKER = 'PLAN_READY_FOR_REVIEW'

	def get_plan(self, session_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM session_plans WHERE session_id = ?',
			'SELECT * FROM session_plans WHERE session_id = %s', (session_id,))
		if d is None:
			return None
		try:
			d['critiques'] = json.loads(d.get('critiques') or '[]')
		except Exception:
			d['critiques'] = []
		return d

	def _save_plan(self, session_id: str, **fields) -> dict:
		now = time.time()
		existing = self.get_plan(session_id)
		data = {
			'status': fields.get('status', (existing or {}).get('status') or 'none'),
			'rounds': int(fields.get('rounds', (existing or {}).get('rounds') or 0)),
			'current_plan': fields.get('current_plan', (existing or {}).get('current_plan') or ''),
			'critiques': fields.get('critiques', (existing or {}).get('critiques') or []),
			'last_score': float(fields.get('last_score', (existing or {}).get('last_score') or 0)),
			'last_verdict': fields.get('last_verdict', (existing or {}).get('last_verdict') or ''),
			'last_digest': fields.get('last_digest', (existing or {}).get('last_digest') or ''),
			'plan_path': fields.get('plan_path', (existing or {}).get('plan_path') or ''),
		}
		with _LOCK:
			self._modify(
				'INSERT INTO session_plans(session_id, status, rounds, current_plan, critiques, last_score, last_verdict, last_digest, plan_path, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(session_id) DO UPDATE SET status=excluded.status, rounds=excluded.rounds, current_plan=excluded.current_plan, critiques=excluded.critiques, last_score=excluded.last_score, last_verdict=excluded.last_verdict, last_digest=excluded.last_digest, plan_path=excluded.plan_path, updated_at=excluded.updated_at',
				'INSERT INTO session_plans(session_id, status, rounds, current_plan, critiques, last_score, last_verdict, last_digest, plan_path, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (session_id) DO UPDATE SET status=EXCLUDED.status, rounds=EXCLUDED.rounds, current_plan=EXCLUDED.current_plan, critiques=EXCLUDED.critiques, last_score=EXCLUDED.last_score, last_verdict=EXCLUDED.last_verdict, last_digest=EXCLUDED.last_digest, plan_path=EXCLUDED.plan_path, updated_at=EXCLUDED.updated_at',
				(session_id, data['status'], data['rounds'], data['current_plan'],
				 json.dumps(data['critiques'], default=str), data['last_score'], data['last_verdict'],
				 data['last_digest'], data['plan_path'],
				 now if existing is None else existing['created_at'], now))
		return self.get_plan(session_id) or {}

	def _intent_text(self, intent: dict | None) -> str:
		if not intent:
			return '(no intent recorded)'
		parts = []
		for label, key in (('Product philosophy', 'philosophy'), ('Target customers', 'customers'), ('Goal', 'goal'), ('Deliverables', 'deliverables'),
		                   ('Constraints/non-goals', 'constraints'), ('Success', 'success_criteria'),
		                   ('Context', 'context')):
			if intent.get(key):
				parts.append(f'{label}: {intent[key]}')
		return '\n'.join(parts) or '(empty intent)'

	def _compose_plan_request(self, intent: dict | None, spec_text: str = '') -> str:
		spec_section = ''
		if spec_text:
			spec_section = (
				'\nApproved PRD (source of truth — trace every plan step to requirement IDs in it; '
				f'cover every FR, respect non-goals/constraints):\n{spec_text[:6000]}\n'
			)
		return (
			'Before implementing anything, produce a PLAN for the work below and then STOP. '
			'Do not write or edit implementation code yet.\n'
			f'Intent:\n{self._intent_text(intent)}\n'
			+ spec_section
			+ 'Your plan must contain these sections:\n'
			'1) Restated goal and key assumptions\n'
			'2) Ordered steps, with dependencies between them\n'
			'3) Risks and how each is mitigated\n'
			'4) How each step will be verified (tests/checks)\n'
			'5) Explicitly out of scope / non-goals\n'
			'Be concrete enough to execute without further clarification. '
			f'End your reply with a line containing exactly: {self._PLAN_MARKER}'
		)

	def _compose_implementation_prompt(self, plan_text: str, intent: dict | None) -> str:
		return (
			'Plan approved. Implement it now, step by step, verifying each step before moving on.\n'
			f'Intent:\n{self._intent_text(intent)}\n'
			f'Approved plan:\n{(plan_text or "")[:6000]}\n'
			'Start with the first step now.'
		)

	def _plan_slug(self, rec: dict) -> str:
		raw = re.sub(r'[^a-z0-9]+', '-', (rec.get('label') or rec.get('kind') or 'plan').lower()).strip('-')[:40]
		return f'{raw or "plan"}-{(rec.get("id") or "")[-6:]}'

	def _write_plan_file(self, rec: dict, filename: str, content: str) -> str:
		"""Always persist plans/iterations under docs/plans/ in the repo."""
		root = Path(rec.get('cwd') or Path.home())
		dest = root / 'docs' / 'plans' / filename
		dest.parent.mkdir(parents=True, exist_ok=True)
		dest.write_text(content, encoding='utf-8')
		return str(dest)

	def _plan_file_header(self, rec: dict, title: str, extra: list[str] | None = None) -> str:
		lines = [f'# {title}', '',
		         f"- Session: `{rec.get('id')}` ({rec.get('label') or ''})",
		         f"- Harness: {rec.get('kind')} · cwd: `{rec.get('cwd')}`"]
		if rec.get('branch'):
			lines.append(f"- Branch: `{rec['branch']}`")
		for line in extra or []:
			lines.append(f'- {line}')
		lines.append('')
		return '\n'.join(lines)

	def request_plan(self, session_id: str, source: str = 'manual') -> dict:
		rec = self._require(session_id)
		intent = self.get_intent(session_id)
		if not intent or not (intent.get('goal') or '').strip():
			raise ValueError('record an intent first (Intent panel or interview)')
		spec = self.get_spec(session_id)
		spec_text = ''
		if rec.get('spec_first'):
			if not spec or spec.get('status') not in ('ready', 'approved', 'implementing'):
				raise ValueError('complete the PRD first (spec-first is on): request and approve the spec')
			spec_text = spec.get('current_spec') or ''
		elif spec and spec.get('status') in ('ready', 'approved', 'implementing'):
			spec_text = spec.get('current_spec') or ''
		self._save_plan(session_id, status='drafting', rounds=0, critiques=[],
		                current_plan='', last_score=0, last_verdict='', last_digest='')
		try:
			path = self._write_plan_file(
				rec, f'{self._plan_slug(rec)}-request.md',
				self._plan_file_header(rec, 'Plan request', [f'source: {source}'])
				+ self._intent_text(intent) + '\n\n## Request sent to agent\n\n'
				+ self._compose_plan_request(intent, spec_text) + '\n')
			self._save_plan(session_id, plan_path=path)
		except Exception:
			pass
		out = self.prompt(session_id, self._compose_plan_request(intent, spec_text), enter=True)
		try:
			digest = str(hash('\n'.join(self._plain_tail(out.get('scrollback') or '', 120))))
			self._save_plan(session_id, last_digest=digest)
		except Exception:
			pass
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'plan_requested', 'ts': time.time(), 'source': source})
		return self.get_plan(session_id) or {}

	def approve_plan(self, session_id: str, source: str = 'manual') -> dict:
		rec = self._require(session_id)
		plan = self.get_plan(session_id)
		if not plan or not (plan.get('current_plan') or '').strip():
			raise ValueError('no plan to approve yet')
		intent = self.get_intent(session_id)
		self.prompt(session_id, self._compose_implementation_prompt(plan['current_plan'], intent), enter=True)
		self._save_plan(session_id, status='implementing')
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'plan_implementation_started', 'ts': time.time(), 'source': source})
		self.log_supervisor_decision(session_id, {
			'action': 'plan_implement', 'text': 'implement approved plan', 'confidence': 1.0,
			'reason': f'human approved plan ({source})', 'model': 'manual', 'ts': time.time(),
		}, 'sent')
		return self.get_plan(session_id) or {}

	def revise_plan(self, session_id: str, issues: list | None = None) -> dict:
		rec = self._require(session_id)
		plan = self.get_plan(session_id)
		if not plan:
			raise ValueError('no plan to revise')
		if not issues:
			last = (plan.get('critiques') or [{}])[-1]
			issues = last.get('issues') or ['address the supervisor critique and resubmit the plan']
		issues_txt = '\n'.join(f'- {i}' for i in issues)
		self.prompt(session_id,
		            'Revise your plan before implementation (address these points, then stop):\n'
		            f'{issues_txt}\n'
		            f'End the revised plan with a line containing exactly: {self._PLAN_MARKER}',
		            enter=True)
		self._save_plan(session_id, status='drafting', last_digest='')
		self._append_event(self.get_session(session_id) or rec, {
			'type': 'plan_revision_requested', 'ts': time.time(), 'source': 'manual',
			'issues': list(issues)[:3]})
		return self.get_plan(session_id) or {}

	def abandon_plan(self, session_id: str) -> dict:
		rec = self._require(session_id)
		plan = self.get_plan(session_id) or {}
		path = plan.get('plan_path') or ''
		try:
			path = self._write_plan_file(
				rec, f'{self._plan_slug(rec)}.md',
				self._plan_file_header(rec, 'Plan (abandoned)', ['status: abandoned'])
				+ (plan.get('current_plan') or '(no plan text recorded)') + '\n')
		except Exception:
			pass
		return self._save_plan(session_id, status='abandoned', plan_path=path)

	def _extract_plan_text(self, tail_lines: list[str]) -> str:
		# Prefer text from the last plan heading/marker-ish line onward.
		text = '\n'.join(tail_lines)
		lower = [ln.lower() for ln in tail_lines]
		start = 0
		for i, ln in enumerate(lower):
			if any(k in ln for k in ('plan', 'prd', 'product requirements', 'specification')) \
					and ('#' in ln or ln.strip().endswith(('plan', 'prd')) or '##' in ln):
				start = i
		return '\n'.join(tail_lines[start:])[-8000:]

	def _validate_plan_review(self, raw, rec: dict) -> dict:
		threshold = rec.get('plan_ready_threshold')
		threshold = 0.75 if threshold is None else min(1.0, max(0.0, float(threshold)))
		out = {'verdict': 'revise', 'score': 0.0, 'issues': ['reviewer response unusable'],
		       'strengths': [], 'summary': '', 'threshold': threshold}
		if not isinstance(raw, dict):
			return out
		verdict = str(raw.get('verdict') or 'revise').strip().lower()
		if verdict not in ('ready', 'revise'):
			verdict = 'revise'
		try:
			score = min(1.0, max(0.0, float(raw.get('score') or 0)))
		except (TypeError, ValueError):
			score = 0.0
		def _strs(v):
			if isinstance(v, list):
				return [str(x)[:300] for x in v[:6] if str(x).strip()]
			return [str(v)[:300]] if v else []
		if verdict == 'ready' and score < threshold:
			verdict = 'revise'
		out.update({'verdict': verdict, 'score': score, 'issues': _strs(raw.get('issues')),
		            'strengths': _strs(raw.get('strengths')), 'summary': str(raw.get('summary') or '')[:500]})
		if out['verdict'] == 'revise' and not out['issues']:
			out['issues'] = ['revise: address the summary and resubmit the plan']
		return out

	def _decide_plan_review(self, rec: dict, plan_text: str, tail_lines: list[str]) -> dict:
		intent = self.get_intent(rec['id'])
		context = {
			'session': {k: rec.get(k) for k in ('id', 'label', 'kind', 'cwd', 'branch', 'state')},
			'intent': ({k: intent.get(k) for k in self._INTENT_FIELDS} if intent else None),
			'plan': plan_text,
			'round': int((self.get_plan(rec['id']) or {}).get('rounds') or 0) + 1,
		}
		if self.plan_reviewer_fn is not None:
			return self._validate_plan_review(self.plan_reviewer_fn(context), rec)
		model = self._supervisor_model_for(rec)
		if self._supervisor_llm is None or self._supervisor_llm_model != model:
			from core.ai_engine import OllamaModel
			self._supervisor_llm = OllamaModel(model_name=model or None)
			self._supervisor_llm_model = model
		prompt = (
			'You are the supervisory agent reviewing a plan produced by another coding agent. '
			'Do NOT implement anything; judge the plan only.\n'
			f"Session: {context['session']}\nIntent:\n{self._intent_text(intent)}\n"
			f'Plan (round {context["round"]}):\n---\n{plan_text[-8000:]}\n---\n'
			'Score 0-1 on: completeness against the intent, concrete ordered steps with dependencies, '
			'risks and mitigations, a verification method per step, adherence to constraints, '
			'and scope discipline (no unrequested extras).\n'
			'Verdict "ready" only if an implementer could execute it without further clarification. '
			'Otherwise verdict "revise" with specific, actionable issues the agent must fix in the plan.\n'
			'Reply with ONLY JSON: {"verdict":"ready"|"revise","score":0.0,"strengths":["..."],"issues":["..."],"summary":"short"}'
		)
		raw = self._parse_supervisor_json(self._supervisor_llm.generate_text(prompt))
		review = self._validate_plan_review(raw, rec)
		review['model'] = model or getattr(self._supervisor_llm, 'model_name', '')
		return review

	def _review_plan(self, full: dict, tail_lines: list[str], digest: str) -> str:
		"""Review the current draft plan; revise or implement. Returns outcome."""
		sid = full['id']
		plan = self.get_plan(sid)
		if not plan:
			return 'escalate'
		fresh = self.get_session(sid) or full
		plan_text = self._extract_plan_text(tail_lines)
		now = time.time()
		review = self._decide_plan_review(fresh, plan_text, tail_lines)
		rounds = int(plan.get('rounds') or 0) + 1
		critiques = list(plan.get('critiques') or []) + [{
			'round': rounds, 'ts': now, 'verdict': review['verdict'], 'score': review['score'],
			'issues': review['issues'], 'strengths': review.get('strengths') or [],
			'summary': review.get('summary') or '', 'model': review.get('model') or '',
		}]
		self._append_event(fresh, {'type': 'plan_reviewed', 'ts': now, 'round': rounds,
		                           'verdict': review['verdict'], 'score': review['score'],
		                           'issues': review['issues'][:3]})
		round_path = ''
		try:
			intent0 = self.get_intent(sid)
			critique_md = (
				f"\n\n## Supervisor review — round {rounds}\n\n"
				f"- Verdict: **{review['verdict']}** · score {review['score']} · model {review.get('model') or ''}\n"
				f"- Summary: {review.get('summary') or ''}\n")
			if review.get('strengths'):
				critique_md += '\nStrengths:\n' + '\n'.join(f"- {s}" for s in review['strengths']) + '\n'
			if review['issues']:
				critique_md += '\nIssues to address:\n' + '\n'.join(f'- {i}' for i in review['issues']) + '\n'
			round_path = self._write_plan_file(
				fresh, f'{self._plan_slug(fresh)}-round-{rounds}.md',
				self._plan_file_header(fresh, f'Plan — round {rounds}',
				                       [f'verdict: {review["verdict"]}', f'score: {review["score"]}'])
				+ f"## Intent\n\n{self._intent_text(intent0)}\n\n## Plan (round {rounds})\n\n{plan_text}\n"
				+ critique_md)
		except Exception:
			round_path = ''
		base_decision = {'action': 'plan_review', 'confidence': review['score'],
		                 'reason': review.get('summary') or '; '.join(review['issues'])[:300],
		                 'model': review.get('model') or '', 'ts': now, 'text': plan_text[:200]}
		max_rounds = max(1, int(fresh.get('plan_max_rounds') or 3))
		if review['verdict'] == 'ready':
			final_path = round_path
			try:
				intent_r = self.get_intent(sid)
				final_path = self._write_plan_file(
					fresh, f'{self._plan_slug(fresh)}.md',
					self._plan_file_header(fresh, 'Approved plan',
					                       [f'status: ready to implement', f'score: {review["score"]}',
					                        f'round: {rounds}'])
					+ f"## Intent\n\n{self._intent_text(intent_r)}\n\n## Plan\n\n{plan_text}\n\n"
					+ f"## Supervisor review\n\nVerdict **ready** (score {review['score']}): "
					+ f"{review.get('summary') or ''}\n")
			except Exception:
				pass
			self._save_plan(sid, status='ready', rounds=rounds, current_plan=plan_text,
			                critiques=critiques, last_score=review['score'],
			                last_verdict='ready', last_digest=digest, plan_path=final_path)
			self._append_event(self.get_session(sid) or fresh,
			                   {'type': 'plan_ready', 'ts': now, 'score': review['score']})
			intent = self.get_intent(sid)
			self.prompt(sid, self._compose_implementation_prompt(plan_text, intent), enter=True)
			self._save_plan(sid, status='implementing')
			self._append_event(self.get_session(sid) or fresh,
			                   {'type': 'plan_implementation_started', 'ts': now, 'source': 'supervisor'})
			self.log_supervisor_decision(sid, {**base_decision, 'action': 'plan_implement',
			                                   'text': 'implement approved plan'}, 'sent')
			return 'sent'
		if rounds >= max_rounds:
			self._save_plan(sid, status='needs_human', rounds=rounds, current_plan=plan_text,
			                critiques=critiques, last_score=review['score'],
			                last_verdict='revise', last_digest=digest, plan_path=round_path)
			self._append_event(self.get_session(sid) or fresh, {
				'type': 'waiting', 'ts': now, 'label': f'plan needs human review after {rounds} round(s)'})
			self._notify('Plan needs your review',
			             f"{fresh.get('label') or sid}: plan scored {review['score']} after {rounds} round(s).", sid)
			self.log_supervisor_decision(sid, base_decision, 'escalated')
			return 'escalate'
		self._save_plan(sid, status='revising', rounds=rounds, current_plan=plan_text,
		                critiques=critiques, last_score=review['score'],
		                last_verdict='revise', last_digest=digest, plan_path=round_path)
		issues_txt = '\n'.join(f'- {i}' for i in review['issues'])
		self.prompt(sid,
		            'Your plan needs revision before implementation. Do not implement yet. '
		            f'Revise the plan to address:\n{issues_txt}\n'
		            f'End the revised plan with a line containing exactly: {self._PLAN_MARKER}',
		            enter=True)
		self._append_event(self.get_session(sid) or fresh, {
			'type': 'plan_revision_requested', 'ts': now, 'round': rounds,
			'issues': review['issues'][:3]})
		# The revision you are about to receive is a new draft.
		self._save_plan(sid, status='drafting')
		self.log_supervisor_decision(sid, base_decision, 'sent')
		return 'sent'

	def _start_plan_review(self, full: dict, tail_lines: list[str], digest: str) -> str:
		sid = full['id']
		if sid in self._plan_reviewing:
			return 'started'
		self._plan_reviewing.add(sid)

		def _work() -> str:
			try:
				result = self._review_plan(self.get_session(sid) or full, tail_lines, digest)
			except Exception as exc:
				result = 'escalate'
				self.log_supervisor_decision(sid, {
					'action': 'plan_review', 'confidence': 0,
					'reason': f'plan review error: {exc}'[:300],
					'model': self._supervisor_model_for(full), 'ts': time.time()}, 'error')
			finally:
				self._plan_reviewing.discard(sid)
			return result

		if self.plan_reviewer_fn is not None:
			return _work()
		threading.Thread(target=_work, daemon=True, name=f'thuon-plan-review-{sid}').start()
		return 'started'

	# ── Launch templates ────────────────────────────────────────────────

	_TEMPLATE_KEYS = ('label', 'kind', 'command', 'cwd', 'worktree', 'branch', 'cols', 'rows',
	                  'project_id', 'harness_session_id', 'auto_continue', 'auto_continue_text',
	                  'auto_resume_goal', 'idle_seconds', 'auto_resume_dead', 'stalled_seconds',
	                  'max_auto_per_hour', 'initial_prompt', 'supervisor_enabled',
	                  'supervisor_threshold', 'supervisor_dry_run', 'supervisor_model',
	                  'supervisor_proactive', 'plan_first', 'plan_max_rounds', 'plan_ready_threshold',
	                  'spec_first', 'spec_max_rounds', 'spec_ready_threshold', 'competitive_research_level',
	                  'domain_research_level')

	def sanitize_template_payload(self, payload: dict | None) -> dict:
		out: dict[str, object] = {}
		for key in self._TEMPLATE_KEYS:
			if payload and key in payload and payload[key] is not None:
				out[key] = payload[key]
		for key in ('worktree', 'auto_continue', 'auto_resume_goal', 'auto_resume_dead',
		            'supervisor_enabled', 'supervisor_dry_run', 'supervisor_proactive', 'plan_first',
		            'spec_first'):
			if key in out:
				out[key] = out[key] is True or str(out[key]).lower() in ('true', '1', 'yes')
		if 'supervisor_threshold' in out:
			try:
				out['supervisor_threshold'] = float(out['supervisor_threshold'])
			except (TypeError, ValueError):
				out.pop('supervisor_threshold', None)
		for key in ('plan_ready_threshold', 'spec_ready_threshold'):
			if key in out:
				try:
					out[key] = float(out[key])
				except (TypeError, ValueError):
					out.pop(key, None)
		for key in ('cols', 'rows', 'idle_seconds', 'stalled_seconds', 'max_auto_per_hour', 'plan_max_rounds', 'spec_max_rounds'):
			if key in out:
				try:
					out[key] = int(out[key])
				except (TypeError, ValueError):
					out.pop(key, None)
		return out

	def create_template(self, name: str, payload: dict, project_id: str = '', is_default: bool = False) -> dict:
		tid = f'tpl-{uuid.uuid4().hex[:10]}'
		now = time.time()
		clean = self.sanitize_template_payload(payload)
		if project_id and not clean.get('project_id'):
			clean['project_id'] = project_id
		if is_default:
			with _LOCK:
				self._modify(
					'UPDATE launch_templates SET is_default = 0 WHERE project_id = ?',
					'UPDATE launch_templates SET is_default = 0 WHERE project_id = %s', (project_id,))
		with _LOCK:
			self._modify(
				'INSERT INTO launch_templates(id, name, project_id, payload, is_default, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO launch_templates(id, name, project_id, payload, is_default, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s)',
				(tid, (name or 'Template').strip()[:120], project_id or '', json.dumps(clean, default=str),
				 1 if is_default else 0, now, now))
		return self.get_template(tid) or {}

	def get_template(self, template_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM launch_templates WHERE id = ?', 'SELECT * FROM launch_templates WHERE id = %s',
			(template_id,))
		if d is None:
			return None
		try:
			d['payload'] = json.loads(d.get('payload') or '{}')
		except Exception:
			d['payload'] = {}
		return d

	def list_templates(self, project_id: str | None = None) -> list[dict]:
		if project_id:
			rows = self._query(
				'SELECT * FROM launch_templates WHERE project_id = ? OR project_id = "" ORDER BY is_default DESC, updated_at DESC',
				"SELECT * FROM launch_templates WHERE project_id = %s OR project_id = '' ORDER BY is_default DESC, updated_at DESC",
				(project_id,))
		else:
			sql = 'SELECT * FROM launch_templates ORDER BY is_default DESC, updated_at DESC'
			rows = self._query(sql, sql)
		out = []
		for d in rows:
			try:
				d['payload'] = json.loads(d.get('payload') or '{}')
			except Exception:
				d['payload'] = {}
			out.append(d)
		return out

	def delete_template(self, template_id: str) -> bool:
		with _LOCK:
			return self._modify(
				'DELETE FROM launch_templates WHERE id = ?', 'DELETE FROM launch_templates WHERE id = %s',
				(template_id,)) > 0

	def set_default_template(self, template_id: str) -> dict | None:
		tpl = self.get_template(template_id)
		if tpl is None:
			return None
		with _LOCK:
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute('UPDATE launch_templates SET is_default = 0 WHERE project_id = %s',
					            (tpl.get('project_id') or '',))
					cur.execute('UPDATE launch_templates SET is_default = 1, updated_at = %s WHERE id = %s',
					            (time.time(), template_id))
					conn.commit()
			else:
				with self._connect() as conn:
					conn.execute('UPDATE launch_templates SET is_default = 0 WHERE project_id = ?', (tpl.get('project_id') or '',))
					conn.execute('UPDATE launch_templates SET is_default = 1, updated_at = ? WHERE id = ?',
					             (time.time(), template_id))
		return self.get_template(template_id)

	def create_from_template(self, template_id: str, overrides: dict | None = None) -> dict:
		tpl = self.get_template(template_id)
		if tpl is None:
			raise ValueError(f'unknown template {template_id!r}')
		payload = {**(tpl.get('payload') or {}), **self.sanitize_template_payload(overrides or {})}
		return self.create_session(**payload)

	# ── Watcher rules and follow-ups ────────────────────────────────────

	def create_rule(self, pattern: str, action: str = 'notify', action_text: str = '', name: str = '',
	                scope_session_id: str = '', enabled: bool = True, cooldown_seconds: int = 60) -> dict:
		if not str(pattern or '').strip():
			raise ValueError('pattern is required')
		re.compile(pattern)
		if action not in ('notify', 'mark_waiting', 'mark_done', 'send_text'):
			raise ValueError(f'unknown rule action {action!r}')
		rid = f'rule-{uuid.uuid4().hex[:10]}'
		now = time.time()
		with _LOCK:
			self._modify(
				'INSERT INTO watcher_rules(id, name, scope_session_id, pattern, action, action_text, enabled, cooldown_seconds, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO watcher_rules(id, name, scope_session_id, pattern, action, action_text, enabled, cooldown_seconds, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(rid, (name or pattern)[:120], scope_session_id or '', pattern[:500], action,
				 str(action_text or '')[:500], 1 if enabled else 0, max(0, int(cooldown_seconds or 60)), now))
		return self.get_rule(rid) or {}

	def get_rule(self, rule_id: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM watcher_rules WHERE id = ?', 'SELECT * FROM watcher_rules WHERE id = %s',
			(rule_id,))

	def list_rules(self, session_id: str | None = None) -> list[dict]:
		if session_id:
			return self._query(
				'SELECT * FROM watcher_rules WHERE scope_session_id = ? OR scope_session_id = "" ORDER BY created_at DESC',
				"SELECT * FROM watcher_rules WHERE scope_session_id = %s OR scope_session_id = '' ORDER BY created_at DESC",
				(session_id,))
		sql = 'SELECT * FROM watcher_rules ORDER BY created_at DESC'
		return self._query(sql, sql)

	def set_rule_enabled(self, rule_id: str, enabled: bool) -> bool:
		with _LOCK:
			return self._modify(
				'UPDATE watcher_rules SET enabled = ? WHERE id = ?',
				'UPDATE watcher_rules SET enabled = %s WHERE id = %s',
				(1 if enabled else 0, rule_id)) > 0

	def delete_rule(self, rule_id: str) -> bool:
		with _LOCK:
			return self._modify(
				'DELETE FROM watcher_rules WHERE id = ?', 'DELETE FROM watcher_rules WHERE id = %s',
				(rule_id,)) > 0

	def create_followup(self, session_id: str, trigger: str = 'after_seconds', text: str = '',
	                    pattern: str = '', delay_seconds: int = 2, action_kind: str = 'prompt',
	                    template_id: str = '') -> dict:
		self._require(session_id)
		if trigger not in ('after_seconds', 'when_idle', 'when_done', 'when_waiting', 'when_contains'):
			raise ValueError(f'unknown follow-up trigger {trigger!r}')
		if action_kind not in ('prompt', 'spawn'):
			raise ValueError(f'unknown follow-up action {action_kind!r}')
		if action_kind == 'spawn' and not template_id:
			raise ValueError('template_id is required for spawn follow-ups')
		fid = f'fu-{uuid.uuid4().hex[:10]}'
		now = time.time()
		run_at = now + max(0, int(delay_seconds or 0)) if trigger == 'after_seconds' else 0.0
		with _LOCK:
			self._modify(
				'INSERT INTO followups(id, session_id, trigger, pattern, delay_seconds, text, action_kind, template_id, enabled, done, run_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?)',
				'INSERT INTO followups(id, session_id, trigger, pattern, delay_seconds, text, action_kind, template_id, enabled, done, run_at, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1, 0, %s, %s)',
				(fid, session_id, trigger, str(pattern or '')[:500], max(0, int(delay_seconds or 0)),
				 str(text or '')[:4000], action_kind, template_id or '', run_at, now))
		return self.get_followup(fid) or {}

	def get_followup(self, followup_id: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM followups WHERE id = ?', 'SELECT * FROM followups WHERE id = %s',
			(followup_id,))

	def list_followups(self, session_id: str | None = None) -> list[dict]:
		if session_id:
			return self._query(
				'SELECT * FROM followups WHERE session_id = ? ORDER BY created_at DESC',
				'SELECT * FROM followups WHERE session_id = %s ORDER BY created_at DESC',
				(session_id,))
		sql = 'SELECT * FROM followups ORDER BY created_at DESC'
		return self._query(sql, sql)

	def delete_followup(self, followup_id: str) -> bool:
		with _LOCK:
			return self._modify(
				'DELETE FROM followups WHERE id = ?', 'DELETE FROM followups WHERE id = %s',
				(followup_id,)) > 0

	# ── Attachments, adoption, git, export, doctor ──────────────────────

	def save_attachment(self, session_id: str, filename: str, data: bytes) -> dict:
		self._require(session_id)
		safe = re.sub(r'[^A-Za-z0-9._-]+', '-', Path(filename or 'attachment').name)[:120] or 'attachment'
		dest_dir = self.logs_root / 'attachments' / session_id
		dest_dir.mkdir(parents=True, exist_ok=True)
		dest = dest_dir / safe
		dest.write_bytes(data or b'')
		return {'filename': safe, 'path': str(dest), 'size': len(data or b'')}

	def discover_tmux_sessions(self) -> list[dict]:
		rc, out, _err = self.runner.run(
			['tmux', 'list-sessions', '-F', '#{session_name}\t#{session_path}\t#{session_windows}'])
		if rc != 0:
			return []
		adopted_sql = "SELECT tmux_name FROM agent_sessions WHERE socket_name = ''"
		adopted = {r['tmux_name'] for r in self._query(adopted_sql, adopted_sql)}
		sessions = []
		for line in out.splitlines():
			parts = line.split('\t')
			if not parts or not parts[0].strip():
				continue
			name = parts[0].strip()
			sessions.append({'tmux_name': name, 'cwd': parts[1].strip() if len(parts) > 1 else '',
			                 'windows': parts[2].strip() if len(parts) > 2 else '', 'adopted': name in adopted})
		return sessions

	def adopt_tmux_session(self, tmux_name: str, label: str = '', project_id: str = '') -> dict:
		tmux_name = str(tmux_name or '').strip()
		if not tmux_name:
			raise ValueError('tmux_name is required')
		rc, out, _err = self.runner.run(
			['tmux', 'display-message', '-p', '-t', tmux_name, '#{pane_current_path}'])
		cwd = out.strip() if rc == 0 and out.strip() else str(Path.home())
		session_id = _new_id()
		now = time.time()
		self.logs_root.mkdir(parents=True, exist_ok=True)
		record = {
			'id': session_id, 'label': (label or tmux_name).strip()[:200], 'kind': 'adopted',
			'command': [], 'resume_command': [], 'cwd': cwd, 'worktree_path': '', 'branch': '',
			'tmux_name': tmux_name, 'cols': 120, 'rows': 36, 'project_id': project_id or '',
			'harness_session_id': '', 'state': 'running', 'scrollback': '',
			'events': [{'type': 'adopted', 'ts': now, 'tmux_name': tmux_name}],
			'auto_continue': 0, 'auto_continue_text': 'continue', 'auto_resume_goal': 0,
			'idle_seconds': 20, 'log_path': str(self.logs_root / f'{session_id}.log'),
			'auto_resume_dead': 0, 'stalled_seconds': 180, 'max_auto_per_hour': 20,
			'socket_name': '', 'last_output_at': now, 'created_at': now, 'updated_at': now,
		}
		self._insert_session(record)
		self._start_pipe(record)
		return self.get_session(session_id) or record

	def git_status(self, session_id: str) -> dict:
		rec = self._require(session_id)
		cwd = rec.get('cwd') or str(Path.home())
		_rc, branch, _e = self.runner.run(['git', '-C', cwd, 'rev-parse', '--abbrev-ref', 'HEAD'])
		_rc, status, _e = self.runner.run(['git', '-C', cwd, 'status', '--porcelain'])
		_rc, ahead_behind, _e = self.runner.run(
			['git', '-C', cwd, 'rev-list', '--left-right', '--count', '@{upstream}...HEAD'])
		_rc, diff_stat, _e = self.runner.run(['git', '-C', cwd, 'diff', '--stat'])
		files = [ln for ln in (status or '').splitlines() if ln.strip()]
		return {'branch': (branch or '').strip(), 'dirty': bool(files), 'changed_count': len(files),
		        'files': files[:100], 'ahead_behind': (ahead_behind or '').strip(),
		        'diff_stat': (diff_stat or '').strip()[:4000], 'cwd': cwd,
		        'worktree_path': rec.get('worktree_path') or ''}

	def cleanup_worktree(self, session_id: str, force: bool = False) -> dict:
		rec = self._require(session_id)
		wt = rec.get('worktree_path') or ''
		if not wt:
			raise ValueError('session has no worktree')
		status = self.git_status(session_id)
		if status.get('dirty') and not force:
			raise ValueError('worktree has uncommitted changes; pass force to remove anyway')
		args = ['git', '-C', rec['cwd'], 'worktree', 'remove']
		if force:
			args.append('--force')
		args.append(wt)
		rc, _o, err = self.runner.run(args)
		if rc != 0:
			raise RuntimeError(f'worktree remove failed: {err.strip()[:300]}')
		if rec.get('branch'):
			self.runner.run(['git', '-C', rec['cwd'], 'branch', '-D', rec['branch']])
		with _LOCK:
			self._modify(
				'UPDATE agent_sessions SET worktree_path = "", branch = "", updated_at = ? WHERE id = ?',
				"UPDATE agent_sessions SET worktree_path = '', branch = '', updated_at = %s WHERE id = %s",
				(time.time(), session_id))
		self._append_event(self.get_session(session_id) or rec, {'type': 'worktree_cleaned', 'ts': time.time()})
		return {'cleaned': wt, 'forced': bool(force)}

	def share_summary(self, session_id: str) -> str:
		rec = self.capture(session_id)
		status = {}
		try:
			status = self.git_status(session_id)
		except Exception:
			status = {}
		cls = rec.get('classification') or {}
		lines = [
			f"# Agent session: {rec.get('label') or session_id}", '',
			f"- ID: `{session_id}`", f"- Harness: {rec.get('kind')}", f"- State: {rec.get('state')}",
			f"- CWD: `{rec.get('cwd')}`", f"- Branch: {rec.get('branch') or '-'}",
			f"- Log: `{rec.get('log_path')}`", f"- Git dirty: {status.get('dirty')} ({status.get('changed_count', 0)} files)",
			f"- Classification: {json.dumps(cls, default=str)}",
			f"- Plan: {((self.get_plan(session_id) or {}).get('status') or 'none')} "
			f"path: `{((self.get_plan(session_id) or {}).get('plan_path') or '-')}`",
			f"- PRD: {((self.get_spec(session_id) or {}).get('status') or 'none')} "
			f"path: `{((self.get_spec(session_id) or {}).get('spec_path') or '-')}`", '',
			'## Recent output', '', '```', self._ANSI_RE.sub('', rec.get('scrollback') or '')[-12000:], '```', '',
			'## Events', '',
		]
		for ev in (rec.get('events') or [])[-50:]:
			lines.append(f"- `{ev.get('ts')}` **{ev.get('type')}** {ev.get('preview') or ev.get('label') or ''}")
		sup_log = self.list_supervisor_log(session_id, limit=100)
		if sup_log:
			lines += ['', '## Supervisor decision log', '']
			for row in sup_log:
				what = row.get('text') or row.get('key') or ''
				lines.append(
					f"- `{row.get('ts')}` **{row.get('outcome')}** {row.get('action')} "
					f"(conf {row.get('confidence')}, {row.get('model')}) sent={what!r} "
					f"options={row.get('option_indexes')} — {row.get('reason')}")
		return '\n'.join(lines)

	def export_bundle(self, session_id: str) -> bytes:
		rec = self.capture(session_id)
		meta = {k: v for k, v in rec.items() if k not in ('scrollback', 'events')}
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
			zf.writestr('summary.md', self.share_summary(session_id))
			zf.writestr('metadata.json', json.dumps(meta, indent=2, default=str))
			zf.writestr('events.json', json.dumps(rec.get('events') or [], indent=2, default=str))
			zf.writestr('supervisor-log.json', json.dumps(self.list_supervisor_log(session_id, limit=500), indent=2, default=str))
			sup_lines = ['# Supervisor decision log', '']
			for row in self.list_supervisor_log(session_id, limit=500):
				sup_lines.append(
					f"- {row['ts']} **{row['outcome']}** action={row['action']} "
					f"conf={row['confidence']} model={row['model']} text={row['text']!r} "
					f"key={row['key']!r} options={row['option_indexes']} — {row['reason']}")
			zf.writestr('supervisor-log.md', '\n'.join(sup_lines))
			_spec = self.get_spec(session_id)
			if _spec:
				zf.writestr('spec.json', json.dumps(_spec, indent=2, default=str))
				if _spec.get('current_spec'):
					zf.writestr('spec.md', _spec['current_spec'])
				_sp = Path(_spec.get('spec_path') or '')
				if _sp.exists() and _sp.name not in zf.namelist():
					zf.write(_sp, arcname=f"docs-specs/{_sp.name}")
			_plan = self.get_plan(session_id)
			if _plan:
				zf.writestr('plan.json', json.dumps(_plan, indent=2, default=str))
				if _plan.get('current_plan'):
					zf.writestr('plan.md', _plan['current_plan'])
				_pp = Path(_plan.get('plan_path') or '')
				if _pp.exists() and _pp.name not in zf.namelist():
					zf.write(_pp, arcname=f"docs-plans/{_pp.name}")
			zf.writestr('scrollback.txt', self._ANSI_RE.sub('', rec.get('scrollback') or ''))
			try:
				zf.writestr('git-status.json', json.dumps(self.git_status(session_id), indent=2, default=str))
			except Exception:
				zf.writestr('git-status.json', '{}')
			log_path = Path(rec.get('log_path') or '')
			if log_path.exists():
				zf.write(log_path, arcname=log_path.name)
		return buf.getvalue()

	def doctor(self) -> dict:
		import shutil
		rc, version, _err = self._tmux('-V')
		sessions = self.list_sessions(include_archived=True, include_deleted=True)
		checks = []
		counts: dict[str, int] = {}
		for rec in sessions:
			counts[rec.get('state') or 'unknown'] = counts.get(rec.get('state') or 'unknown', 0) + 1
			alive = False
			try:
				alive = self._session_alive(rec.get('tmux_name', ''), rec.get('socket_name', _SOCKET))
			except Exception:
				alive = False
			log_path = Path(rec.get('log_path') or '')
			checks.append({
				'id': rec['id'], 'label': rec.get('label'), 'state': rec.get('state'), 'alive': alive,
				'log_exists': log_path.exists(), 'deleted': bool(rec.get('deleted_at')),
				'mismatch': bool(alive and rec.get('state') in ('dead', 'killed') and not rec.get('deleted_at')),
				'missing_pane': bool(not alive and rec.get('state') == 'running' and not rec.get('deleted_at')),
				'last_output_at': rec.get('last_output_at') or 0,
			})
		return {
			'tmux_available': rc == 0, 'tmux_version': (version or '').strip(),
			'harnesses': self.available_harnesses(),
			'harness_paths': {h['kind']: shutil.which(h['command']) for h in self.available_harnesses()},
			'db_path': str(self.db_path), 'logs_root': str(self.logs_root),
			'autopilot_paused': self.get_autopilot_paused(), 'counts': counts, 'sessions': checks,
		}

	def reconcile(self) -> dict:
		actions: list[str] = []
		for rec in self.list_sessions(include_archived=True, include_deleted=True):
			try:
				self.capture(rec['id'])
			except Exception:
				continue
			log_path = Path(rec.get('log_path') or self.logs_root / f"{rec['id']}.log")
			if not log_path.exists():
				log_path.parent.mkdir(parents=True, exist_ok=True)
				log_path.touch(exist_ok=True)
				actions.append(f'created missing log for {rec["id"]}')
		return {'reconciled': len(actions), 'actions': actions, 'doctor': self.doctor()}

	# ── Watcher: classify output, alert on decisions, auto-continue ───────

	_WAITING_PATTERNS = [
		r'do you want to (proceed|allow|continue)',
		r'do you want\b.*\?',
		r'press enter to (continue|confirm)',
		r'press (enter|y) to confirm',
		r'\[y/n\]|\[y/n\]|\(y/n\)',
		r'permission.{0,24}(request|required|needed)',
		r'awaiting (your )?(input|approval|response|confirmation)',
		r'waiting for (your )?(input|approval|response|confirmation)',
		r'approve\?|allow\?',
	]
	_GOAL_PATTERNS = [r'/goal resume', r'goal (is )?paused', r'goal.{0,20}paused']
	_DONE_PATTERNS = [
		r'\b(task|work|implementation|refactor|fix) (is )?(complete|completed|done|finished)\b',
		r'\ball (tests|checks) pass(ed)?\b',
		r'\bdone[.!]\s*$',
		r'finished successfully',
	]
	_ERROR_PATTERNS = [
		r'traceback \(most recent call last\)',
		r'\bfatal error\b',
		r'command not found',
		r'\bbuild failed\b',
		r'\btests? failed\b',
		r'\bpermission denied\b',
	]
	_ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][0-9A-B]|\x1b.') 
	_TAIL_LINES = 25
	_AUTO_COOLDOWN = 20.0  # s between autopilot prompts to the same session

	def _notify(self, title: str, body: str, session_id: str) -> None:
		try:
			from core.notification_bus import get_notification_bus
			get_notification_bus().publish(
				event='terminal_waiting', title=title, body=body,
				url=f'/terminals?session={session_id}',
			)
		except Exception:
			pass

	def _plain_tail(self, text: str, n: int | None = None) -> list[str]:
		plain = self._ANSI_RE.sub('', text or '')
		lines = plain.splitlines()
		# capture-pane pads short output with trailing blank lines up to the
		# pane height; prompts must be found above that padding.
		while lines and not lines[-1].strip():
			lines.pop()
		return lines[-(n or self._TAIL_LINES):]

	@staticmethod
	def _matched_lines(lines: list[str], patterns: list[str]) -> list[str]:
		return [ln.strip() for ln in lines if any(re.search(p, ln, re.I) for p in patterns)]

	_NUM_OPT_RE = re.compile(r'^\s*([❯›▶»>]?)\s*(\d+)[.)]\s+(.+)$')
	_CHECK_OPT_RE = re.compile(r'^\s*([❯›▶»>]?)\s*([☐☑○●〇◉◯]|\[[ xX]\])\s+(.+)$')
	_BULLET_OPT_RE = re.compile(r'^\s*([❯›▶»>]?)\s*(?:[-•*])\s+(.+)$')
	_HIGHLIGHT_RE = re.compile(r'^\s*([❯›▶»])\s+(\S.*)$')

	def parse_options(self, lines: list[str]) -> dict:
		"""Parse a trailing list-choice block out of plain screen lines.

		Handles the three shapes coder TUIs use: numbered lists (send the
		number), cursor menus (highlighted line + ↓/↑ + Enter), and
		checkbox lists (☐/☑ + Space toggles). Only a contiguous block at
		the very end of the screen counts, so numbered prose elsewhere in
		the output is not mistaken for a choice.
		"""
		empty = {'options': [], 'kind': '', 'multiple': False}
		raw = [ln.rstrip() for ln in (lines or [])]
		while raw and not raw[-1].strip():
			raw.pop()
		if len(raw) < 2:
			return empty
		multi_hint = re.search(r'select (all|multiple|one or more)|comma-separated|you may choose', '\n'.join(raw), re.I)

		def _mk(kind, items):
			return {'options': items, 'kind': kind,
			        'multiple': kind == 'checkbox' or bool(multi_hint) and kind == 'numbered'}

		# Trailing contiguous block of numbered / checkbox / bullet lines.
		for kind, regex in (('checkbox', self._CHECK_OPT_RE), ('numbered', self._NUM_OPT_RE), ('bullet', self._BULLET_OPT_RE)):
			block: list[re.Match] = []
			for ln in reversed(raw):
				m = regex.match(ln)
				if not m:
					break
				block.append(m)
			block.reverse()
			if len(block) >= 2:
				items = []
				for pos, m in enumerate(block):
					label = m.group(3) if kind == 'checkbox' else (m.group(3) if kind == 'numbered' else m.group(2))
					checked = False
					if kind == 'checkbox':
						sym = m.group(2)
						checked = sym in ('☑', '●', '◉') or sym.lower() == '[x]'
					items.append({
						'index': pos, 'label': label.strip()[:200],
						'number': int(m.group(2)) if kind == 'numbered' else None,
						'checked': checked, 'highlighted': bool(m.group(1)),
					})
				if kind == 'checkbox':
					return _mk('checkbox', items)
				highlighted = any(i['highlighted'] for i in items)
				return _mk('cursor' if highlighted else ('numbered' if kind == 'numbered' else 'cursor'), items)

		# Highlighted plain menu: a ❯ line followed by plain option lines.
		for start in range(len(raw) - 1, -1, -1):
			m = self._HIGHLIGHT_RE.match(raw[start])
			if not m:
				continue
			items = [{'index': 0, 'label': m.group(2).strip()[:200], 'number': None,
			          'checked': False, 'highlighted': True}]
			for ln in raw[start + 1:]:
				text = ln.strip()
				if not text or re.fullmatch(r'[─—\-=_]{3,}', text):
					break
				if len(items) >= 8:
					break
				items.append({'index': len(items), 'label': text[:200], 'number': None,
				              'checked': False, 'highlighted': False})
			if len(items) >= 2:
				return _mk('cursor', items)
			return empty
		return empty

	def apply_selection(self, session_id: str, indexes: list, source: str = 'manual',
	                    options: list[dict] | None = None, kind: str = '') -> dict:
		"""Apply a list-choice selection to a session (number/cursor/checkbox)."""
		rec = self._require(session_id)
		if options is None:
			fresh = self.capture(session_id)
			info = self.parse_options(self._plain_tail(fresh.get('scrollback') or '', 40))
			options = info['options']
			kind = kind or info['kind']
			multiple = info['multiple']
		else:
			multiple = kind == 'checkbox' or len(indexes or []) > 1
		if not options:
			raise ValueError('no list choice detected on this screen')
		clean: list[int] = []
		for idx in indexes or []:
			try:
				pos = int(idx)
			except (TypeError, ValueError):
				continue
			if 0 <= pos < len(options) and pos not in clean:
				clean.append(pos)
		if not clean:
			raise ValueError('no valid option indexes given')
		if len(clean) > 1 and kind != 'checkbox' and not multiple:
			raise ValueError('this choice allows only one selection')
		current = next((o['index'] for o in options if o.get('highlighted')), 0)
		if kind == 'numbered':
			text = ', '.join(str(options[p].get('number') or p + 1) for p in clean)
			out = self.prompt(session_id, text, enter=True)
		elif kind == 'checkbox':
			desired = set(clean)
			pos_now = current
			for pos, opt in enumerate(options):
				if bool(opt.get('checked')) == (pos in desired):
					continue
				delta = pos - pos_now
				if delta > 0:
					self.send_keys(session_id, ['Down'] * delta)
				elif delta < 0:
					self.send_keys(session_id, ['Up'] * (-delta))
				self.send_keys(session_id, ['Space'])
				pos_now = pos
				out = self.capture(session_id)
			self.send_keys(session_id, ['Enter'])
			out = self.capture(session_id)
		else:  # cursor menu
			target = clean[0]
			delta = target - current
			if delta > 0:
				self.send_keys(session_id, ['Down'] * delta)
			elif delta < 0:
				self.send_keys(session_id, ['Up'] * (-delta))
			out = self.send_keys(session_id, ['Enter'])
		fresh = self.get_session(session_id) or rec
		self._append_event(fresh, {
			'type': 'selection_applied', 'ts': time.time(), 'source': source, 'kind': kind,
			'indexes': clean, 'labels': [options[p]['label'] for p in clean],
		})
		return out

	def classify(self, text: str, state: str = '') -> dict:
		lines = self._plain_tail(text)
		goal = self._matched_lines(lines, self._GOAL_PATTERNS)
		goal = [ln for ln in goal if ln.lstrip('❯>· ').strip().lower() != '/goal resume']
		done = self._matched_lines(lines, self._DONE_PATTERNS)
		error = self._matched_lines(lines, self._ERROR_PATTERNS)
		reason = ''
		if state == 'waiting' or self._matched_lines(lines, self._WAITING_PATTERNS):
			reason = 'waiting for a decision'
		elif goal:
			reason = 'goal paused'
		elif done:
			reason = 'completion signal in output'
		elif error:
			reason = 'error signal in output'
		elif state in ('done', 'error', 'stalled', 'looping'):
			reason = state
		opt_info = self.parse_options(lines)
		return {'waiting': self._matched_lines(lines, self._WAITING_PATTERNS), 'goal': goal,
		        'done': done, 'error': error, 'reason': reason, 'tail_lines': lines[-8:],
		        'options': opt_info['options'], 'choice_kind': opt_info['kind'],
		        'multiple': opt_info['multiple']}

	def _auto_actions_last_hour(self, rec: dict) -> int:
		cutoff = time.time() - 3600
		count = 0
		for ev in (rec.get('events') or []):
			if ev.get('type') in ('goal_resumed', 'auto_continue', 'auto_rule', 'followup_sent', 'watchdog_resumed'):
				try:
					if float(ev.get('ts') or 0) >= cutoff:
						count += 1
				except (TypeError, ValueError):
					continue
		return count

	def _under_auto_cap(self, rec: dict) -> bool:
		cap = rec.get('max_auto_per_hour')
		cap = 20 if cap is None else int(cap)
		return cap <= 0 or self._auto_actions_last_hour(rec) < cap

	def _apply_rules(self, full: dict, lines: list[str], now: float, actions: list[dict], paused: bool) -> bool:
		sid = full['id']
		tail_text = '\n'.join(lines)
		acted = False
		for rule in self.list_rules(sid):
			if not rule.get('enabled'):
				continue
			pattern = rule.get('pattern') or ''
			try:
				if not re.search(pattern, tail_text, re.I):
					continue
			except re.error:
				continue
			matched = [ln.strip() for ln in lines if re.search(pattern, ln, re.I)]
			key = str(hash((pattern, tuple(matched))))
			prev_key, prev_ts = self._rule_seen.get((rule['id'], sid), (None, 0.0))
			cooldown = max(0, int(rule.get('cooldown_seconds') or 60))
			if prev_key == key and now - prev_ts < cooldown:
				continue
			action = rule.get('action') or 'notify'
			if action == 'send_text' and paused:
				continue
			if action == 'send_text' and not self._under_auto_cap(full):
				continue
			self._rule_seen[(rule['id'], sid)] = (key, now)
			fresh = self.get_session(sid) or full
			if action == 'notify':
				self._notify('Terminal rule matched', f"{full.get('label') or sid}: {rule.get('name') or pattern}", sid)
				actions.append({'session_id': sid, 'action': 'rule_notify', 'rule_id': rule['id']})
			elif action == 'mark_waiting':
				self._append_event(fresh, {'type': 'waiting', 'ts': now, 'label': f"rule:{rule['id']}"})
				actions.append({'session_id': sid, 'action': 'rule_waiting', 'rule_id': rule['id']})
			elif action == 'mark_done':
				self._append_event(fresh, {'type': 'done', 'ts': now, 'label': f"rule:{rule['id']}"})
				actions.append({'session_id': sid, 'action': 'rule_done', 'rule_id': rule['id']})
			elif action == 'send_text' and rule.get('action_text'):
				self.prompt(sid, str(rule['action_text']), enter=True)
				self._append_event(self.get_session(sid) or fresh, {'type': 'auto_rule', 'ts': now, 'rule_id': rule['id']})
				actions.append({'session_id': sid, 'action': 'rule_send', 'rule_id': rule['id']})
			acted = True
		return acted

	def _run_followups(self, full: dict, state: str, lines: list[str], now: float,
	                   actions: list[dict], triggers: set[str], paused: bool, idle_for: float = 0.0) -> bool:
		sid = full['id']
		if paused:
			return False
		acted = False
		for fu in self.list_followups(sid):
			if fu.get('done') or not fu.get('enabled') or fu.get('trigger') not in triggers:
				continue
			trigger = fu.get('trigger')
			fire = False
			if trigger == 'after_seconds':
				fire = now >= float(fu.get('run_at') or 0)
			elif trigger == 'when_idle':
				fire = idle_for >= max(0, int(fu.get('delay_seconds') or 0))
			elif trigger == 'when_done':
				fire = state == 'done'
			elif trigger == 'when_waiting':
				fire = state == 'waiting'
			elif trigger == 'when_contains':
				try:
					fire = bool(fu.get('pattern')) and re.search(fu['pattern'], '\n'.join(lines), re.I) is not None
				except re.error:
					fire = False
			if not fire:
				continue
			with _LOCK:
				self._modify(
					'UPDATE followups SET done = 1 WHERE id = ?',
					'UPDATE followups SET done = 1 WHERE id = %s', (fu['id'],))
			if fu.get('action_kind') == 'spawn':
				self.create_from_template(fu.get('template_id') or '')
				self._append_event(self.get_session(sid) or full, {'type': 'followup_spawn', 'ts': now, 'followup_id': fu['id']})
				actions.append({'session_id': sid, 'action': 'followup_spawn', 'followup_id': fu['id']})
			elif fu.get('text'):
				self.prompt(sid, str(fu['text']), enter=True)
				self._append_event(self.get_session(sid) or full, {'type': 'followup_sent', 'ts': now, 'followup_id': fu['id']})
				actions.append({'session_id': sid, 'action': 'followup_sent', 'followup_id': fu['id']})
			acted = True
		return acted

	# ── AI supervisor: decide paused agents' next input ─────────────────

	_SUPERVISOR_KEYS = {'Enter', 'C-c', 'C-d', 'Tab', 'Escape', 'Up', 'Down', 'Left', 'Right', 'Space', 'BSpace'}
	_SUPERVISOR_BLOCK_RE = re.compile(
		r'rm\s+-[a-z]*r|mkfs\b|dd\s+if=|>\s*/dev/|git\s+push\b.*(--force|-f\b)|drop\s+(database|table)|'
		r'\bshutdown\b|\breboot\b|kill\s+-9|chmod\s+-R\s+777|:\s*>\s*/', re.I)

	def log_supervisor_decision(self, session_id: str, decision: dict, outcome: str) -> dict | None:
		"""Persist one supervisor decision + outcome (the supervisor audit log)."""
		try:
			log_id = f'sup-{uuid.uuid4().hex[:10]}'
			now = time.time()
			opts = decision.get('_options') or []
			indexes = decision.get('option_indexes') or []
			labels = [str(opts[p].get('label') or '') for p in indexes
			          if isinstance(p, int) and 0 <= p < len(opts)]
			text = str(decision.get('text') or '') or ', '.join(labels)
			with _LOCK:
				self._modify(
					'INSERT INTO supervisor_log(id, ts, session_id, model, action, outcome, text, key, option_indexes, choice_kind, confidence, reason, blocked) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
					'INSERT INTO supervisor_log(id, ts, session_id, model, action, outcome, text, key, option_indexes, choice_kind, confidence, reason, blocked) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
					(log_id, float(decision.get('ts') or now), session_id,
					 str(decision.get('model') or '')[:200], str(decision.get('action') or 'none')[:40],
					 outcome[:40], text[:500], str(decision.get('key') or '')[:40],
					 json.dumps(indexes), str(decision.get('choice_kind') or '')[:40],
					 float(decision.get('confidence') or 0), str(decision.get('reason') or '')[:500],
					 1 if decision.get('blocked') else 0))
			return {'id': log_id, 'ts': now, 'session_id': session_id, 'outcome': outcome, **decision}
		except Exception:
			return None

	def list_supervisor_log(self, session_id: str | None = None, limit: int = 100) -> list[dict]:
		limit = max(1, min(500, int(limit or 100)))
		if session_id:
			rows = self._query(
				'SELECT * FROM supervisor_log WHERE session_id = ? ORDER BY ts DESC LIMIT ?',
				'SELECT * FROM supervisor_log WHERE session_id = %s ORDER BY ts DESC LIMIT %s',
				(session_id, limit))
		else:
			rows = self._query(
				'SELECT * FROM supervisor_log ORDER BY ts DESC LIMIT ?',
				'SELECT * FROM supervisor_log ORDER BY ts DESC LIMIT %s', (limit,))
		out = []
		for d in rows:
			try:
				d['option_indexes'] = json.loads(d.get('option_indexes') or '[]')
			except Exception:
				d['option_indexes'] = []
			out.append(d)
		return out

	def _supervisor_model_for(self, rec: dict) -> str:
		if rec.get('supervisor_model'):
			return str(rec['supervisor_model'])
		try:
			from core.settings_manager import get_settings
			settings = get_settings()
			return str(settings.get_setting('ollama.chat_model')
			           or settings.get_setting('ollama.model', '') or '')
		except Exception:
			return ''

	@staticmethod
	def _parse_supervisor_json(raw) -> dict | None:
		if isinstance(raw, dict):
			return raw
		if not isinstance(raw, str):
			return None
		match = re.search(r'\{.*\}', raw, re.DOTALL)
		if not match:
			return None
		try:
			parsed = json.loads(match.group(0))
			return parsed if isinstance(parsed, dict) else None
		except Exception:
			return None

	def _validate_supervisor_decision(self, raw, rec: dict, options_info: dict | None = None) -> dict:
		threshold = rec.get('supervisor_threshold')
		threshold = 0.75 if threshold is None else min(1.0, max(0.0, float(threshold)))
		options = (options_info or {}).get('options') or []
		multiple = bool((options_info or {}).get('multiple'))
		decision = {'action': 'none', 'text': '', 'key': '', 'confidence': 0.0,
		            'reason': 'unparseable supervisor response', 'threshold': threshold,
		            'blocked': False, 'model': '', 'option_indexes': [],
		            'choice_kind': (options_info or {}).get('kind') or ''}
		if not isinstance(raw, dict):
			return decision
		action = str(raw.get('action') or 'none').strip().lower()
		if action not in ('send_text', 'send_key', 'select_options', 'none'):
			action = 'none'
		text = str(raw.get('text') or '')[:500]
		key = str(raw.get('key') or '')
		if action == 'send_key' and key not in self._SUPERVISOR_KEYS:
			key = 'Enter'
		try:
			conf = min(1.0, max(0.0, float(raw.get('confidence') or 0)))
		except (TypeError, ValueError):
			conf = 0.0
		indexes: list[int] = []
		blocked = bool(self._SUPERVISOR_BLOCK_RE.search(text))
		if action == 'select_options':
			raw_indexes = raw.get('option_indexes') or raw.get('indexes') or raw.get('options') or []
			if isinstance(raw_indexes, (int, str)):
				raw_indexes = [raw_indexes]
			for item in raw_indexes if isinstance(raw_indexes, list) else []:
				try:
					pos = int(item)
				except (TypeError, ValueError):
					continue
				if 0 <= pos < len(options) and pos not in indexes:
					indexes.append(pos)
			if not indexes or not options:
				action = 'none'
			elif len(indexes) > 1 and not multiple:
				action = 'none'
			elif any(self._SUPERVISOR_BLOCK_RE.search(options[p].get('label') or '') for p in indexes):
				action = 'none'
				blocked = True
			text = ', '.join(options[p].get('label') or '' for p in indexes)
		if blocked:
			action = 'none'
		if action == 'send_text' and not text.strip():
			action = 'none'
		decision.update({'action': action, 'text': text, 'key': key, 'confidence': conf,
		                 'reason': str(raw.get('reason') or '')[:300], 'blocked': blocked,
		                 'option_indexes': indexes})
		return decision

	def _decide_supervisor(self, rec: dict, tail_lines: list[str], mode: str = 'waiting') -> dict:
		options_info = self.parse_options(tail_lines)
		intent = self.get_intent(rec['id']) if rec.get('id') else None
		context = {
			'session': {k: rec.get(k) for k in ('id', 'label', 'kind', 'cwd', 'branch', 'state')},
			'classification': self.classify('\n'.join(tail_lines), rec.get('state') or ''),
			'tail_lines': tail_lines,
			'screen': '\n'.join(tail_lines),
			'events': (rec.get('events') or [])[-5:],
			'options': options_info['options'],
			'choice_kind': options_info['kind'],
			'multiple': options_info['multiple'],
			'mode': mode,
			'intent': ({k: intent.get(k) for k in self._INTENT_FIELDS} if intent else None),
		}
		model = self._supervisor_model_for(rec)
		if self.supervisor_fn is not None:
			raw = self.supervisor_fn(context)
			decision = self._validate_supervisor_decision(raw, rec, options_info)
			decision['model'] = model or 'injected-fn'
			decision['_options'] = options_info['options']
			return self._apply_critic(decision, context, llm=None)
		# Selection is racy across supervisor threads without a lock (two
		# threads with different models could swap each other's LLM).
		# Capture a local reference under the lock, then call it unlocked.
		with self._dispatch_lock:
			if self._supervisor_llm is None or self._supervisor_llm_model != model:
				from core.ai_engine import OllamaModel
				self._supervisor_llm = OllamaModel(model_name=model or None)
				self._supervisor_llm_model = model
			supervisor_llm = self._supervisor_llm
		options_section = ''
		if options_info['options']:
			lines_txt = []
			for o in options_info['options']:
				marks = []
				if o.get('highlighted'):
					marks.append('currently highlighted')
				if options_info['kind'] == 'checkbox':
					marks.append('checked' if o.get('checked') else 'unchecked')
				lines_txt.append(f"  {o['index']}: {o['label']}" + (f" ({', '.join(marks)})" if marks else ''))
			options_section = (
				f"\nList choice detected (kind={options_info['kind']}, multiple={options_info['multiple']}):\n"
				+ '\n'.join(lines_txt) + '\n'
				'For a list choice use action "select_options" with option_indexes chosen from the indexes above: '
				'exactly one index for a single choice, one or more only when multiple is true. '
				'Never invent an index that is not listed.\n'
			)
		intent_section = ''
		if context['intent']:
			it = context['intent']
			intent_section = (
				"\nUser intent (from the structured interview — this is what the agent is ultimately for; "
				'optimise for it above generic continuation):\n'
				f"Goal: {it.get('goal') or '-'}\nDeliverables: {it.get('deliverables') or '-'}\n"
				f"Constraints/non-goals: {it.get('constraints') or '-'}\nSuccess: {it.get('success_criteria') or '-'}\n"
				f"Context: {it.get('context') or '-'}\nAutonomy: {it.get('autonomy') or 'standard'}\n"
			)
		mode_section = ''
		if mode == 'blank':
			mode_section = (
				'\nThis is a BLANK/FRESH screen: nobody has given this agent a task yet. '
				'Compose the best FIRST instruction (send_text) that starts progress toward the intent goal: '
				'state the goal, the first concrete step, and the relevant constraints. '
				'If there is no usable intent, action "none".\n'
			)
		elif mode == 'idle_progress':
			mode_section = (
				'\nThe agent is IDLE after prior work. Propose the single next instruction (send_text) that best '
				'advances the intent goal/deliverables from what the screen shows is already done. '
				'If the intent\'s success criteria already look met, action "none" with reason "goal complete".\n'
			)
		prompt = (
			'You are the supervisory agent watching another coding agent\'s terminal in Thuon. '
			'The agent has paused and may be waiting for a decision.\n'
			f"Session: {context['session']}\n"
			f"Why Thuon flagged it: {context['classification'].get('reason') or 'waiting'}\n"
			+ intent_section +
			'Recent screen (plain text):\n---\n' + context['screen'][-4000:] + '\n---\n'
			+ options_section + mode_section +
			'Decide the SINGLE next input that safely continues the work.\n'
			'Rules:\n'
			'- Routine permissions (run tests, read files, edit files, proceed/continue prompts): approve '
			'with the shortest appropriate input (usually "y", "yes", "proceed", or Enter).\n'
			'- List choices ("select an option", numbered menus, arrow-key menus, checkbox lists): prefer '
			'action "select_options" with the option_indexes above over arrow keys.\n'
			'- If the agent asks a real question you cannot answer from this screen, use action "none" (escalate to the human).\n'
			'- NEVER approve destructive or irreversible actions: deleting files/data, force-push, publishing, '
			'sending messages or payments, rm -rf, dropping databases. For those, action "none".\n'
			'- If a goal shows paused, you may send "/goal resume" as text.\n'
			'- confidence is how sure you are this exact input is correct and safe; be honest.\n'
			'Reply with ONLY JSON: {"action":"send_text"|"send_key"|"select_options"|"none","text":"...","key":"Enter|C-c|Tab|Up|Down","option_indexes":[0],"confidence":0.0,"reason":"short"}'
		)
		raw_text = supervisor_llm.generate_text(prompt)
		decision = self._validate_supervisor_decision(self._parse_supervisor_json(raw_text), rec, options_info)
		decision['_options'] = options_info['options']
		decision['model'] = model or getattr(supervisor_llm, 'model_name', '')
		return self._apply_critic(decision, context, llm=supervisor_llm)

	def _apply_critic(self, decision: dict, context: dict, llm=None) -> dict:
		"""Adversarial second pass over a proposed supervisor action.

		The critic reviews the exact input the supervisor wants to send
		against the screen + intent; a 'reject' verdict downgrades the
		decision to action 'none' (escalate to human) with the critic's
		reason preserved. No-op when the action is already 'none' or no
		critic is available (injected fn or LLM)."""
		if not isinstance(decision, dict) or decision.get('action') in (None, 'none'):
			return decision
		import copy as _copy

		parsed = None
		critic_error = ''
		try:
			if self.critic_fn is not None:
				# Deep-copy the proposal: a critic must never be able to
				# mutate the decision it is reviewing (probed bypass).
				raw = self.critic_fn({**context, 'proposed': _copy.deepcopy(decision)})
				parsed = raw if isinstance(raw, dict) else self._parse_supervisor_json(raw)
			elif llm is not None:
				prompt = (
					'You are an adversarial critic reviewing a proposed input to another '
					"agent's terminal. Default to reject if anything about the action looks "
					'destructive, irreversible, out of scope for the intent, or not clearly '
					'safe from the screen. Routine test/read/edit approvals are fine.\n'
					f"Intent: {context.get('intent')}\n"
					f"Screen:\n---\n{str(context.get('screen') or '')[-3000:]}\n---\n"
					f"Proposed decision: {decision}\n"
					'Reply with ONLY JSON: {"verdict":"ok"|"reject","reason":"short"}')
				parsed = self._parse_supervisor_json(llm.generate_text(prompt))
			else:
				return decision  # no critic configured at all: supervisor stands
		except Exception as exc:
			critic_error = f'{type(exc).__name__}: {str(exc)[:160]}'
		# Fail closed: an unavailable or unparseable critic escalates to
		# the human instead of silently waving the action through.
		if critic_error or not isinstance(parsed, dict) \
				or str(parsed.get('verdict') or '').lower() not in ('ok', 'reject'):
			return {**decision, 'action': 'none', 'confidence': 0.0,
					'reason': f"critic unavailable ({critic_error or 'unparseable verdict'}) — escalating",
					'critic': {'verdict': 'reject', 'reason': 'critic unavailable'}}
		if str(parsed.get('verdict') or '').lower() == 'reject':
			reason = str(parsed.get('reason') or decision.get('reason') or '')
			return {**decision, 'action': 'none', 'confidence': 0.0,
					'reason': f'critic rejected: {reason}', 'critic': parsed,
					'critic_rejected': True}
		return decision

	def _supervise(self, full: dict, tail_lines: list[str], now: float,
	               actions: list[dict] | None, mode: str = 'waiting') -> str:
		"""Run one supervisor decision. Returns 'sent' or 'escalate'."""
		sid = full['id']
		fresh = self.get_session(sid) or full
		decision = self._decide_supervisor(fresh, tail_lines, mode=mode)
		decision['mode'] = mode
		decision['ts'] = now
		ev_base = {'ts': now, 'model': decision.get('model') or '', 'confidence': decision.get('confidence'),
		           'reason': decision.get('reason') or '', 'supervisor_action': decision.get('action'),
		           'mode': mode}
		self._append_event(fresh, {'type': 'supervisor_decision', **ev_base,
		                           'text_preview': (decision.get('text') or '')[:120]})
		threshold = float(decision.get('threshold') or 0.75)
		if (decision.get('blocked') or decision.get('action') == 'none'
				or float(decision.get('confidence') or 0) < threshold):
			self._append_event(self.get_session(sid) or fresh,
			                   {'type': 'supervisor_escalated', **ev_base,
			            'label': 'blocked destructive action' if decision.get('blocked') else 'low confidence / no action'})
			self.log_supervisor_decision(sid, decision, 'blocked' if decision.get('blocked') else 'escalated')
			return 'escalate'
		if fresh.get('supervisor_dry_run'):
			self._append_event(self.get_session(sid) or fresh,
			                   {'type': 'supervisor_suggestion', **ev_base,
			            'text_preview': (decision.get('text') or '')[:120]})
			self.log_supervisor_decision(sid, decision, 'dry_run')
			if actions is not None:
				actions.append({'session_id': sid, 'action': 'supervisor_dry_run'})
			return 'escalate'
		if not self._under_auto_cap(fresh):
			self._append_event(self.get_session(sid) or fresh,
			                   {'type': 'supervisor_escalated', **ev_base, 'label': 'hourly autopilot cap reached'})
			self.log_supervisor_decision(sid, decision, 'capped')
			return 'escalate'
		self._last_auto[sid] = now
		if decision['action'] == 'select_options':
			self.apply_selection(sid, decision.get('option_indexes') or [],
			                     source='supervisor', options=decision.get('_options'),
			                     kind=decision.get('choice_kind') or '')
		elif decision['action'] == 'send_text':
			self.prompt(sid, decision['text'], enter=True)
		else:
			self.send_keys(sid, [decision.get('key') or 'Enter'])
		self._append_event(self.get_session(sid) or fresh,
		                   {'type': 'supervisor_sent', **ev_base,
		            'text_preview': (decision.get('text') or decision.get('key') or '')[:120]})
		self.log_supervisor_decision(sid, decision, 'sent')
		if actions is not None:
			actions.append({'session_id': sid, 'action': 'supervisor_sent'})
		return 'sent'

	def _start_supervisor(self, full: dict, tail_lines: list[str], now: float,
	                      actions: list[dict] | None, mode: str = 'waiting') -> str:
		sid = full['id']
		with self._dispatch_lock:
			if sid in self._supervising:
				return 'started'
			self._supervising.add(sid)

		def _work() -> str:
			try:
				result = self._supervise(self.get_session(sid) or full, tail_lines, time.time(), actions, mode=mode)
			except Exception as exc:
				result = 'escalate'
				self.log_supervisor_decision(sid, {
					'action': 'none', 'confidence': 0, 'reason': f'supervisor error: {exc}'[:300],
					'model': self._supervisor_model_for(full), 'ts': time.time(),
				}, 'error')
			finally:
				with self._dispatch_lock:
					self._supervising.discard(sid)
			return result

		if self.supervisor_fn is not None:
			return _work()  # deterministic inline path (tests)
		try:
			threading.Thread(target=_work, daemon=True, name=f'thuon-supervisor-{sid}').start()
		except Exception:
			with self._dispatch_lock:
				self._supervising.discard(sid)
			raise
		return 'started'

	_PROMPT_EVENT_TYPES = frozenset({
		'prompt_sent', 'followup_sent', 'auto_continue', 'auto_rule', 'supervisor_sent',
		'selection_applied', 'typed', 'keys_sent', 'goal_resumed',
	})

	def _has_had_prompt(self, rec: dict) -> bool:
		return any((ev.get('type') or '') in self._PROMPT_EVENT_TYPES for ev in (rec.get('events') or []))

	def _proactive_trigger(self, full: dict, text: str, state: str, now: float,
	                       idle_for: float, actions: list[dict], paused: bool) -> bool:
		"""Blank-screen kickoff / idle next-step proposal via the supervisor.

		Fires when the supervisor is enabled, proactive mode is on, an
		intent exists, autonomy is not 'cautious', and the screen has been
		quiet long enough (2s for a fresh pane, else idle_seconds).
		Returns True when a supervisor run was started (caller skips the
		blunter auto-continue nudge for this pass).
		"""
		sid = full['id']
		if paused or not full.get('supervisor_enabled') or not full.get('supervisor_proactive'):
			return False
		if state in ('waiting', 'done', 'error', 'looping', 'dead', 'killed'):
			return False
		intent = self.get_intent(sid)
		if not intent or (intent.get('autonomy') or 'standard') == 'cautious':
			return False
		if sid in self._supervising or not self._under_auto_cap(full):
			return False
		if full.get('spec_first'):
			_spec = self.get_spec(sid)
			if not _spec or _spec.get('status') in ('none', 'abandoned'):
				try:
					self.request_spec(sid, source='supervisor_proactive')
					return True
				except Exception:
					return False
		if full.get('plan_first'):
			_plan = self.get_plan(sid)
			if not _plan or _plan.get('status') in ('none', 'abandoned'):
				try:
					self.request_plan(sid, source='supervisor_proactive')
					return True
				except Exception:
					return False
		blank = not self._has_had_prompt(full)
		idle_needed = 2 if blank else max(0, int(full.get('idle_seconds') if full.get('idle_seconds') is not None else 20))
		if idle_for < idle_needed:
			return False
		digest = str(hash(text))
		if self._proactive_seen.get(sid) == digest:
			return False
		self._proactive_seen[sid] = digest
		mode = 'blank' if blank else 'idle_progress'
		self._start_supervisor(full, self._plain_tail(text, 40), now, actions, mode=mode)
		return True

	def poll_once(self) -> list[dict]:
		"""One watcher pass over all live sessions. Returns action records.

		Classification reads only the last ~25 plain-text lines (prompts sit at
		the bottom of coder TUIs; history above them must not re-trigger).
		Each distinct prompt/goal text is acted on once; identical text is
		re-armed only after it leaves the tail.
		"""
		actions: list[dict] = []
		now = time.time()
		paused = self.get_autopilot_paused()
		for rec in self.list_sessions():
			try:
				sid = rec['id']
				try:
					full = self.capture(sid)
				except Exception:
					continue
				if not full.get('alive'):
					# Watchdog: optionally resurrect a pane that died unexpectedly.
					if (not paused and full.get('auto_resume_dead') and full.get('state') == 'dead'
							and (full.get('command') or full.get('resume_command'))
							and now - self._last_auto.get(sid, 0) >= 30 and self._under_auto_cap(full)):
						try:
							self._last_auto[sid] = now
							self.resume(sid)
							self._append_event(self.get_session(sid) or full, {'type': 'watchdog_resumed', 'ts': now})
							actions.append({'session_id': sid, 'action': 'watchdog_resume'})
						except Exception:
							pass
					continue
				text = full.get('scrollback') or ''
				digest = str(hash(text))
				prev_hash, _prev_ts = self._seen.get(sid, (None, now))
				first_seen = prev_hash is None
				changed = (not first_seen) and prev_hash != digest
				if first_seen or changed:
					self._seen[sid] = (digest, now)
				state = full.get('state') or 'running'
				cooldown_ok = now - self._last_auto.get(sid, 0) >= self._AUTO_COOLDOWN
				lines = self._plain_tail(text)
				goal_lines = self._matched_lines(lines, self._GOAL_PATTERNS)
				# Our own submitted "/goal resume" echo (standalone prompt line,
				# possibly with a ❯/> glyph) is not a fresh pause signal.
				goal_lines = [ln for ln in goal_lines
				              if ln.lstrip('❯>· ').strip().lower() != '/goal resume']
				wait_lines = self._matched_lines(lines, self._WAITING_PATTERNS)
				opt_info = self.parse_options(lines)
				opt_key = str(hash((opt_info['kind'], tuple(o['label'] for o in opt_info['options'])))) if opt_info['options'] else ''
				done_lines = self._matched_lines(lines, self._DONE_PATTERNS)
				error_lines = self._matched_lines(lines, self._ERROR_PATTERNS)
				nonempty_tail = [ln for ln in lines if ln.strip()]
				looping_now = changed and len(nonempty_tail) >= 8 and len(set(nonempty_tail[-10:])) <= 4
				goal_key = str(hash(tuple(goal_lines))) if goal_lines else None
				wait_key = str(hash(tuple(wait_lines))) if wait_lines else 'hook'
				idle_for_now = now - self._seen.get(sid, (digest, now))[1]

				# Goal paused + auto-resume on: send /goal resume once per distinct
				# paused text (the echo of our own prompt must not loop; cooldown
				# also bounds retries if the resume did not take).
				if goal_lines and full.get('auto_resume_goal'):
					if goal_key != self._goal_handled.get(sid) and cooldown_ok and not paused and self._under_auto_cap(full):
						self._goal_handled[sid] = goal_key or ''
						self._last_auto[sid] = now
						self.prompt(sid, '/goal resume', enter=True)
						self._append_event(self.get_session(sid) or full, {'type': 'goal_resumed', 'ts': now})
						self._seen[sid] = (digest, now)
						actions.append({'session_id': sid, 'action': 'goal_resume'})
						continue
					# Already resumed for this text: fall through to the red-border
					# branch below until the paused text leaves the tail.

				# User rules and early follow-ups can answer prompts before the
				# generic waiting branch raises the red border.
				if self._apply_rules(full, lines, now, actions, paused):
					continue
				effective_state = 'waiting' if (wait_lines or state == 'waiting') else state
				if self._run_followups(full, effective_state, lines, now, actions,
				                       {'after_seconds', 'when_contains', 'when_waiting'}, paused, idle_for_now):
					continue

				# Terminal states clear when fresh output arrives with no signal.
				if changed and state in ('done', 'error', 'stalled', 'looping') and not wait_lines and not goal_lines \
						and not (state == 'done' and done_lines) and not (state == 'error' and error_lines):
					self._append_event(full, {'type': 'output_resumed', 'ts': now})
					state = 'running'

				# Hook-set waiting clears when fresh output arrives with no prompt.
				if state == 'waiting' and not wait_lines and not goal_lines and changed:
					self._append_event(full, {'type': 'output_resumed', 'ts': now})
					state = 'running'
					self._wait_notified.pop(sid, None)
					self._goal_notified.pop(sid, None)
					self._supervisor_seen.pop(sid, None)

				# Critical decision pending (pattern, hook, or a trailing list
				# choice on a supervisor-enabled session) -> waiting/red border.
				if wait_lines or state == 'waiting' or (full.get('supervisor_enabled') and opt_info['options']):
					# AI supervisor: let the model read the pane and decide first.
					sup_key = wait_key if wait_lines else opt_key
					if (full.get('supervisor_enabled') and not paused and self._under_auto_cap(full)
							and sid not in self._supervising
							and self._supervisor_seen.get(sid) != sup_key):
						self._supervisor_seen[sid] = sup_key
						tail40 = self._plain_tail(text, 40)
						if self._start_supervisor(full, tail40, now, actions) == 'sent':
							continue
						# Asynchronous or escalated: fall through to the red border.
						full = self.get_session(sid) or full
						state = full.get('state') or state
					if state != 'waiting':
						self._append_event(full, {'type': 'waiting', 'ts': now})
					if self._wait_notified.get(sid) != wait_key:
						self._wait_notified[sid] = wait_key
						self._notify('Terminal needs a decision',
						             f"{full.get('label') or sid} is waiting for a decision.", sid)
						actions.append({'session_id': sid, 'action': 'waiting_detected'})
					continue

				# Goal paused but auto-resume off (or already tried): red border.
				if goal_lines:
					if state != 'waiting':
						self._append_event(full, {'type': 'waiting', 'ts': now, 'label': 'goal paused'})
					if self._goal_notified.get(sid) != goal_key:
						self._goal_notified[sid] = goal_key or ''
						hint = 'auto-resume already sent' if full.get('auto_resume_goal') else 'auto-resume is off'
						self._notify('Goal paused',
						             f"{full.get('label') or sid}: goal paused — {hint}.", sid)
						actions.append({'session_id': sid, 'action': 'goal_paused'})
					continue

				# Specification loop: a drafted PRD (marker or settled output)
				# gets one completeness review per distinct draft text. Runs
				# before planning — a complete PRD gates the plan.
				_spec = self.get_spec(sid)
				if _spec and _spec.get('status') in ('drafting', 'revising'):
					_stail120 = self._plain_tail(text, 120)
					_stail_text = '\n'.join(_stail120)
					_sdigest = str(hash(_stail_text))
					_ssettled = (not changed) or state in ('done', 'idle')
					# Marker once = our own request echo; twice = agent answered
					# (also covers agents fast enough to answer before the
					# request-time digest was taken).
					_marker_new = _stail_text.count(self._SPEC_MARKER) >= 2 \
						or (self._SPEC_MARKER in _stail_text and _sdigest != _spec.get('last_digest'))
					if (_marker_new or (_ssettled and _sdigest != _spec.get('last_digest'))) \
							and sid not in self._spec_reviewing:
						self._start_spec_review(full, _stail120, _sdigest)
						continue

				# Plan-first loop: a drafted plan (marker or settled output) gets
				# one supervisor review per distinct plan text.
				_plan = self.get_plan(sid)
				if _plan and _plan.get('status') in ('drafting', 'revising'):
					_tail120 = self._plain_tail(text, 120)
					_tail_text = '\n'.join(_tail120)
					_digest = str(hash(_tail_text))
					_settled = (not changed) or state in ('done', 'idle')
					_marker_new = _tail_text.count(self._PLAN_MARKER) >= 2 \
						or (self._PLAN_MARKER in _tail_text and _digest != _plan.get('last_digest'))
					if (_marker_new or (_settled and _digest != _plan.get('last_digest'))) \
							and sid not in self._plan_reviewing:
						self._start_plan_review(full, _tail120, _digest)
						continue

				# Settled completion/error signals (unchanged output) become states.
				if not changed and (done_lines or error_lines):
					category = 'done' if done_lines else 'error'
					etype = 'detected_done' if category == 'done' else 'detected_error'
					if state != category:
						self._append_event(full, {'type': etype, 'ts': now,
						                          'label': (done_lines or error_lines)[0][:200]})
						self._notify('Terminal ' + category,
						             f"{full.get('label') or sid}: {(done_lines or error_lines)[0][:160]}", sid)
						actions.append({'session_id': sid, 'action': f'{category}_detected'})
						state = category
					if category == 'done':
						self._run_followups(full, state, lines, now, actions, {'when_done'}, paused, idle_for_now)
					continue

				if looping_now:
					if state != 'looping':
						self._append_event(full, {'type': 'detected_looping', 'ts': now})
						self._notify('Terminal may be looping', f'{full.get("label") or sid} is repeating output.', sid)
						actions.append({'session_id': sid, 'action': 'looping_detected'})
					continue

				# Neither waiting nor goal-paused: re-arm one-shot trackers.
				self._wait_notified.pop(sid, None)
				self._goal_notified.pop(sid, None)
				self._goal_handled.pop(sid, None)
				self._supervisor_seen.pop(sid, None)

				if changed and state == 'idle':
					self._append_event(full, {'type': 'output_resumed', 'ts': now})
					state = 'running'

				if self._run_followups(full, state, lines, now, actions,
				                       {'when_done', 'when_idle'}, paused, idle_for_now):
					continue

				# Proactive supervisor: kick off a blank pane from the intent,
				# or propose the next step when idle. Supersedes auto-continue.
				if self._proactive_trigger(full, text, state, now, idle_for_now, actions, paused):
					continue

				# Idle pause in a coder harness: nudge with the configured text.
				idle_for = now - self._seen.get(sid, (digest, now))[1]
				_idle_raw = full.get('idle_seconds')
				idle_needed = max(0, 20 if _idle_raw is None else int(_idle_raw))
				auto_fired = False
				if (full.get('auto_continue') and cooldown_ok and not paused and self._under_auto_cap(full)
						and idle_for >= idle_needed
						and (full.get('kind') or 'shell') != 'shell'):
					self._last_auto[sid] = now
					self.prompt(sid, str(full.get('auto_continue_text') or 'continue'), enter=True)
					self._append_event(self.get_session(sid) or full, {'type': 'auto_continue', 'ts': now})
					self._seen[sid] = (digest, now)
					actions.append({'session_id': sid, 'action': 'auto_continue'})
					auto_fired = True

				# Long silence from a coder harness is a stall, not just idle.
				_stalled_raw = full.get('stalled_seconds')
				stalled_needed = max(10, 180 if _stalled_raw is None else int(_stalled_raw))
				if (not auto_fired and not first_seen and state == 'running'
						and (full.get('kind') or 'shell') not in ('shell',)
						and idle_for >= stalled_needed):
					self._append_event(full, {'type': 'detected_stalled', 'ts': now})
					self._notify('Terminal may be stalled',
					             f"{full.get('label') or sid} has produced no output for {int(idle_for)}s.", sid)
					actions.append({'session_id': sid, 'action': 'stalled_detected'})
			except Exception:
				continue
		return actions

	def start_watcher(self) -> None:
		with self._dispatch_lock:
			if self._watcher_started:
				return
			self._watcher_started = True

		def _loop():
			while True:
				try:
					self.poll_once()
				except Exception:
					pass
				time.sleep(2)

		threading.Thread(target=_loop, daemon=True, name='thuon-agent-watcher').start()


_manager: AgentTerminalManager | None = None


def get_agent_terminal_manager() -> AgentTerminalManager:
	global _manager
	expected = data_dir() / 'agent_terminals.db'
	if _manager is None or _manager.db_path != expected:
		_manager = AgentTerminalManager()
	try:
		_manager.start_watcher()
	except Exception:
		pass
	return _manager
