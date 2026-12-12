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

import json
import os
import re
import shlex
import sqlite3
import subprocess
import threading
import time
import uuid
from pathlib import Path

from core.chat_store import data_dir

_LOCK = threading.Lock()
_SOCKET = 'thoun-agents'
_MAX_LINES = 5000
_MAX_BYTES = 8 * 1024 * 1024
_SENSITIVE_RE = re.compile(r'(API[_-]?KEY|SECRET|TOKEN|PASSWORD|PASSWD)', re.I)
_PRESETS: dict[str, list[str]] = {
	'shell': [],  # resolved from $SHELL at spawn time
	'claude': ['claude'],
	'codex': ['codex'],
	'opencode': ['opencode'],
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
		proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
		return proc.returncode, proc.stdout or '', proc.stderr or ''


class AgentTerminalManager:
	def __init__(self, db_path: Path | None = None, runner=None, worktrees_root: Path | None = None):
		root = data_dir()
		self.db_path = Path(db_path) if db_path else root / 'agent_terminals.db'
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self.worktrees_root = Path(worktrees_root) if worktrees_root else root / 'agent_worktrees'
		self.runner = runner or _SubprocessRunner()
		self._init_schema()

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path))
		conn.row_factory = sqlite3.Row
		return conn

	def _init_schema(self) -> None:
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

	# ── tmux primitive ────────────────────────────────────────────────────

	def _tmux(self, *args: str) -> tuple[int, str, str]:
		return self.runner.run(['tmux', '-L', _SOCKET, *args])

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

	def _session_alive(self, tmux_name: str) -> bool:
		rc, out, _err = self._tmux('list-sessions', '-F', '#{session_name}')
		return rc == 0 and tmux_name in [ln.strip() for ln in out.splitlines()]

	# ── CRUD ──────────────────────────────────────────────────────────────

	def create_session(self, label: str = '', kind: str = 'shell', command: list[str] | str | None = None,
	                   cwd: str = '', worktree: bool = False, branch: str = '',
	                   cols: int = 80, rows: int = 24, env: dict | None = None,
	                   project_id: str = '', harness_session_id: str = '') -> dict:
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
		now = time.time()
		record = {
			'id': session_id, 'label': (label or kind).strip()[:200], 'kind': kind,
			'command': cmd, 'resume_command': resume_cmd, 'cwd': str(work_dir),
			'worktree_path': worktree_path, 'branch': branch_name, 'tmux_name': tmux_name,
			'cols': int(cols), 'rows': int(rows), 'project_id': project_id or '',
			'harness_session_id': harness_session_id or '', 'state': 'running',
			'scrollback': '', 'events': [{'type': 'spawned', 'ts': now, 'command': cmd}],
			'created_at': now, 'updated_at': now,
		}
		with _LOCK, self._connect() as conn:
			conn.execute(
				"""INSERT INTO agent_sessions (id, label, kind, command, resume_command, cwd, worktree_path,
				   branch, tmux_name, cols, rows, project_id, harness_session_id, state, scrollback, events, created_at, updated_at)
				   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
				(record['id'], record['label'], kind, json.dumps(cmd), json.dumps(resume_cmd),
				 record['cwd'], worktree_path, branch_name, tmux_name, record['cols'], record['rows'],
				 record['project_id'], record['harness_session_id'], 'running', '',
				 json.dumps(record['events']), now, now),
			)
		return self.get_session(session_id) or record

	def get_session(self, session_id: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM agent_sessions WHERE id = ?', (session_id,)).fetchone()
		if row is None:
			return None
		d = dict(row)
		for key in ('command', 'resume_command', 'events'):
			try:
				d[key] = json.loads(d.get(key) or '[]')
			except Exception:
				d[key] = []
		return d

	def list_sessions(self, project_id: str | None = None) -> list[dict]:
		with self._connect() as conn:
			if project_id:
				rows = conn.execute(
					'SELECT * FROM agent_sessions WHERE project_id = ? ORDER BY updated_at DESC', (project_id,)).fetchall()
			else:
				rows = conn.execute('SELECT * FROM agent_sessions ORDER BY updated_at DESC').fetchall()
		out = []
		for r in rows:
			d = dict(r)
			d.pop('scrollback', None)
			for key in ('command', 'resume_command', 'events'):
				try:
					d[key] = json.loads(d.get(key) or '[]')
				except Exception:
					d[key] = []
			out.append(d)
		return out

	def delete_session(self, session_id: str) -> bool:
		rec = self.get_session(session_id)
		if rec is None:
			return False
		self.kill_session(session_id)
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM agent_sessions WHERE id = ?', (session_id,))
		return cur.rowcount > 0

	# ── Interaction ───────────────────────────────────────────────────────

	def _require(self, session_id: str) -> dict:
		rec = self.get_session(session_id)
		if rec is None:
			raise ValueError(f'unknown agent session {session_id!r}')
		return rec

	def _append_event(self, rec: dict, event: dict) -> None:
		events = list(rec.get('events') or [])
		events.append(event)
		events = events[-200:]
		state = rec.get('state') or 'running'
		etype = str(event.get('type') or '')
		if etype == 'stop':
			state = 'idle'
		elif etype in ('permission_request', 'waiting'):
			state = 'waiting'
		elif etype in ('session_start', 'prompt_sent', 'resumed'):
			state = 'running'
		with _LOCK, self._connect() as conn:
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
		alive = self._session_alive(rec['tmux_name'])
		text = ''
		if alive:
			rc, out, _err = self._tmux('capture-pane', '-p', '-e', '-t', rec['tmux_name'], '-S', f'-{_MAX_LINES}')
			if rc == 0:
				text = out
		# Bound persisted scrollback: last N lines / bytes (T3 constants).
		lines = text.splitlines()
		if len(lines) > _MAX_LINES:
			lines = lines[-_MAX_LINES:]
		bounded = '\n'.join(lines)
		if len(bounded.encode('utf-8', errors='ignore')) > _MAX_BYTES:
			bounded = bounded[-_MAX_BYTES:]
		state = rec.get('state') or 'running'
		if not alive and state not in ('killed', 'dead'):
			state = 'dead'
		with _LOCK, self._connect() as conn:
			conn.execute(
				'UPDATE agent_sessions SET scrollback = ?, state = ?, updated_at = ? WHERE id = ?',
				(bounded, state, time.time(), rec['id']),
			)
		out_rec = self.get_session(session_id) or rec
		out_rec['scrollback'] = bounded
		out_rec['alive'] = alive
		return out_rec

	def prompt(self, session_id: str, text: str, enter: bool = True) -> dict:
		rec = self._require(session_id)
		if text:
			rc, _o, err = self._tmux('send-keys', '-t', rec['tmux_name'], '-l', '--', text)
			if rc != 0:
				raise RuntimeError(f'send-keys failed: {err.strip()[:300]}')
		if enter:
			self._tmux('send-keys', '-t', rec['tmux_name'], 'Enter')
		self._append_event(rec, {'type': 'prompt_sent', 'ts': time.time(), 'preview': (text or '')[:200]})
		return self.capture(session_id)

	def send_keys(self, session_id: str, keys: list[str]) -> dict:
		rec = self._require(session_id)
		clean = [str(k) for k in (keys or []) if str(k).strip()]
		if not clean:
			raise ValueError('keys must be a non-empty list')
		rc, _o, err = self._tmux('send-keys', '-t', rec['tmux_name'], '--', *clean)
		if rc != 0:
			raise RuntimeError(f'send-keys failed: {err.strip()[:300]}')
		self._append_event(rec, {'type': 'keys_sent', 'ts': time.time(), 'keys': clean})
		return self.capture(session_id)

	def interrupt(self, session_id: str) -> dict:
		rec = self._require(session_id)
		self._tmux('send-keys', '-t', rec['tmux_name'], 'C-c')
		self._append_event(rec, {'type': 'interrupt', 'ts': time.time()})
		return self.capture(session_id)

	def resize(self, session_id: str, cols: int, rows: int) -> dict:
		rec = self._require(session_id)
		cols, rows = int(cols), int(rows)
		self._tmux('set-option', '-t', rec['tmux_name'], 'window-size', 'manual')
		self._tmux('resize-window', '-t', rec['tmux_name'], '-x', str(cols), '-y', str(rows))
		with _LOCK, self._connect() as conn:
			conn.execute('UPDATE agent_sessions SET cols = ?, rows = ?, updated_at = ? WHERE id = ?',
			             (cols, rows, time.time(), rec['id']))
		return self.capture(session_id)

	def kill(self, session_id: str) -> dict:
		return self.kill_session(session_id)

	def kill_session(self, session_id: str) -> dict:
		rec = self._require(session_id)
		self._tmux('kill-session', '-t', rec['tmux_name'])
		self._append_event(rec, {'type': 'killed', 'ts': time.time()})
		with _LOCK, self._connect() as conn:
			conn.execute("UPDATE agent_sessions SET state = 'killed', updated_at = ? WHERE id = ?",
			             (time.time(), rec['id']))
		return self.get_session(session_id) or rec

	def resume(self, session_id: str) -> dict:
		rec = self._require(session_id)
		if self._session_alive(rec['tmux_name']):
			return self.capture(session_id)
		cmd = rec.get('resume_command') or rec.get('command') or []
		if not cmd:
			raise RuntimeError('no command recorded for resume')
		args = ['new-session', '-d', '-s', rec['tmux_name'], '-x', str(rec['cols']), '-y', str(rec['rows']),
		        '-c', rec['cwd'], shlex.join(cmd)]
		rc, _o, err = self._tmux(*args)
		if rc != 0:
			raise RuntimeError(f'resume failed: {err.strip()[:300]}')
		note = f"\n--- Thuon resumed session ({rec['kind']}) at {time.strftime('%H:%M:%S')} ---\n"
		scrollback = ((rec.get('scrollback') or '') + note)[-_MAX_BYTES:]
		with _LOCK, self._connect() as conn:
			conn.execute("UPDATE agent_sessions SET scrollback = ?, state = 'running', updated_at = ? WHERE id = ?",
			             (scrollback, time.time(), rec['id']))
		self._append_event(rec, {'type': 'resumed', 'ts': time.time(), 'command': cmd})
		return self.capture(session_id)


_manager: AgentTerminalManager | None = None


def get_agent_terminal_manager() -> AgentTerminalManager:
	global _manager
	expected = data_dir() / 'agent_terminals.db'
	if _manager is None or _manager.db_path != expected:
		_manager = AgentTerminalManager()
	return _manager
