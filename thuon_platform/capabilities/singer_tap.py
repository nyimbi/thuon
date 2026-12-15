# capabilities/singer_tap.py
"""Run Singer taps (Meltano SDK ecosystem) as a Thuon capability.

A tap is any executable speaking the Singer spec on stdout:
`--discover` emits a catalog; a sync run (`--config/--catalog/--state`)
emits SCHEMA/RECORD/STATE JSON lines. This capability runs the tap as a
subprocess (argv list, no shell), parses the message stream, persists
records to a JSONL artifact under writable_data_dir()/connector_syncs/,
and returns counts + the new state. Credentials are assembled by the
caller from the environment (config file path is passed in, contents are
never logged or echoed).
"""

from __future__ import annotations

import json
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

from core.capability_support import clamp, require_text


def _syncs_dir() -> Path:
	from core.bundle import writable_data_dir

	out = writable_data_dir() / 'connector_syncs'
	out.mkdir(parents=True, exist_ok=True)
	return out


def _parse_tap_command(command: str) -> list[str]:
	parts = shlex.split(str(command or ''))
	if not parts:
		raise ValueError('tap command is required (e.g. tap-gmail or /path/to/venv/bin/tap-ms-graph)')
	return parts


def _run_tap(argv: list[str], timeout_s: float) -> dict:
	try:
		proc = subprocess.run(argv, capture_output=True, timeout=max(5, min(float(timeout_s), 3600)))
	except (OSError, subprocess.TimeoutExpired) as exc:
		return {'status': 'error', 'error': f'tap failed to run: {exc}', 'returncode': None}
	stderr = proc.stderr.decode(errors='replace')
	if proc.returncode != 0:
		return {'status': 'error', 'returncode': proc.returncode,
		        'error': f'tap exited {proc.returncode}: {stderr.strip()[:500]}'}
	return {'status': 'ok', 'returncode': 0, 'stdout': proc.stdout.decode(errors='replace'), 'stderr_tail': stderr[-500:]}


def _parse_messages(stdout: str) -> dict:
	schemas: dict[str, int] = {}
	records_by_stream: dict[str, list[Any]] = {}
	state: Any = None
	bad_lines = 0
	for line in stdout.splitlines():
		line = line.strip()
		if not line:
			continue
		try:
			msg = json.loads(line)
		except Exception:
			bad_lines += 1
			continue
		if not isinstance(msg, dict):
			bad_lines += 1
			continue
		mtype = msg.get('type')
		if mtype == 'SCHEMA':
			schemas[str(msg.get('stream') or '')] = 1
		elif mtype == 'RECORD':
			records_by_stream.setdefault(str(msg.get('stream') or ''), []).append(msg.get('record'))
		elif mtype == 'STATE':
			state = msg.get('value')
	return {'schemas': schemas, 'records_by_stream': records_by_stream,
	        'state': state, 'bad_lines': bad_lines}


class SingerTap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def discover(self, tap_command: str, timeout_s: float = 120) -> dict:
		require_text(tap_command=tap_command)
		argv = _parse_tap_command(tap_command) + ['--discover']
		result = _run_tap(argv, clamp(timeout_s, 5, 600, default=120))
		if result['status'] != 'ok':
			return result
		parsed = _parse_messages(result['stdout'])
		catalog = None
		for line in result['stdout'].splitlines():
			line = line.strip()
			if not line:
				continue
			try:
				obj = json.loads(line)
			except Exception:
				continue
			if isinstance(obj, dict) and 'streams' in obj:
				catalog = obj
				break
		if catalog is None:
			return {'status': 'error',
			        'error': 'tap discovery produced no catalog JSON (expected a {"streams": [...]} document)'}
		return {'status': 'success', 'tap': tap_command, 'streams': [
			{'tap_stream_id': s.get('tap_stream_id'), 'schema': (s.get('schema') or {}).get('properties') and list((s.get('schema') or {}).get('properties', {}).keys())}
			for s in (catalog.get('streams') or [])
		], 'stream_count': len(catalog.get('streams') or [])}

	def sync(self, tap_command: str, config_path: str = '', catalog_path: str = '',
	         state_path: str = '', project_id: str = '', timeout_s: float = 600) -> dict:
		require_text(tap_command=tap_command)
		argv = _parse_tap_command(tap_command)
		if config_path:
			argv += ['--config', str(Path(config_path).expanduser())]
		if catalog_path:
			argv += ['--catalog', str(Path(catalog_path).expanduser())]
		if state_path:
			argv += ['--state', str(Path(state_path).expanduser())]
		started = time.time()
		result = _run_tap(argv, clamp(timeout_s, 5, 3600, default=600))
		if result['status'] != 'ok':
			return result
		parsed = _parse_messages(result['stdout'])
		stamp = time.strftime('%Y%m%d-%H%M%S')
		run_dir = _syncs_dir() / stamp
		run_dir.mkdir(parents=True, exist_ok=True)
		total = 0
		for stream, records in parsed['records_by_stream'].items():
			safe = ''.join(c if c.isalnum() or c in '_-' else '_' for c in stream) or 'records'
			with (run_dir / f'{safe}.jsonl').open('w', encoding='utf-8') as fh:
				for rec in records:
					fh.write(json.dumps(rec, default=str) + '\n')
			total += len(records)
		state_out = run_dir / 'state.json'
		state_out.write_text(json.dumps(parsed['state'], indent=2, default=str), encoding='utf-8')
		artifact_id = ''
		if project_id:
			try:
				from core.chat_store import get_chat_store

				art = get_chat_store().add_artifact(
					project_id, 'connector_sync', f'Singer sync {stamp}',
					json.dumps({'tap': tap_command, 'records': total,
					            'streams': {k: len(v) for k, v in parsed['records_by_stream'].items()},
					            'dir': str(run_dir)}, default=str),
					metadata={'tap': tap_command, 'dir': str(run_dir)})
				artifact_id = art['id'] if art else ''
			except Exception:
				artifact_id = ''
		return {'status': 'success', 'tap': tap_command, 'dir': str(run_dir),
		        'records': total,
		        'by_stream': {k: len(v) for k, v in parsed['records_by_stream'].items()},
		        'schemas': sorted(parsed['schemas'].keys()),
		        'bad_lines': parsed['bad_lines'], 'state_path': str(state_out),
		        'artifact_id': artifact_id, 'elapsed_s': round(time.time() - started, 1)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'singer_tap': {'description': 'Run a Singer tap (Meltano SDK ecosystem) as a subprocess: --discover emits the '
	                'stream catalog; a sync run parses SCHEMA/RECORD/STATE messages, persists records '
	                'as JSONL + new state under connector_syncs/, and optionally saves an artifact. '
	                'Credentials come from env-assembled config files; never logged.',
	 'method': 'sync',
	 'params': [{'name': 'tap_command',
	             'type': 'str',
	             'required': True,
	             'description': 'Tap executable + args, e.g. tap-ms-graph or '
	                            '/path/to/venv/bin/tap-gmail'},
	            {'name': 'config_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Tap config JSON path (credentials assembled from env by the caller)'},
	            {'name': 'catalog_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Catalog JSON path (from discover)'},
	            {'name': 'state_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Previous state JSON path for incremental resume'},
	            {'name': 'project_id', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'timeout_s', 'type': 'int', 'required': False, 'default': 600}],
	 'deps': [],
	 'module': 'capabilities.singer_tap',
	 'class': 'SingerTap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'write'},
}
