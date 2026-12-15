# core/pipeline_runner.py
"""
Pipeline-as-YAML executor.

Define multi-step capability workflows in YAML; the runner resolves
{input.x} and {steps.step_name.key} template variables at runtime.

Example YAML (thuon_platform/data/pipelines/competitive_report.yaml):

  name: competitive_report
  description: Full competitive intelligence report as PDF
  steps:
    - name: market
      capability: market_sales_research
      params:
        industry: "{input.industry}"
    - name: intel
      capability: competitive_intelligence_operative
      params:
        company_name: "{input.company}"
        industry: "{steps.market.market_size}"
    - name: report
      capability: document_generator
      params:
        topic: "Competitive analysis: {input.company}"
        format: pdf
        context: "{steps.intel.analysis}"
"""

from __future__ import annotations
import logging
import os
import re
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
	from core.pipeline_hooks import PipelineHooks
	from thuon import Thuon

# Imported at module level, not inside the loop: the four fire_* calls are
# guarded by `_hooks_active`, but a conditional import leaves StepEvent
# possibly-unbound to any reader that cannot follow the guard. pipeline_hooks
# imports nothing from this module, so there is no cycle to defer.
from core.pipeline_hooks import StepEvent

logger = logging.getLogger('thuon.pipeline_runner')

class _NoopCheckpointStore:
	"""Used when the real store fails to initialise — all ops are no-ops."""
	def start_run(self, *a, **kw) -> str:              return ''
	def save_step(self, *a, **kw) -> None:             pass
	def mark_completed(self, *a, **kw) -> None:        pass
	def mark_failed(self, *a, **kw) -> None:           pass
	def get_step_results(self, run_id: str) -> dict:   return {}
	def resume_run(self, run_id: str) -> dict | None:  return None


from core.bundle import pipelines_dir as _pd
_PIPELINES_DIR = str(_pd())


def _resolve_template(value: Any, inputs: dict, step_results: dict) -> Any:
	"""Substitute {input.x} and {steps.name.key} in strings, recursing into lists and dicts."""
	if isinstance(value, list):
		return [_resolve_template(v, inputs, step_results) for v in value]
	if isinstance(value, dict):
		return {k: _resolve_template(v, inputs, step_results) for k, v in value.items()}
	if not isinstance(value, str):
		return value
	def replacer(m: re.Match) -> str:
		expr = m.group(1)
		parts = expr.split('.')
		try:
			if parts[0] == 'input':
				return str(inputs.get(parts[1], m.group(0)))
			elif parts[0] == 'steps' and len(parts) >= 3:
				step = step_results.get(parts[1], {})
				result = step
				for part in parts[2:]:
					if isinstance(result, dict):
						result = result.get(part, m.group(0))
					else:
						return str(result)
				return str(result)
		except (IndexError, KeyError):
			pass
		return m.group(0)
	return re.sub(r'\{([^}]+)\}', replacer, value)


def _resolve_params(params: dict, inputs: dict, step_results: dict) -> dict:
	return {
		k: _resolve_template(v, inputs, step_results)
		for k, v in (params or {}).items()
	}


