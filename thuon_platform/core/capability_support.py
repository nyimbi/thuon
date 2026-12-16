# core/capability_support.py
"""
Shared plumbing for business capabilities.

Four problems recur across the thin capabilities and are fixed here once:

1. unvalidated arguments          -> require_text / require_list / require_date
2. secrets reaching the prompt    -> redact_secrets (recursive)
3. LLM JSON trusted as-is        -> structured_call (validated, always a dict)
4. swallowed persistence errors   -> persist_record (reported, never silent)
"""
from __future__ import annotations

import datetime as _dt
import logging
import re
from typing import Any

from core.output_validator import validated_llm_call

logger = logging.getLogger('thuon.capability_support')

_SECRET_MARKERS = (
	'password', 'passwd', 'secret', 'token', 'api_key', 'apikey',
	'private_key', 'credential', 'access_key',
)


class CapabilityInputError(ValueError):
	"""Raised when a capability is called with unusable arguments."""


# ── Argument validation ──────────────────────────────────────────────────────

def filter_call_kwargs(sig: Any, params: dict[str, Any]) -> dict[str, Any]:
	"""Filter call params to a signature, respecting **kwargs delegates.

	Methods declared as ``def m(self, *args, **kwargs)`` (cap delegates
	to core engines) must receive every kwarg; filtering to the literal
	parameter names ('args'/'kwargs') would silently drop all arguments
	at every dispatch seam."""
	import inspect as _inspect

	if any(p.kind is _inspect.Parameter.VAR_KEYWORD
		   for p in sig.parameters.values()):
		return dict(params)
	return {k: v for k, v in params.items() if k in sig.parameters}


def require_text(**fields: Any) -> None:
	for name, value in fields.items():
		if not isinstance(value, str) or not value.strip():
			raise CapabilityInputError(f'{name} must be a non-empty string')


def require_list(name: str, value: Any) -> None:
	if not isinstance(value, list) or not value:
		raise CapabilityInputError(f'{name} must be a non-empty list')


def require_mapping(name: str, value: Any) -> None:
	if not isinstance(value, dict):
		raise CapabilityInputError(f'{name} must be an object/dict')


def require_date(name: str, value: Any) -> _dt.date:
	if not isinstance(value, str):
		raise CapabilityInputError(f'{name} must be an ISO date string (YYYY-MM-DD)')
	try:
		return _dt.date.fromisoformat(value.strip())
	except ValueError as exc:
		raise CapabilityInputError(
			f'{name} must be an ISO date (YYYY-MM-DD), got {value!r}'
		) from exc


# ── Deterministic helpers ────────────────────────────────────────────────────

def stable_id(*parts: Any, max_len: int = 60) -> str:
	"""Deterministic slug from the inputs, so ids never depend on the model."""
	raw = '-'.join(str(p) for p in parts if p not in (None, ''))
	slug = re.sub(r'[^a-z0-9]+', '-', raw.lower()).strip('-')
	return slug[:max_len] or 'unnamed'


def clamp(value: Any, low: float, high: float, default: float | None = None) -> float:
	try:
		number = float(value)
	except (TypeError, ValueError):
		number = default if default is not None else low
	return max(low, min(high, number))


def string_list(value: Any) -> list[str]:
	"""Coerce a value to a list of non-empty, unique strings."""
	items = value if isinstance(value, list) else ([value] if value not in (None, '') else [])
	out: list[str] = []
	seen: set[str] = set()
	for item in items:
		text = str(item).strip()
		if text and text.lower() not in seen:
			seen.add(text.lower())
			out.append(text)
	return out


# ── Secret handling ─────────────────────────────────────────────────────────

def redact_secrets(value: Any, path: str = '') -> tuple[Any, list[str]]:
	"""
	Recursively redact values whose key looks like a credential.

	Returns (clean_value, redacted_paths). Only the key names are reported,
	never the values, so the result is safe to log.
	"""
	if isinstance(value, dict):
		clean: dict = {}
		hits: list[str] = []
		for key, item in value.items():
			child = f'{path}.{key}' if path else str(key)
			if any(marker in str(key).lower() for marker in _SECRET_MARKERS):
				clean[key] = '***redacted***'
				hits.append(child)
			else:
				clean[key], sub = redact_secrets(item, child)
				hits.extend(sub)
		return clean, hits
	if isinstance(value, (list, tuple)):
		items, hits = [], []
		for i, item in enumerate(value):
			clean, sub = redact_secrets(item, f'{path}[{i}]')
			items.append(clean)
			hits.extend(sub)
		return items, hits
	return value, []


# ── Structured LLM output ───────────────────────────────────────────────────

