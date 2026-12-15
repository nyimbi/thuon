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
from typing import Any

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


_BLOCKED_HOSTS = {'metadata.google.internal', 'metadata.google.com'}


def _truthy(value) -> bool:
	if isinstance(value, bool):
		return value
	return str(value or '').strip().lower() in ('true', '1', 'yes')


def _ip_blocked(ip) -> bool:
	return bool(ip.is_private or ip.is_loopback or ip.is_link_local
				or ip.is_reserved or ip.is_multicast or ip.is_unspecified)


def _host_blocked(url: str) -> bool:
	"""SSRF guard host check: metadata hostnames, any non-public literal IP
	(private/loopback/link-local/reserved/multicast — including 127.0.0.1 and
	::1), and hostnames resolving to such addresses. DNS failures fail open
	(the request itself will fail); TOCTOU rebinding between check and connect
	remains a documented residual for this local tool."""
	import ipaddress
	import socket
	from urllib.parse import urlparse

	host = (urlparse(str(url)).hostname or '').lower()
	if host in _BLOCKED_HOSTS:
		return True
	try:
		return _ip_blocked(ipaddress.ip_address(host))
	except ValueError:
		pass
	try:
		for _family, _type, _proto, _canon, sockaddr in socket.getaddrinfo(host, None):
			try:
				if _ip_blocked(ipaddress.ip_address(sockaddr[0])):
					return True
			except ValueError:
				continue
	except (OSError, UnicodeError):
		return False
	return False


def _checked_request(method, url, headers, data, timeout, allow_private=False) -> tuple[Any, str]:
	"""requests with manual redirects; every hop's host is checked."""
	from urllib.parse import urljoin

	current = str(url)
	verb = str(method).upper()
	body = data
	resp = None
	for _hop in range(6):
		if not allow_private and _host_blocked(current):
			raise ValueError(f'blocked host (cloud metadata/link-local): {current}')
		resp = requests.request(verb, current, headers=headers, data=body,
		                        timeout=timeout, allow_redirects=False)
		if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get('Location'):
			current = urljoin(current, resp.headers['Location'])
			if resp.status_code == 303:
				verb, body = 'GET', None
			continue
		return resp, current
	return resp, current


_BANNED_BUILTIN_NAMES = {'eval', 'exec', 'compile', 'open', '__import__', 'globals',
                         'locals', 'vars', 'getattr', 'setattr', 'delattr', 'breakpoint'}


def _validate_python_code(code: str) -> str | None:
	"""Reject imports, private/dunder attribute access and dangerous
	builtins before subprocess execution. Defence-in-depth for
	operator-authored code, not a security boundary (the operator who
	can write a code node can already run shell commands locally)."""
	try:
		tree = ast.parse(str(code))
	except SyntaxError as exc:
		return f'code node syntax error: {exc}'
	for node in ast.walk(tree):
		if isinstance(node, (ast.Import, ast.ImportFrom)):
			return 'code node rejected: imports are not allowed in code nodes'
		if isinstance(node, ast.Attribute) and node.attr.startswith('_'):
			return f'code node rejected: private/dunder attribute access ({node.attr}) is not allowed'
		if isinstance(node, ast.Name) and node.id in _BANNED_BUILTIN_NAMES:
			return f'code node rejected: builtin {node.id!r} is not available in code nodes'
	return None


