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
		proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
		return proc.returncode, proc.stdout or '', proc.stderr or ''


class AgentTerminalManager:
	def __init__(self, db_path: Path | None = None, runner=None, worktrees_root: Path | None = None):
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
		self._watcher_started = False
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
			existing = {r[1] for r in conn.execute("PRAGMA table_info(agent_sessions)").fetchall()}
			for col, ddl in (
				('auto_continue', 'INTEGER NOT NULL DEFAULT 0'),
				('auto_continue_text', "TEXT NOT NULL DEFAULT 'continue'"),
				('auto_resume_goal', 'INTEGER NOT NULL DEFAULT 1'),
				('idle_seconds', 'INTEGER NOT NULL DEFAULT 20'),
				('log_path', "TEXT NOT NULL DEFAULT ''"),
			):
				if col not in existing:
					conn.execute(f'ALTER TABLE agent_sessions ADD COLUMN {col} {ddl}')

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
	                   project_id: str = '', harness_session_id: str = '',
	                   auto_continue: bool = False, auto_continue_text: str = 'continue',
	                   auto_resume_goal: bool = True, idle_seconds: int = 20) -> dict:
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
			'created_at': now, 'updated_at': now,
		}
		with _LOCK, self._connect() as conn:
			conn.execute(
				"""INSERT INTO agent_sessions (id, label, kind, command, resume_command, cwd, worktree_path,
				   branch, tmux_name, cols, rows, project_id, harness_session_id, state, scrollback, events,
				   auto_continue, auto_continue_text, auto_resume_goal, idle_seconds, log_path, created_at, updated_at)
				   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
				(record['id'], record['label'], kind, json.dumps(cmd), json.dumps(resume_cmd),
				 record['cwd'], worktree_path, branch_name, tmux_name, record['cols'], record['rows'],
				 record['project_id'], record['harness_session_id'], 'running', '',
				 json.dumps(record['events']), record['auto_continue'], record['auto_continue_text'],
				 record['auto_resume_goal'], record['idle_seconds'], log_path, now, now),
			)
		self._start_pipe(record)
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
		elif etype in ('session_start', 'prompt_sent', 'resumed', 'output_resumed', 'goal_resumed', 'auto_continue'):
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
		out_rec['needs_attention'] = state == 'waiting'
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
		self._stop_pipe(rec)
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
		self._start_pipe(self.get_session(session_id) or rec)
		return self.capture(session_id)


	# ── Output logging (tmux pipe-pane → per-session log file) ─────────────

	def _start_pipe(self, rec: dict) -> None:
		log_path = rec.get('log_path') or str(self.logs_root / f"{rec['id']}.log")
		try:
			Path(log_path).parent.mkdir(parents=True, exist_ok=True)
			Path(log_path).touch(exist_ok=True)
			self._tmux('pipe-pane', '-o', '-t', rec['tmux_name'], f'cat >> {shlex.quote(log_path)}')
		except Exception:
			pass

	def _stop_pipe(self, rec: dict) -> None:
		try:
			self._tmux('pipe-pane', '-t', rec['tmux_name'])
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
	                    idle_seconds: int | None = None) -> dict:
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
		if updates:
			assignments = ', '.join(f'{k} = ?' for k in updates)
			with _LOCK, self._connect() as conn:
				conn.execute(f'UPDATE agent_sessions SET {assignments}, updated_at = ? WHERE id = ?',
				             (*updates.values(), time.time(), session_id))
		return self.get_session(session_id) or rec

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

	def _plain_tail(self, text: str) -> list[str]:
		plain = self._ANSI_RE.sub('', text or '')
		lines = plain.splitlines()
		# capture-pane pads short output with trailing blank lines up to the
		# pane height; prompts must be found above that padding.
		while lines and not lines[-1].strip():
			lines.pop()
		return lines[-self._TAIL_LINES:]

	@staticmethod
	def _matched_lines(lines: list[str], patterns: list[str]) -> list[str]:
		return [ln.strip() for ln in lines if any(re.search(p, ln, re.I) for p in patterns)]

	def poll_once(self) -> list[dict]:
		"""One watcher pass over all live sessions. Returns action records.

		Classification reads only the last ~25 plain-text lines (prompts sit at
		the bottom of coder TUIs; history above them must not re-trigger).
		Each distinct prompt/goal text is acted on once; identical text is
		re-armed only after it leaves the tail.
		"""
		actions: list[dict] = []
		now = time.time()
		for rec in self.list_sessions():
			sid = rec['id']
			try:
				full = self.capture(sid)
			except Exception:
				continue
			if not full.get('alive'):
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
			goal_key = str(hash(tuple(goal_lines))) if goal_lines else None
			wait_key = str(hash(tuple(wait_lines))) if wait_lines else 'hook'

			# Goal paused + auto-resume on: send /goal resume once per distinct
			# paused text (the echo of our own prompt must not loop; cooldown
			# also bounds retries if the resume did not take).
			if goal_lines and full.get('auto_resume_goal'):
				if goal_key != self._goal_handled.get(sid) and cooldown_ok:
					self._goal_handled[sid] = goal_key or ''
					self._last_auto[sid] = now
					self.prompt(sid, '/goal resume', enter=True)
					self._append_event(self.get_session(sid) or full, {'type': 'goal_resumed', 'ts': now})
					self._seen[sid] = (digest, now)
					actions.append({'session_id': sid, 'action': 'goal_resume'})
					continue
				# Already resumed for this text: fall through to the red-border
				# branch below until the paused text leaves the tail.

			# Hook-set waiting clears when fresh output arrives with no prompt.
			if state == 'waiting' and not wait_lines and not goal_lines and changed:
				self._append_event(full, {'type': 'output_resumed', 'ts': now})
				state = 'running'
				self._wait_notified.pop(sid, None)
				self._goal_notified.pop(sid, None)

			# Critical decision pending (pattern or hook) -> waiting/red border.
			if wait_lines or state == 'waiting':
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

			# Neither waiting nor goal-paused: re-arm one-shot trackers.
			self._wait_notified.pop(sid, None)
			self._goal_notified.pop(sid, None)
			self._goal_handled.pop(sid, None)

			if changed and state == 'idle':
				self._append_event(full, {'type': 'output_resumed', 'ts': now})
				state = 'running'

			# Idle pause in a coder harness: nudge with the configured text.
			idle_for = now - self._seen.get(sid, (digest, now))[1]
			_idle_raw = full.get('idle_seconds')
			idle_needed = max(0, 20 if _idle_raw is None else int(_idle_raw))
			if (full.get('auto_continue') and cooldown_ok
					and idle_for >= idle_needed
					and (full.get('kind') or 'shell') != 'shell'):
				self._last_auto[sid] = now
				self.prompt(sid, str(full.get('auto_continue_text') or 'continue'), enter=True)
				self._append_event(self.get_session(sid) or full, {'type': 'auto_continue', 'ts': now})
				self._seen[sid] = (digest, now)
				actions.append({'session_id': sid, 'action': 'auto_continue'})
		return actions

	def start_watcher(self) -> None:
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
