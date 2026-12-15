# capabilities/log_analyzer.py
"""
Tail and analyse logs from remote servers via SSH + LLM pattern detection.
"""

from __future__ import annotations

import logging
import shlex
from typing import Any

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, text_engine
from core.fleet_inventory import get_fleet_inventory
from core.ssh_executor import run_command

logger = logging.getLogger('thuon.log_analyzer')

_MAX_LINES = 200
_MAX_BYTES = 40960  # 40 KB

# Sources are interpolated into a shell command, so units and paths may only
# contain a conservative character set (this is the injection guard).
_UNIT_RE = __import__('re').compile(r'^[A-Za-z0-9_.@:-]{1,128}$')
_PATH_RE = __import__('re').compile(r'^/[A-Za-z0-9_./-]+$')
_PATTERN_MAX = 200


def _build_log_cmd(source: str, lines: int, pattern: str | None) -> str:
	"""Build a shell command to tail a log.

	source may be:
	  - 'journald:<unit>'    -> journalctl -u <unit>
	  - 'file:/var/log/...'  -> tail of that file
	  - bare service name    -> journalctl -u <name>

	Units and paths are validated to a conservative character set and the
	grep pattern is shell-quoted, because the result runs over SSH.
	"""
	lines = int(clamp(lines, 1, _MAX_LINES, default=100))
	if pattern:
		pattern = str(pattern)[:_PATTERN_MAX]
		grep_part = f' | grep -i {shlex.quote(pattern)}'
	else:
		grep_part = ''

	source = str(source or '').strip()
	if source.startswith('file:'):
		path = source[5:]
		if not _PATH_RE.match(path) or '..' in path.split('/'):
			raise ValueError(f'invalid log file path {path!r}')
		return f'tail -n {lines} {path} 2>/dev/null{grep_part} || echo "FILE_NOT_FOUND"'

	unit = source[9:] if source.startswith('journald:') else source
	if not _UNIT_RE.match(unit):
		raise ValueError(f'invalid journal unit {unit!r}')
	if source.startswith('journald:'):
		return (
			f'journalctl -u {unit} -n {lines} --no-pager 2>/dev/null{grep_part}'
			f' || journalctl -n {lines} --no-pager 2>/dev/null{grep_part}'
		)
	return f'journalctl -u {unit} -n {lines} --no-pager 2>/dev/null{grep_part}'


class LogAnalyzer:
	def __init__(self, ai_engine: AIModel) -> None:
		self.ai_engine = ai_engine

	def analyze(
		self,
		host: str,
		source: str = 'journald:caddy',
		lines: int = 100,
		pattern: str | None = None,
		question: str = 'Are there any errors or anomalies?',
	) -> dict[str, Any]:
		"""
		Tail a log from *host* and ask the LLM *question* about it.

		Args:
			host:    hostname, IP, or role: / tag: spec (picks first match)
			source:  'journald:<unit>', 'file:/path', or bare service name
			lines:   number of log lines to fetch (max 200)
			pattern: optional grep filter applied on the remote side
			question: what to ask the LLM about the log

		Returns:
			{host, source, raw_log, analysis, error_lines: [...]}
		"""
		inventory = get_fleet_inventory()
		require_text(host=host, source=source)
		servers = inventory.resolve(host)
		if not servers:
			return {'error': f'No server matched: {host!r}', 'status': 'error', 'warnings': []}

		srv = servers[0]
		lines = int(clamp(lines, 1, _MAX_LINES, default=100))
		try:
			cmd = _build_log_cmd(str(source), lines, pattern)
		except ValueError as exc:
			return {'error': str(exc), 'status': 'error', 'warnings': [], 'host': srv.hostname}
		res = run_command(srv, cmd, timeout=30, max_output_bytes=_MAX_BYTES)

		raw_log = res.stdout or res.stderr or ''
		warnings: list[str] = []
		if not res.success and not res.stdout:
			warnings.append(f'log fetch failed: {res.stderr or "ssh error"}')

		# Simple error-line extraction
		error_lines = [l for l in raw_log.splitlines()
					   if any(kw in l.lower() for kw in ('error', 'crit', 'fatal', 'panic',
														   'exception', 'traceback', 'fail'))]

		analysis = ''
		if raw_log and raw_log != 'FILE_NOT_FOUND':
			prompt = (
				f'You are a Linux sysadmin analysing logs from {srv.hostname} ({source}).\n\n'
				f'LOG (last {lines} lines):\n{raw_log[-8000:]}\n\n'
				f'Question: {question}\n'
				'Answer concisely, citing specific log lines where relevant.'
			)
			try:
				analysis = text_engine(self.ai_engine).generate_text(prompt)
			except Exception as exc:
				warnings.append(f'LLM analysis failed: {exc}')

		return {
			'host':        srv.hostname,
			'ip':          srv.ip,
			'source':      source,
			'raw_log':     raw_log,
			'error_lines': error_lines[:20],
			'error_line_count': len(error_lines),
			'analysis':    analysis,
			'reachable':   res.success or bool(res.stdout),
			'status':      'success' if res.success or raw_log else 'error',
			'warnings':    warnings,
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'log_analyzer': {'description': 'Tail and analyse logs from a remote server via SSH + LLM. Supports journald units '
	                'and log files.',
	 'method': 'analyze',
	 'params': [{'name': 'host', 'type': 'str', 'required': True, 'description': 'hostname or IP'},
	            {'name': 'source',
	             'type': 'str',
	             'required': False,
	             'default': 'journald:caddy',
	             'description': 'journald:<unit> or file:/path'},
	            {'name': 'lines', 'type': 'int', 'required': False, 'default': 100},
	            {'name': 'pattern', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'question',
	             'type': 'str',
	             'required': False,
	             'default': 'Are there any errors or anomalies?'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.log_analyzer',
	 'class': 'LogAnalyzer',
	 'category': 'sysadmin',
	 'builder': False,
	 'effects': 'write'},
}