def _eval_condition(expr: Any, inputs: dict, step_results: dict) -> bool:
	"""Evaluate a step ``when`` condition after {steps.x.y}/{input.x}
	substitution. Safe subset only: comparisons, and/or/not, membership,
	arithmetic on numeric literals, string/number constants. Anything
	else (calls, names, attributes) raises — a silently-misparsed gate
	is worse than a loud failure."""
	if isinstance(expr, bool):
		return expr
	resolved = _resolve_template(str(expr), inputs, step_results).strip()
	if resolved in ('', 'None', 'false', 'False', '0'):
		return False
	if resolved in ('true', 'True', '1'):
		return True
	if '{' in resolved or '}' in resolved:
		raise ValueError(f'condition references an unavailable value: {expr!r} (resolved: {resolved!r})')
	import ast as _ast

	try:
		tree = _ast.parse(resolved, mode='eval')
	except SyntaxError as exc:
		raise ValueError(f'invalid condition {expr!r}: {exc}') from exc

	def _ev(node):
		if isinstance(node, _ast.Expression):
			return _ev(node.body)
		if isinstance(node, _ast.Constant):
			if isinstance(node.value, (str, int, float, bool)) or node.value is None:
				return node.value
			raise ValueError(f'unsupported constant in condition {expr!r}')
		if isinstance(node, _ast.BoolOp):
			vals = [_ev(v) for v in node.values]
			if isinstance(node.op, _ast.And):
				return all(bool(v) for v in vals)
			if isinstance(node.op, _ast.Or):
				return any(bool(v) for v in vals)
			raise ValueError(f'unsupported boolean operator in condition {expr!r}')
		if isinstance(node, _ast.UnaryOp) and isinstance(node.op, (_ast.Not, _ast.USub, _ast.UAdd)):
			v = _ev(node.operand)
			if isinstance(node.op, _ast.Not):
				return not bool(v)
			return -v if isinstance(node.op, _ast.USub) else +v
		if isinstance(node, _ast.Compare):
			left = _ev(node.left)
			for op, comp in zip(node.ops, node.comparators, strict=True):
				right = _ev(comp)
				if isinstance(op, _ast.Eq):
					ok = left == right
				elif isinstance(op, _ast.NotEq):
					ok = left != right
				elif isinstance(op, _ast.Lt):
					ok = left < right
				elif isinstance(op, _ast.LtE):
					ok = left <= right
				elif isinstance(op, _ast.Gt):
					ok = left > right
				elif isinstance(op, _ast.GtE):
					ok = left >= right
				elif isinstance(op, _ast.In):
					ok = left in right
				elif isinstance(op, _ast.NotIn):
					ok = left not in right
				else:
					raise ValueError(f'unsupported comparison in condition {expr!r}')
				if not ok:
					return False
				left = right
			return True
		if isinstance(node, _ast.BinOp) and isinstance(node.op, (_ast.Add, _ast.Sub, _ast.Mult, _ast.Div)):
			l, r = _ev(node.left), _ev(node.right)
			if isinstance(node.op, _ast.Add):
				return l + r
			if isinstance(node.op, _ast.Sub):
				return l - r
			if isinstance(node.op, _ast.Mult):
				return l * r
			return l / r
		if isinstance(node, (_ast.List, _ast.Tuple, _ast.Set)):
			vals = [_ev(e) for e in node.elts]
			return set(vals) if isinstance(node, _ast.Set) else vals
		raise ValueError(f'unsupported syntax in condition {expr!r}: {type(node).__name__}')

	return bool(_ev(tree))


def _parse_clock(s: Any) -> int:
	"""Minutes since midnight for '8', '08:00', '0800' (24:00 allowed as end)."""
	text = str(s or '').strip()
	if ':' in text:
		_h, _m = text.split(':', 1)
	else:
		if not text.isdigit() or len(text) not in (1, 2, 3, 4):
			raise ValueError(f'invalid clock time {s!r} (expected HH:MM)')
		_h, _m = (text[:-2] or '0', text[-2:]) if len(text) > 2 else (text, '0')
	try:
		h, m = int(_h), int(_m)
	except ValueError:
		raise ValueError(f'invalid clock time {s!r} (expected HH:MM)') from None
	if not (0 <= h <= 24 and 0 <= m <= 59 and not (h == 24 and m != 0)):
		raise ValueError(f'clock time out of range {s!r}')
	return h * 60 + m


def parse_active_window(window: Any) -> tuple[int, int, str | None]:
	"""Parse an active window into (start_min, end_min, tz_name|None).

	Forms: 'HH:MM-HH:MM', 'HH:MM-HH:MM@Europe/London',
	{'start': 'HH:MM', 'end': 'HH:MM', 'timezone': 'Europe/London'}.
	Malformed input raises ValueError — a silently-ignored window would
	let a flow run at hours the operator explicitly excluded."""
	if isinstance(window, dict):
		start_s, end_s = window.get('start'), window.get('end')
		tz = str(window.get('timezone') or window.get('tz') or '') or None
	else:
		text = str(window or '').strip()
		tz = None
		if '@' in text:
			text, tz = text.rsplit('@', 1)
			tz = tz.strip() or None
		parts = text.split('-', 1)
		if len(parts) != 2:
			raise ValueError(f'invalid active_window {window!r} (expected HH:MM-HH:MM)')
		start_s, end_s = parts[0].strip(), parts[1].strip()
	return _parse_clock(start_s), _parse_clock(end_s), tz