def text_engine(ai):
	"""
	Return an object exposing `generate_text`.

	`AIModel` defines `generate_text`; some custom engines only expose
	`generate`. Capabilities call this instead of assuming one name.
	"""
	if hasattr(ai, 'generate_text'):
		return ai
	if hasattr(ai, 'generate'):
		class _Adapter:
			def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
				return ai.generate(prompt)
		return _Adapter()
	raise TypeError(f'{type(ai).__name__} cannot generate text')


def structured_call(
	ai_engine,
	prompt: str,
	required_keys: list[str],
	optional_keys: list[str] | None = None,
	max_retries: int = 2,
) -> dict:
	"""
	Validated LLM call that always returns a dict with a `status`.

	`success` carries the parsed object; `degraded` carries `raw_response`
	and a warning instead of pretending the call succeeded.
	"""
	result = validated_llm_call(
		ai_engine,
		prompt,
		required_keys=list(required_keys),
		optional_keys=list(optional_keys or []),
		max_retries=max_retries,
	)
	if result.get('status') == 'parse_failed' or any(k not in result for k in required_keys):
		missing = sorted(set(required_keys) - set(result))
		return {
			'status': 'degraded',
			'raw_response': str(result.get('result', ''))[:4000],
			'warnings': [f'model output lacked required keys: {missing}'],
		}
	result.setdefault('status', 'success')
	return result


# ── Persistence ─────────────────────────────────────────────────────────────

# ── Remote-argument validation (shell / SQL injection guards) ──────────────
#
# Sysadmin wrappers interpolate arguments into commands that run over SSH.
# These validators restrict values to a conservative character set so a caller
# cannot break out of the intended command. Each returns the cleaned value or
# raises CapabilityInputError with a precise message.

_UNIT_RE = re.compile(r'^[A-Za-z0-9_.@:-]{1,128}$')
_DB_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_.-]{0,62}$')
_PATH_RE = re.compile(r'^/[A-Za-z0-9_./-]+$')
_GIT_REF_RE = re.compile(r'^[A-Za-z0-9_./~^:{}-]{1,200}$')
_RSYNC_RE = re.compile(r'^([A-Za-z0-9_.-]+@)?[A-Za-z0-9_.-]+:[A-Za-z0-9_./-]+$')


def valid_unit_name(value: Any, label: str = 'service') -> str:
	"""A systemd unit name safe to interpolate into a shell command."""
	name = str(value or '').strip()
	if not _UNIT_RE.match(name):
		raise CapabilityInputError(
			f'invalid {label} {name!r}: allowed characters are letters, digits, _ . @ : -'
		)
	return name


def valid_db_name(value: Any) -> str:
	name = str(value or '').strip()
	if not _DB_RE.match(name):
		raise CapabilityInputError(
			f'invalid database name {name!r}: expected letters, digits, _ . - '
			'(SQL identifiers, never quoted literals)'
		)
	return name


def valid_remote_path(value: Any, label: str = 'path') -> str:
	"""An absolute remote path without traversal or shell metacharacters."""
	path = str(value or '').strip()
	if not _PATH_RE.match(path) or '..' in path.split('/'):
		raise CapabilityInputError(
			f'invalid {label} {path!r}: expected an absolute path like /var/backups/postgres'
		)
	return path


def valid_git_ref(value: Any) -> str:
	ref = str(value or '').strip()
	if not _GIT_REF_RE.match(ref) or '..' in ref or ref.startswith('-'):
		raise CapabilityInputError(f'invalid git ref {ref!r}')
	return ref


def valid_rsync_target(value: Any) -> str:
	target = str(value or '').strip()
	if not _RSYNC_RE.match(target.replace('~', 'T')) or '..' in target:
		raise CapabilityInputError(
			f'invalid rsync target {target!r}: expected [user@]host:/path'
		)
	return target

def persist_record(handler, table: str, payload: dict, context: str = '') -> dict:
	"""
	Persist one record and report the outcome.

	A missing handler or a failed insert is returned as data, never swallowed.
	"""
	if handler is None:
		return {'saved': False, 'reason': 'no database handler configured'}
	try:
		handler.insert_data(table, payload)
	except Exception as exc:
		logger.error('%s: failed to persist to %s: %s', context or 'capability', table, exc)
		return {'saved': False, 'table': table, 'error': str(exc)}
	return {'saved': True, 'table': table}


def parse_items_value(value) -> list:
	"""Coerce lists / JSON or Python-literal strings / single values to a list."""
	import ast as _ast
	import json as _json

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
		parsed = _json.loads(text)
	except Exception:
		try:
			parsed = _ast.literal_eval(text)
		except Exception:
			return [text]
	if isinstance(parsed, list):
		return parsed
	if isinstance(parsed, dict):
		return [parsed]
	return [parsed]