class HttpRequestCap:
	"""Generic HTTP node: any method against any URL, structured result.

	SSRF guard: cloud-metadata/link-local hosts are blocked unless
	allow_private=True (the operator explicitly targets them).
	"""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def request(self, method: str = 'GET', url: str = '', headers: str = '{}',
	            body: str = '', timeout_s: int = 30, allow_private: bool = False) -> dict:
		require_text(url=url)
		verb = str(method or 'GET').upper()
		if verb not in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD'):
			return {'status': 'error', 'error': f'unsupported HTTP method {verb!r}'}
		hdrs = _parse_json_obj(headers, {}) or {}
		try:
			resp, _final_url = _checked_request(
				verb, str(url), hdrs,
				(str(body) if body not in (None, '') else None),
				float(clamp(timeout_s, 1, 300, default=30)),
				allow_private=_truthy(allow_private),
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
			'status': 'success', 'method': verb, 'url': str(url), 'final_url': _final_url,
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

	def _run_javascript(self, code: str, data: dict, timeout_s) -> dict:
		import shutil as _shutil

		node_bin = _shutil.which('node')
		if not node_bin:
			return {'status': 'error', 'error': 'node binary not found (install Node.js for javascript code nodes)'}
		wrapper = (
			"const fs = require('fs');\n"
			"const data = JSON.parse(fs.readFileSync(0, 'utf8') || '{}');\n"
			"const input = data.input;\n"
			"let output = null;\n"
			"const _code = fs.readFileSync(process.argv[2], 'utf8');\n"
			"const _buf = []; const _orig = console.log;\n"
			"console.log = (...a) => { _buf.push(a.map(x => typeof x === 'string' ? x : JSON.stringify(x)).join(' ')); };\n"
			"let _err = null;\n"
			"try { eval(_code); } catch (e) { _err = String((e && e.stack) || e); } finally { console.log = _orig; }\n"
			"process.stdout.write(JSON.stringify({output: output, stdout: _buf.join('\\n'), error: _err}) + '\\n');\n"
		)
		timeout = float(clamp(timeout_s, 1, 300, default=30))
		with tempfile.TemporaryDirectory(prefix='thuon-code-node-js-') as td:
			wpath = Path(td) / 'wrapper.js'
			cpath = Path(td) / 'code.js'
			wpath.write_text(wrapper, encoding='utf-8')
			cpath.write_text(code, encoding='utf-8')
			try:
				proc = subprocess.run([node_bin, str(wpath), str(cpath)],
				                    input=json.dumps({'input': data}),
				                    capture_output=True, text=True, timeout=timeout)
			except subprocess.TimeoutExpired:
				return {'status': 'error', 'error': f'code node timed out after {timeout}s'}
		if proc.returncode != 0:
			return {'status': 'error', 'error': f'code node failed: {(proc.stderr or proc.stdout)[:4096]}'}
		try:
			out = json.loads((proc.stdout or '{}').strip().splitlines()[-1])
		except Exception:
			return {'status': 'error', 'error': f'code node produced no JSON output: {(proc.stdout or "")[:500]}'}
		if out.get('error'):
			return {'status': 'error', 'error': f'code node failed: {str(out["error"])[:4096]}', 'stdout': out.get('stdout', '')}
		return {'status': 'success', 'output': out.get('output'), 'stdout': out.get('stdout', '')}

	def run(self, code: str = '', input: str = '', timeout_s: int = 30,
			language: str = 'python') -> dict:
		require_text(code=code)
		_lang = str(language or 'python').lower()
		if _lang == 'python':
			_rejected = _validate_python_code(str(code))
			if _rejected:
				return {'status': 'error', 'error': _rejected}
		elif _lang in ('javascript', 'js'):
			import re as _re
			if _re.search(r'\brequire\s*\(|\bprocess\s*\.|\bmodule\s*\.|\bglobal\b|constructor|__proto__|\beval\s*\(|\bFunction\s*\(', str(code)):
				return {'status': 'error', 'error': 'code node rejected: javascript code nodes forbid require/process/module/global/constructor/eval/Function access'}
		if str(language or 'python').lower() not in ('python', 'javascript', 'js'):
			return {'status': 'error', 'error': f'unsupported code language {language!r} (python|javascript)'}
		if str(language or 'python').lower() in ('javascript', 'js'):
			_data = _parse_json_obj(input, None)
			if _data is None:
				_data = {'value': input} if input not in (None, '') else {}
			return self._run_javascript(str(code), _data, timeout_s)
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


class PollSourceCap:
	"""Polling source: GET a URL and report whether the payload changed.

	Pair with a schedule and/or for_each in the pipeline. Cost reminder:
	polls/day = 86400/interval_s; prefer a webhook trigger where the
	source offers push.
	"""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def poll(self, url: str = '', headers: str = '{}', last_hash: str = '', timeout_s: int = 30, allow_private: bool = False) -> dict:
		require_text(url=url)
		import hashlib as _hashlib

		hdrs = _parse_json_obj(headers, {}) or {}
		try:
			resp, _final_url = _checked_request(
				'GET', str(url), hdrs, None,
				float(clamp(timeout_s, 1, 300, default=30)),
				allow_private=_truthy(allow_private),
			)
		except Exception as exc:
			return {'status': 'error', 'error': f'poll failed: {exc}'}
		text = resp.text or ''
		digest = _hashlib.sha256(text.encode('utf-8', 'replace')).hexdigest()
		parsed = None
		if text:
			try:
				parsed = json.loads(text)
			except Exception:
				parsed = None
		return {
			'status': 'success', 'changed': digest != str(last_hash or ''),
			'hash': digest, 'status_code': resp.status_code,
			'ok': 200 <= resp.status_code < 300,
			'json': parsed, 'body': text[:65536],
		}


class TransformCap:
	"""Utility transforms (Zapier Formatter-style): text, dates, lists."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def text(self, value: str = '', op: str = 'trim', pattern: str = '', replacement: str = '', sep: str = ',') -> dict:
		op = str(op or 'trim').lower()
		text_value = '' if value is None else str(value)
		try:
			if op == 'trim':
				result = text_value.strip()
			elif op == 'upper':
				result = text_value.upper()
			elif op == 'lower':
				result = text_value.lower()
			elif op == 'split':
				result = text_value.split(sep or ',')
			elif op == 'join':
				result = (sep or ',').join(str(x) for x in _parse_items(value))
			elif op == 'replace':
				result = text_value.replace(str(pattern or ''), str(replacement or ''))
			elif op == 'extract':
				import re as _re

				m = _re.search(str(pattern or ''), text_value)
				result = (m.group(1) if m and m.groups() else (m.group(0) if m else ''))
			elif op == 'extract_all':
				import re as _re

				result = [g[0] if g else m.group(0) for m in _re.finditer(str(pattern or ''), text_value) for g in [m.groups()]]
			else:
				return {'status': 'error', 'error': f'unsupported text op {op!r} (trim|upper|lower|split|join|replace|extract|extract_all)'}
		except Exception as exc:
			return {'status': 'error', 'error': f'text transform failed: {exc}'}
		return {'status': 'success', 'value': result, 'op': op}

	def dates(self, value: str = '', op: str = 'format', pattern: str = '%Y-%m-%d', days: int = 0) -> dict:
		from datetime import datetime as _dt
		from datetime import timedelta as _td

		text_value = str(value or '').strip()
		try:
			dt = _dt.fromisoformat(text_value.replace('Z', '+00:00'))
		except Exception:
			return {'status': 'error', 'error': f'could not parse date {value!r} (expected ISO 8601)'}
		op = str(op or 'format').lower()
		if op == 'format':
			result = dt.strftime(str(pattern or '%Y-%m-%d'))
		elif op == 'add_days':
			result = (dt + _td(days=int(days or 0))).isoformat()
		elif op == 'weekday':
			result = dt.strftime('%A')
		elif op == 'epoch':
			result = int(dt.timestamp())
		else:
			return {'status': 'error', 'error': f'unsupported date op {op!r} (format|add_days|weekday|epoch)'}
		return {'status': 'success', 'value': result, 'op': op}

	def lists(self, value: str = '', op: str = 'sort', key: str = '', pattern: str = '') -> dict:
		items = _parse_items(value)
		op = str(op or 'sort').lower()
		try:
			if op == 'sort':
				result = sorted(items, key=lambda x: str(x.get(key)) if key and isinstance(x, dict) else str(x))
			elif op == 'reverse':
				result = list(reversed(items))
			elif op == 'unique':
				seen: set = set()
				result = []
				for item in items:
					marker = json.dumps(item, sort_keys=True, default=str)
					if marker not in seen:
						seen.add(marker)
						result.append(item)
			elif op == 'pluck':
				result = [x.get(key) if isinstance(x, dict) else None for x in items]
			elif op == 'filter_eq':
				result = [x for x in items if isinstance(x, dict) and str(x.get(key)) == str(pattern or '')]
			elif op == 'take':
				result = items[:max(0, int(pattern or 0))]
			else:
				return {'status': 'error', 'error': f'unsupported list op {op!r} (sort|reverse|unique|pluck|filter_eq|take)'}
		except Exception as exc:
			return {'status': 'error', 'error': f'list transform failed: {exc}'}
		return {'status': 'success', 'value': result, 'items': result, 'count': len(result), 'op': op}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'http_request': {'description': 'Generic HTTP node (n8n-style): any method against any URL with headers/body, '
	                'returns status_code, headers, body and parsed JSON.',
	 'method': 'request',
	 'params': [{'name': 'method',
	             'type': 'str',
	             'required': False,
	             'default': 'GET',
	             'description': 'GET|POST|PUT|PATCH|DELETE|HEAD'},
	            {'name': 'url',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Target URL'},
	            {'name': 'headers',
	             'type': 'str',
	             'required': False,
	             'default': '{}',
	             'description': 'JSON object of headers'},
	            {'name': 'body',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Request body (sent as-is)'},
	            {'name': 'timeout_s',
	             'type': 'int',
	             'required': False,
	             'default': 30,
	             'description': 'Timeout seconds (1-300)'},
	            {'name': 'allow_private', 'type': 'bool', 'required': False, 'default': False}],
	 'deps': [],
	 'module': 'capabilities.core_nodes',
	 'class': 'HttpRequestCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
	'code_node': {'description': 'Python code node: runs trusted code in a subprocess (restricted builtins, '
	                'timeout). Code reads `input` and sets `output`; returns output + captured stdout.',
	 'method': 'run',
	 'params': [{'name': 'code',
	             'type': 'textarea',
	             'required': True,
	             'default': '',
	             'description': 'Python code; set output = <value>'},
	            {'name': 'input',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'JSON object passed as `input`'},
	            {'name': 'timeout_s',
	             'type': 'int',
	             'required': False,
	             'default': 30,
	             'description': 'Timeout seconds (1-300)'},
	            {'name': 'language',
	             'type': 'str',
	             'required': False,
	             'default': 'python',
	             'description': 'python only'}],
	 'deps': [],
	 'module': 'capabilities.core_nodes',
	 'class': 'CodeNodeCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'irreversible'},
	'loop_items': {'description': 'Loop split node: slice a list into batches (items accepts a list or '
	                'JSON/Python-literal string, e.g. {steps.source.items}). For per-item repetition '
	                'use the step for_each field.',
	 'method': 'batch',
	 'params': [{'name': 'items',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'List, or JSON/Python-literal string of a list'},
	            {'name': 'batch_size',
	             'type': 'int',
	             'required': False,
	             'default': 1,
	             'description': 'Items per batch (1-1000)'},
	            {'name': 'from_index',
	             'type': 'int',
	             'required': False,
	             'default': 0,
	             'description': 'Start index for paging batches'}],
	 'deps': [],
	 'module': 'capabilities.core_nodes',
	 'class': 'LoopItemsCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
	'merge_items': {'description': 'Merge two item lists: append, combine-by-position (dict merge), or dedupe (by key '
	                'field or whole item).',
	 'method': 'combine',
	 'params': [{'name': 'a',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'First list (or {steps.x.items})'},
	            {'name': 'b',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Second list (or {steps.y.items})'},
	            {'name': 'mode',
	             'type': 'str',
	             'required': False,
	             'default': 'append',
	             'description': 'append|combine|dedupe'},
	            {'name': 'key',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Field for dedupe identity'}],
	 'deps': [],
	 'module': 'capabilities.core_nodes',
	 'class': 'MergeItemsCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
	'wait_node': {'description': 'Timed wait step: pauses the pipeline for the given seconds (0-86400), then '
	                'continues.',
	 'method': 'pause',
	 'params': [{'name': 'seconds',
	             'type': 'number',
	             'required': False,
	             'default': 0,
	             'description': 'Seconds to wait'}],
	 'deps': [],
	 'module': 'capabilities.core_nodes',
	 'class': 'WaitNodeCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
	'poll_source': {'description': 'Polling source node: GET a URL and report whether the payload changed (sha256 vs '
	                'last_hash). Pair with a schedule; prefer webhook triggers where the source offers '
	                'push.',
	 'method': 'poll',
	 'params': [{'name': 'url',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'URL to poll'},
	            {'name': 'headers',
	             'type': 'str',
	             'required': False,
	             'default': '{}',
	             'description': 'JSON object of headers'},
	            {'name': 'last_hash',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Previous poll hash (from an earlier poll_source result)'},
	            {'name': 'timeout_s',
	             'type': 'int',
	             'required': False,
	             'default': 30,
	             'description': 'Timeout seconds (1-300)'},
	            {'name': 'allow_private', 'type': 'bool', 'required': False, 'default': False}],
	 'deps': [],
	 'module': 'capabilities.core_nodes',
	 'class': 'PollSourceCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
	'transform': {'description': 'Utility transforms (Zapier Formatter-style): text ops '
	                '(trim/upper/lower/split/join/replace/extract), date ops '
	                '(format/add_days/weekday/epoch), list ops '
	                '(sort/reverse/unique/pluck/filter_eq/take).',
	 'method': 'text',
	 'params': [{'name': 'value',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Input value (or {steps.x.<key>})'},
	            {'name': 'op',
	             'type': 'str',
	             'required': False,
	             'default': 'trim',
	             'description': 'Operation for the chosen method'},
	            {'name': 'pattern',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Regex (extract), strftime format (dates), or key-field value '
	                            '(filter_eq/take count)'},
	            {'name': 'replacement',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Replacement text for replace'},
	            {'name': 'sep',
	             'type': 'str',
	             'required': False,
	             'default': ',',
	             'description': 'Separator for split/join'}],
	 'deps': [],
	 'module': 'capabilities.core_nodes',
	 'class': 'TransformCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
}