def in_active_window(window: Any, now: Any = None) -> bool:
	"""True if `now` (datetime; default: current local time) is inside the
	window. Start inclusive, end exclusive; start > end wraps midnight."""
	if not window:
		return True
	start_min, end_min, tz_name = parse_active_window(window)
	from datetime import datetime as _dt

	if now is None:
		if tz_name:
			from zoneinfo import ZoneInfo

			now = _dt.now(ZoneInfo(tz_name))
		else:
			now = _dt.now()
	cur = now.hour * 60 + now.minute
	if start_min <= end_min:
		return start_min <= cur < end_min
	return cur >= start_min or cur < end_min


class PipelineRunner:
	def __init__(
		self,
		platform: 'Thuon',
		hooks: 'PipelineHooks | None' = None,
		checkpoint_store=None,
	):
		self._platform = platform
		self._hooks = hooks
		self._checkpoint_store = checkpoint_store
		self._depth = 0

	def _get_checkpoint_store(self):
		if not self._checkpoint_store:
			try:
				from core.pipeline_checkpoint_store import get_checkpoint_store
				self._checkpoint_store = get_checkpoint_store()
			except Exception:
				pass
		return self._checkpoint_store

	def _run_sub_pipeline(self, name: str, sub_inputs: dict) -> dict:
		if getattr(self, '_depth', 0) >= 5:
			raise ValueError(f'sub-workflow nesting deeper than 5 at {name!r}')
		import pathlib as _pl

		import yaml as _yaml

		base = _pl.Path(str(name)).name
		spec = None
		for ext in ('.yaml', '.yml'):
			path = _pl.Path(_PIPELINES_DIR) / f'{base}{ext}'
			if path.exists():
				spec = _yaml.safe_load(path.read_text(encoding='utf-8'))
				break
		if not spec:
			raise ValueError(f'sub-workflow pipeline {name!r} not found')
		child = PipelineRunner(self._platform, hooks=None, checkpoint_store=self._checkpoint_store)
		child._depth = self._depth + 1
		result = child.run(spec, sub_inputs or {})
		data = result.to_dict() if hasattr(result, 'to_dict') else result
		return data if isinstance(data, dict) else {'result': data}

	def _dispatch_sub(self, step: dict, params: dict) -> dict:
		name = str(step.get('pipeline') or params.get('pipeline') or '')
		if not name:
			raise ValueError('sub-workflow step needs pipeline: <name>')
		if step.get('capability') in ('sub_workflow', '__pipeline__') and 'inputs' in params:
			raw = params.get('inputs')
		else:
			raw = {k: v for k, v in params.items() if k != 'pipeline'}
		if isinstance(raw, str):
			import json as _json

			try:
				parsed = _json.loads(raw)
				raw = parsed if isinstance(parsed, dict) else {'value': parsed}
			except Exception:
				raw = {'value': raw}
		return self._run_sub_pipeline(name, raw if isinstance(raw, dict) else {})

	def run(
		self,
		pipeline: str | dict,
		inputs: dict | None = None,
		run_id: str | None = None,
		resume_from_step: str | None = None,
	) -> Any:
		"""
		Run a pipeline with step-level checkpointing.

		Args:
			pipeline:  Pipeline name, path to YAML file, or inline dict
			inputs:    Template variable values (accessible as {input.x})
			run_id:    Supply an existing run_id to resume a previously
			           interrupted run from the last successful step.
			           Completed steps are replayed from the checkpoint store
			           without re-executing.  Omit to start a fresh run.
		"""
		inputs = inputs or {}
		spec = self._load(pipeline)
		pipeline_name = spec.get('name', '')

		cs = self._get_checkpoint_store()

		if run_id:
			resume_data = cs.resume_run(run_id) if cs else None
		else:
			run_id = cs.start_run(pipeline_name, inputs, spec=spec) if cs else None
			resume_data = None
		self.last_run_id = run_id

		# Restore already-completed steps
		if resume_data:
			_raw_steps: dict[str, dict] = dict(resume_data.get('completed_steps', {}))
			step_results = {
				k: (v.get('result') if isinstance(v, dict) and 'result' in v else v)
				for k, v in _raw_steps.items()
			}
			resume_from: str | None = resume_data.get('resume_from_step')
			logger.info(
				'Resuming pipeline %s run %s (%d steps already done)',
				pipeline_name, run_id, len(step_results),
			)
		else:
			step_results = {}
			resume_from = None

		if resume_from_step and resume_data:
			_order = [(s.get('name') or s.get('capability')) for s in (spec.get('steps') or [])]
			if resume_from_step in _order:
				_cut = _order.index(resume_from_step)
				step_results = {k: v for k, v in step_results.items() if k in _order[:_cut]}
				resume_from = resume_from_step

		last_result = None
		stopped_at = None
		# None when no hooks are registered, so every fire_* site below is
		# guarded by a plain truthiness test on this one name.
		hooks = self._hooks
		if hooks is not None and hooks.is_empty():
			hooks = None
		_hooks_active = hooks is not None

		try:
			for step in spec.get('steps', []):
				step_name  = step.get('name') or step.get('capability', f'step_{len(step_results)}')
				cap_name   = step['capability']
				raw_params = step.get('params', {})
				params     = _resolve_params(raw_params, inputs, step_results)

				# Resume logic: skip steps that have already been completed
				if resume_from and step_name != resume_from:
					if step_name in step_results:
						continue  # already completed
				elif resume_from and step_name == resume_from:
					resume_from = None  # start executing from here

				# Also skip steps replayed via completed_steps (no resume_from set)
				if not resume_from and step_name in (resume_data or {}).get('completed_steps', {}):
					logger.debug('Pipeline %s step %s: replaying from checkpoint', pipeline_name, step_name)
					last_result = step_results[step_name]
					continue

				# Conditional execution + active-window gating. `when`
				# gates on earlier outputs/inputs; active_window (step-level,
				# else flow-level spec.active_window) gates on the clock.
				# Either failing -> skip (default), stop (terminate the
				# flow successfully) or fail (abort). Complementary `when`
				# expressions on sibling steps choose between options.
				_when = step.get('when')
				_gate_reason = None
				if _when and not step.get('for_each') and not _eval_condition(_when, inputs, step_results):
					_gate_reason = f'condition false ({_when})'
				if _gate_reason is None:
					_window = step.get('active_window') or spec.get('active_window')
					if _window and not in_active_window(_window):
						_gate_reason = f'outside active window {_window}'
				if _gate_reason is not None:
					_on_false = str(step.get('on_false') or 'skip').strip().lower()
					if _on_false not in ('skip', 'stop', 'fail'):
						raise ValueError(f'step {step_name}: on_false must be skip|stop|fail, got {_on_false!r}')
					_skipped = {'status': 'stopped' if _on_false == 'stop' else 'skipped',
					            'skipped': True, 'condition': str(_when or ''), 'reason': _gate_reason}
					if _on_false == 'fail':
						raise RuntimeError(f'{_gate_reason} at step {step_name}')
					logger.info('Pipeline %s step %s: %s -> %s', pipeline_name, step_name, _gate_reason, _on_false)
					step_results[step_name] = _skipped
					last_result = _skipped
					if cs and run_id:
						cs.save_step(run_id, step_name, cap_name, _skipped, 0.0, params=params)
					if _hooks_active:
						assert hooks is not None
						hooks.fire_after(StepEvent(
							pipeline_name=pipeline_name, step_name=step_name, cap_name=cap_name,
							params=params, result=_skipped, elapsed=0.0,
						))
					if _on_false == 'stop':
						stopped_at = step_name
						break
					continue

				# Optional inter-step timing: delay_before_s pauses before
				# this step runs (Workflow Builder connection delay, or set
				# directly in YAML). Resumed/replayed steps never wait.
				try:
					_delay = max(0.0, float(step.get('delay_before_s') or 0))
				except (TypeError, ValueError):
					_delay = 0.0
				if _delay > 0:
					logger.info('Pipeline %s step %s: waiting %ss (delay_before_s)', pipeline_name, step_name, _delay)
					time.sleep(_delay)

				if _hooks_active:
					hooks.fire_before(StepEvent(
						pipeline_name=pipeline_name,
						step_name=step_name,
						cap_name=cap_name,
						params=params,
					))

				# Execution: optional for_each repetition, retries with
				# backoff, continue-on-error, and an on_error_pipeline
				# hook. Dispatch handles connector methods, webhook
				# triggers (payload = workflow inputs) and sub-pipelines.
				_retry = step.get('retry') if isinstance(step.get('retry'), dict) else {}
				try:
					_max_attempts = max(1, min(10, int(_retry.get('max_attempts') or step.get('retry_attempts') or 1)))
				except (TypeError, ValueError):
					_max_attempts = 1
				try:
					_retry_delay = max(0.0, float(_retry.get('delay_s') or step.get('retry_delay_s') or 0))
				except (TypeError, ValueError):
					_retry_delay = 0.0
				_backoff = str(_retry.get('backoff') or 'fixed').lower()
				_continue_on_error = bool(step.get('continue_on_error'))

				def _once(_params, _cap_name=cap_name, _step=step):
					if _step.get('pipeline') or _cap_name in ('sub_workflow', '__pipeline__'):
						return self._dispatch_sub(_step, _params)
					_trig = str(_step.get('trigger') or '')
					if _trig in ('webhook', 'chat', 'form') or _cap_name in ('webhook_trigger', 'chat_trigger', 'form_trigger'):
						return {**inputs, 'status': 'success', 'trigger': _trig or _cap_name[:-len('_trigger')]}
					proxy = getattr(self._platform, _cap_name)
					step_method = str(_step.get('method') or '').strip()
					if step_method:
						fn = getattr(proxy, step_method, None)
						if not callable(fn):
							raise ValueError(f'capability {_cap_name!r} has no method {step_method!r}')
						_res = fn(**_params)
					else:
						_res = proxy(**_params)
					# Effects-gated steps (pending approval / always-you
					# block) are failures, not results: raise so retry/
					# on-error/continue_on_error semantics apply and the
					# pipeline never reports success past a gated step.
					if isinstance(_res, dict) and ('pending_approval' in _res or _res.get('blocked_always_you') or _res.get('blocked_budget')):
						raise RuntimeError(
							f"effects gate: {_res.get('error')} "
							f"(pending_approval={_res.get('approval_id')})")
					return _res

				_for_each = step.get('for_each')
				if _for_each:
					from core.capability_support import parse_items_value as _piv

					_resolved_each = _resolve_template(str(_for_each), inputs, step_results)
					if isinstance(_resolved_each, str) and '{' in _resolved_each:
						raise ValueError(f'for_each references an unavailable value: {_for_each!r}')
					_items = _piv(_resolved_each)
				else:
					_items = [None]

				result = None
				elapsed = 0.0
				for _attempt in range(1, _max_attempts + 1):
					_t0 = time.monotonic()
					try:
						if _for_each:
							_results = []
							for _item in _items:
								_p = _resolve_params(raw_params, {**inputs, 'item': _item}, step_results)
								_when_i = step.get('when')
								if _when_i and not _eval_condition(_when_i, {**inputs, 'item': _item}, step_results):
									_results.append({'skipped': True, 'item': _item, 'condition': str(_when_i)})
									continue
								_r = _once(_p)
								_results.append(_r.to_dict() if hasattr(_r, 'to_dict') else (_r if isinstance(_r, dict) else {'result': _r}))
							result = {'status': 'success', 'results': _results, 'count': len(_results)}
						else:
							result = _once(params)
						elapsed += time.monotonic() - _t0
						break
					except Exception as exc:
						elapsed += time.monotonic() - _t0
						if _attempt < _max_attempts:
							_wait = _retry_delay * (2 ** (_attempt - 1) if _backoff == 'exponential' else 1)
							logger.info('Pipeline %s step %s attempt %d failed (%s); retrying in %ss', pipeline_name, step_name, _attempt, exc, _wait)
							if _wait > 0:
								time.sleep(_wait)
							continue
						logger.error('Pipeline %s step %s failed: %s', pipeline_name, step_name, exc)
						if cs and run_id:
							cs.mark_failed(run_id, step_name, str(exc))
						if _hooks_active:
							hooks.fire_error(StepEvent(
								pipeline_name=pipeline_name,
								step_name=step_name,
								cap_name=cap_name,
								params=params,
								elapsed=elapsed,
								error=exc,
							))
						if _continue_on_error:
							result = {'status': 'error', 'error': str(exc), 'capability': cap_name, 'continued': True}
							break
						_err_pipe = spec.get('on_error_pipeline') or step.get('on_error_pipeline')
						if _err_pipe:
							try:
								logger.info('Pipeline %s: running error pipeline %s', pipeline_name, _err_pipe)
								self._run_sub_pipeline(str(_err_pipe), {'failed_step': step_name, 'error': str(exc), 'pipeline': pipeline_name, 'inputs': inputs})
							except Exception as _ep_exc:
								logger.error('Pipeline %s error pipeline failed: %s', pipeline_name, _ep_exc)
						raise

				# Normalize result for template resolution and checkpointing
				if hasattr(result, 'to_dict'):
					step_dict = result.to_dict()
				else:
					step_dict = result if isinstance(result, dict) else {'result': result}
				step_results[step_name] = step_dict
				last_result = result

				if cs and run_id:
					cs.save_step(run_id, step_name, cap_name, step_dict, elapsed, params=params)

				if _hooks_active:
					hooks.fire_after(StepEvent(
						pipeline_name=pipeline_name,
						step_name=step_name,
						cap_name=cap_name,
						params=params,
						result=step_dict,
						elapsed=elapsed,
					))

		except Exception:
			raise
		else:
			if cs and run_id:
				cs.mark_completed(run_id)

		if _hooks_active:
			hooks.fire_complete(StepEvent(
				pipeline_name=pipeline_name,
				step_name='__complete__',
				cap_name='',
				params={},
			))

		from core.result import ThuonResult

		payload: dict[str, Any] = {'pipeline': pipeline_name, 'steps': step_results, 'run_id': run_id}
		if stopped_at:
			payload['stopped_at'] = stopped_at
			payload['status'] = 'stopped'
		if spec.get('environment'):
			payload['environment'] = spec['environment']
		if last_result is not None:
			# Single-shape contract with backward-compatible keys: the last
			# step's fields are merged at top level (result['summary'] keeps
			# working) without overwriting pipeline/steps/run_id, and the
			# raw result also rides under 'result'.
			raw = last_result.to_dict() if hasattr(last_result, 'to_dict') else (
				last_result if isinstance(last_result, dict) else {'result': last_result})
			payload['result'] = raw
			if isinstance(raw, dict):
				for k, v in raw.items():
					payload.setdefault(k, v)
		# Post-run destinations (webhook/file): failures are logged on
		# the run, never fail the pipeline itself.
		for _dest in spec.get('destinations') or []:
			if not isinstance(_dest, dict):
				continue
			try:
				if _dest.get('type') == 'webhook' and _dest.get('url'):
					import requests as _requests

					_r = _requests.post(str(_dest['url']), json=payload, timeout=10)
					logger.info('Pipeline %s destination webhook -> %s', pipeline_name, _r.status_code)
				elif _dest.get('type') == 's3' and _dest.get('bucket'):
					import boto3 as _boto3  # pyrefly: ignore[missing-source-for-stubs]
					import json as _json_s3

					_s3 = _boto3.client('s3', endpoint_url=_dest.get('endpoint') or None)
					_key = str(_dest.get('key') or f'thuon-runs/{pipeline_name}/{run_id or "run"}.json')
					_s3.put_object(Bucket=str(_dest['bucket']), Key=_key,
					               Body=_json_s3.dumps(payload, default=str).encode('utf-8'))
					logger.info('Pipeline %s destination s3 -> s3://%s/%s', pipeline_name, _dest['bucket'], _key)
				elif _dest.get('type') == 'file' and _dest.get('path'):
					import json as _json
					from pathlib import Path as _Path

					_dest_path = _Path(str(_dest['path'])).expanduser()
					_dest_path.parent.mkdir(parents=True, exist_ok=True)
					with open(_dest_path, 'a', encoding='utf-8') as _f:
						_f.write(_json.dumps(payload, default=str) + '\n')
					logger.info('Pipeline %s destination file appended: %s', pipeline_name, _dest_path)
			except Exception as _dest_exc:
				logger.error('Pipeline %s destination failed: %s', pipeline_name, _dest_exc)

		return ThuonResult(payload, capability_name=f'pipeline:{pipeline_name}')

	def run_dynamic(
		self,
		task: str,
		inputs: dict | None = None,
		max_steps: int = 10,
		planner=None,
	) -> Any:
		"""
		Compile a natural-language task into a pipeline and execute it.

		The plan comes from the platform's ``pipeline_planner`` capability
		unless a ``planner`` callable is injected. The compiled spec is then
		run through ``run()``, so checkpointing, hooks and template
		resolution behave exactly as for a hand-written YAML pipeline.

		Args:
			task:      What the pipeline should accomplish.
			inputs:    Initial values, available as {input.x} in step params.
			max_steps: Cap on compiled steps.
			planner:   Optional callable (task=..., context=..., max_steps=...)
			           returning a plan dict. Defaults to
			           ``platform.pipeline_planner``.
		"""
		assert task, 'task must not be empty'
		inputs = inputs or {}

		if planner is None:
			try:
				planner = self._platform.pipeline_planner
			except AttributeError as exc:
				raise RuntimeError(
					'The platform exposes no pipeline_planner capability; '
					'pass planner= explicitly.'
				) from exc

		plan = planner(task=task, context=inputs, max_steps=max_steps)
		# The capability proxy wraps results in ThuonResult; a bare planner
		# returns a plain dict.
		if hasattr(plan, 'to_dict'):
			plan = plan.to_dict()
		if not isinstance(plan, dict):
			raise ValueError(
				f'Pipeline planner returned {type(plan).__name__}, expected a dict'
			)

		steps = plan.get('steps') or []
		if not steps:
			warnings = plan.get('warnings') or []
			raise ValueError(
				f'Pipeline planner produced no executable steps: {warnings}'
			)

		spec = {
			'name':        plan.get('pipeline_name') or 'dynamic_pipeline',
			'description': plan.get('description', ''),
			'steps':       steps,
		}
		logger.info(
			'Dynamic pipeline %s compiled from task %r (%d steps)',
			spec['name'], task, len(steps),
		)
		return self.run(spec, inputs)

	def resume(self, run_id: str, inputs: dict | None = None) -> Any:
		"""Resume a previously interrupted pipeline run by its run_id.

		Args:
			run_id: The run identifier returned when the run was originally started.
			inputs: Optional overrides merged on top of the stored inputs.

		Returns:
			The final pipeline result, same as ``run()``.
		"""
		cs = self._get_checkpoint_store()
		if not cs:
			raise RuntimeError('No checkpoint store available')
		resume_data = cs.resume_run(run_id)
		if not resume_data:
			raise ValueError(f'Run {run_id!r} not found or not resumable')
		stored_spec = (resume_data.get('run') or {}).get('spec')
		pipeline_name = resume_data['run']['pipeline_name']
		stored_inputs = resume_data['run'].get('inputs', {})
		merged_inputs = {**stored_inputs, **(inputs or {})}
		# Dynamic/inline pipelines were never written to disk, so resume
		# from the persisted spec when the name does not resolve to a file.
		target: Any = stored_spec if isinstance(stored_spec, dict) and stored_spec.get('steps') else pipeline_name
		return self.run(target, merged_inputs, run_id=run_id)

	def _load(self, pipeline: str | dict) -> dict:
		if isinstance(pipeline, dict):
			return pipeline
		import yaml
		# Try as file path first
		if os.path.exists(pipeline):
			with open(pipeline) as f:
				return yaml.safe_load(f)
		# Try in the pipelines directory
		candidates = [
			pipeline,
			os.path.join(_PIPELINES_DIR, pipeline),
			os.path.join(_PIPELINES_DIR, f'{pipeline}.yaml'),
			os.path.join(_PIPELINES_DIR, f'{pipeline}.yml'),
		]
		for path in candidates:
			if os.path.exists(path):
				with open(path) as f:
					return yaml.safe_load(f)
		raise FileNotFoundError(
			f'Pipeline {pipeline!r} not found. '
			f'Place YAML files in {_PIPELINES_DIR}/'
		)
