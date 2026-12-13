# capabilities/core_nodes.py
"""Generic core nodes for the Workflow Builder (n8n-style plumbing):
HTTP request, sandboxed Python code, item batching (loop split),
merge, and timed wait. Trusted-operator local tooling; the code node
runs in a subprocess with restricted builtins and a timeout.
"""

import ast
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

from core.capability_support import clamp, require_text


def _parse_items(value) -> list:
	if value is None:
		return []
	if isinstance(value, (list, tuple)):
		return list(value)
	if isinstance(value, dict):
		return [value]
	text = str(value).strip()
	if not text:
		return []
	try:
		parsed = json.loads(text)
	except Exception:
		try:
			parsed = ast.literal_eval(text)
		except Exception:
			return [text]
	if isinstance(parsed, list):
		return parsed
	if isinstance(parsed, dict):
		return [parsed]
	return [parsed]


def _parse_json_obj(value, default=None):
	if isinstance(value, dict):
		return value
	if isinstance(value, str) and value.strip():
		try:
			parsed = json.loads(value)
			return parsed if isinstance(parsed, dict) else default
		except Exception:
			return default
	return default


class HttpRequestCap:
	"""Generic HTTP node: any method against any URL, structured result."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def request(self, method: str = 'GET', url: str = '', headers: str = '{}',
				body: str = '', timeout_s: int = 30) -> dict:
		require_text(url=url)
		verb = str(method or 'GET').upper()
		if verb not in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD'):
			return {'status': 'error', 'error': f'unsupported HTTP method {verb!r}'}
		hdrs = _parse_json_obj(headers, {}) or {}
		try:
			resp = requests.request(
				verb, str(url), headers=hdrs,
				data=(str(body) if body not in (None, '') else None),
				timeout=float(clamp(timeout_s, 1, 300, default=30)),
			)
		except Exception as exc:
			return {'status': 'error', 'error': f'request failed: {exc}'}
		text = resp.text or ''
		parsed = None
		if text:
			try:
				parsed = json.loads(text)
			except Exception:
				parsed = None
		return {
			'status': 'success', 'method': verb, 'url': str(url),
			'status_code': resp.status_code, 'ok': 200 <= resp.status_code < 300,
			'headers': dict(resp.headers),
			'body': text[:65536], 'body_truncated': len(text) > 65536,
			'json': parsed,
		}


class CodeNodeCap:
	"""Run trusted Python in a subprocess; code reads `input`, sets `output`."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def run(self, code: str = '', input: str = '', timeout_s: int = 30,
			language: str = 'python') -> dict:
		require_text(code=code)
		if str(language or 'python').lower() != 'python':
			return {'status': 'error', 'error': f'unsupported code language {language!r} (python only)'}
		data = _parse_json_obj(input, None)
		if data is None:
			data = {'value': input} if input not in (None, '') else {}
		header = (
			'import sys, json, io, contextlib\n'
			'_data = json.loads(sys.stdin.read() or "{}")\n'
			'input = _data.get("input")\n'
			'output = None\n'
			'_buf = io.StringIO()\n'
			'_allowed = {"len": len, "range": range, "str": str, "int": int, "float": float,\n'
			'            "bool": bool, "list": list, "dict": dict, "set": set, "tuple": tuple,\n'
			'            "min": min, "max": max, "sum": sum, "abs": abs, "round": round,\n'
			'            "enumerate": enumerate, "zip": zip, "sorted": sorted, "print": print}\n'
			'_g = {"__builtins__": _allowed, "input": input, "output": None}\n'
			'with contextlib.redirect_stdout(_buf):\n'
			'    exec(compile(_CODE, "<code-node>", "exec"), _g)\n'
			'print(json.dumps({"output": _g.get("output"), "stdout": _buf.getvalue()[:8192]}))\n'
		)
		script = '_CODE = ' + repr(str(code)) + '\n' + header
		timeout = float(clamp(timeout_s, 1, 300, default=30))
		with tempfile.TemporaryDirectory(prefix='thuon-code-node-') as td:
			path = Path(td) / 'node.py'
			path.write_text(script, encoding='utf-8')
			try:
				proc = subprocess.run(
					[sys.executable, str(path)],
					input=json.dumps({'input': data}),
					capture_output=True, text=True, timeout=timeout,
				)
			except subprocess.TimeoutExpired:
				return {'status': 'error', 'error': f'code node timed out after {timeout}s'}
		if proc.returncode != 0:
			return {'status': 'error', 'error': f'code node failed: {(proc.stderr or proc.stdout)[:4096]}'}
		try:
			out = json.loads((proc.stdout or '{}').strip().splitlines()[-1])
		except Exception:
			return {'status': 'error', 'error': f'code node produced no JSON output: {(proc.stdout or "")[:500]}'}
		return {'status': 'success', 'output': out.get('output'), 'stdout': out.get('stdout', '')}


class LoopItemsCap:
	"""Split a list into batches (Loop Over Items-style first chunk).

	For true per-item repetition use the step's `for_each` in YAML or
	the builder's Repeat field; this node shapes batchable data.
	"""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def batch(self, items='', batch_size: int = 1, from_index: int = 0) -> dict:
		values = _parse_items(items)
		size = int(clamp(batch_size, 1, 1000, default=1))
		start = max(0, int(clamp(from_index, 0, 10 ** 9, default=0)))
		chunk = values[start:start + size]
		return {
			'status': 'success', 'items': chunk, 'batch': chunk,
			'batch_index': start // size if size else 0,
			'batch_count': (len(values) + size - 1) // size if values else 0,
			'done': start + size >= len(values), 'total': len(values),
			'next_index': start + size,
		}


class MergeItemsCap:
	"""Combine two item lists: append, combine-by-position, or dedupe."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def combine(self, a='', b='', mode: str = 'append', key: str = '') -> dict:
		left, right = _parse_items(a), _parse_items(b)
		mode = str(mode or 'append').lower()
		if mode == 'append':
			merged = left + right
		elif mode == 'combine':
			merged = []
			for i in range(max(len(left), len(right))):
				item = {}
				if i < len(left) and isinstance(left[i], dict):
					item.update(left[i])
				if i < len(right) and isinstance(right[i], dict):
					item.update(right[i])
				merged.append(item if item else (left[i] if i < len(left) else right[i]))
		elif mode == 'dedupe':
			seen = set()
			merged = []
			for item in left + right:
				marker = str(item.get(key)) if key and isinstance(item, dict) else json.dumps(item, sort_keys=True, default=str)
				if marker not in seen:
					seen.add(marker)
					merged.append(item)
		else:
			return {'status': 'error', 'error': f'unsupported merge mode {mode!r} (append|combine|dedupe)'}
		return {'status': 'success', 'items': merged, 'count': len(merged), 'mode': mode}


class WaitNodeCap:
	"""Timed wait as a pipeline step (pauses the run thread)."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def pause(self, seconds: float = 0) -> dict:
		wait = float(clamp(seconds, 0, 86400, default=0))
		if wait > 0:
			time.sleep(wait)
		return {'status': 'success', 'waited_s': wait}
