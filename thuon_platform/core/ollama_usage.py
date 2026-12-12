# core/ollama_usage.py
"""
Ollama usage metrics (https://docs.ollama.com/api/usage).

Every Ollama response can carry per-call metrics — durations in
nanoseconds plus prompt/output/cache token counts:

    total_duration, load_duration, prompt_eval_count,
    prompt_eval_cached_count, prompt_eval_duration,
    eval_count, eval_duration

For `:cloud` models these are the numbers behind provider billing, so
Thuon records them (best-effort, never breaking the model call) into
the chat store and aggregates them for Settings → Usage, the model
pill tooltip, and capability results.

Transports differ (native /api/chat JSON, LangChain OllamaLLM/ChatOllama
metadata, LiteLLM usage objects), so `extract_usage` accepts all of
them and normalises to one shape.
"""

import logging
from collections.abc import Mapping

logger = logging.getLogger('thuon.ollama_usage')

_FIELDS = (
	'total_duration', 'load_duration', 'prompt_eval_count',
	'prompt_eval_cached_count', 'prompt_eval_duration', 'eval_count', 'eval_duration',
)
_ALIASES: dict[str, tuple[str, ...]] = {
	'total_duration': ('total_duration',),
	'load_duration': ('load_duration',),
	'prompt_eval_count': ('prompt_eval_count', 'input_tokens', 'prompt_tokens'),
	'prompt_eval_cached_count': ('prompt_eval_cached_count', 'cached_tokens', 'cache_read_tokens'),
	'prompt_eval_duration': ('prompt_eval_duration',),
	'eval_count': ('eval_count', 'output_tokens', 'completion_tokens'),
	'eval_duration': ('eval_duration',),
}
_ATTRS = ('usage_metadata', 'response_metadata', 'llm_output', 'token_usage', 'usage',
          'generations', 'generation_info', 'message')
_WALK_MODULES = ('langchain', 'pydantic', 'litellm', 'openai', 'core', 'builtins')


def is_cloud_model(model: str = '', endpoint: str = '') -> bool:
	"""Cloud = `:cloud` model variant, or any call routed to ollama.com."""
	if ':cloud' in (model or '').lower():
		return True
	return 'ollama.com' in (endpoint or '').lower()


def _as_int(value) -> int | None:
	try:
		if value is None or isinstance(value, bool):
			return None
		return int(float(value))
	except (TypeError, ValueError):
		return None


def _with_derived(out: dict) -> dict:
	prompt = out.get('prompt_eval_count') or 0
	output = out.get('eval_count') or 0
	out['total_tokens'] = prompt + output
	# Ollama Cloud omits eval/prompt durations (0) but sends total_duration;
	# fall back to it so speed stays meaningful for cloud calls.
	eval_ns = out.get('eval_duration') or out.get('total_duration') or 0
	out['output_tok_per_sec'] = round(output / (eval_ns / 1e9), 2) if eval_ns else 0.0
	prompt_ns = out.get('prompt_eval_duration') or out.get('total_duration') or 0
	out['prompt_tok_per_sec'] = round(prompt / (prompt_ns / 1e9), 2) if prompt_ns else 0.0
	cached = out.get('prompt_eval_cached_count') or 0
	out['cache_hit_ratio'] = round(cached / prompt, 4) if prompt else 0.0
	out['total_duration_s'] = round((out.get('total_duration') or 0) / 1e9, 3)
	return out


def normalize_usage(payload, model: str = '', source: str = '', cloud: bool | None = None) -> dict | None:
	"""Normalise one Ollama usage payload (native field names) or None."""
	if not isinstance(payload, Mapping):
		return None
	merged: dict = {}
	nested = payload.get('usage_metadata') or payload.get('usage') or payload.get('token_usage')
	if isinstance(nested, Mapping):
		merged.update(nested)
	details = merged.get('input_token_details') or payload.get('input_token_details')
	if isinstance(details, Mapping) and details.get('cache_read') is not None:
		merged.setdefault('prompt_eval_cached_count', details.get('cache_read'))
	merged.update({k: v for k, v in payload.items() if k not in ('usage', 'usage_metadata', 'token_usage')})
	out: dict[str, object] = {}
	for field in _FIELDS:
		for alias in _ALIASES[field]:
			val = _as_int(merged.get(alias))
			if val is not None:
				out[field] = val
				break
	if not out:
		return None
	model_name = str(payload.get('model') or model or '')
	out['model'] = model_name
	out['cloud'] = is_cloud_model(model_name) if cloud is None else bool(cloud)
	out['source'] = source or str(payload.get('source') or '')
	return _with_derived(out)


def _walkable(obj) -> bool:
	mod = type(obj).__module__ or ''
	if mod.startswith(_WALK_MODULES):
		return True
	return type(obj).__name__ in ('LLMResult', 'Generation', 'GenerationChunk', 'ChatGeneration', 'AIMessage', 'AIMessageChunk')


def _candidates(root) -> list[Mapping]:
	"""Collect candidate mappings hanging off a response object/dict."""
	out: list[Mapping] = []
	queue: list[tuple[object, int]] = [(root, 0)]
	seen: set[int] = set()
	while queue and len(out) < 40:
		obj, depth = queue.pop(0)
		if id(obj) in seen or depth > 4:
			continue
		seen.add(id(obj))
		if isinstance(obj, Mapping):
			out.append(obj)
			for key in ('usage_metadata', 'usage', 'token_usage', 'response_metadata',
			            'llm_output', 'generation_info', 'input_token_details'):
				if key in obj:
					queue.append((obj[key], depth + 1))
			continue
		if isinstance(obj, (list, tuple)):
			queue.extend((item, depth + 1) for item in obj[:4])
			continue
		if not _walkable(obj):
			continue
		for attr in _ATTRS:
			val = getattr(obj, attr, None)
			if val is not None and not isinstance(val, str):
				queue.append((val, depth + 1))
	return out


def extract_usage(obj, model: str = '', source: str = '', cloud: bool | None = None) -> dict | None:
	"""Pull Ollama usage fields out of any transport's response shape."""
	merged: dict[str, object] = {}
	model_name = model or ''
	for cand in _candidates(obj):
		if not model_name and cand.get('model'):
			model_name = str(cand['model'])
		for field in _FIELDS:
			if field in merged:
				continue
			for alias in _ALIASES[field]:
				val = _as_int(cand.get(alias))
				if val is not None:
					merged[field] = val
					break
		# LangChain cache details ride on usage_metadata.input_token_details.
		if 'prompt_eval_cached_count' not in merged:
			details = cand.get('input_token_details')
			if isinstance(details, Mapping):
				val = _as_int(details.get('cache_read'))
				if val is not None:
					merged['prompt_eval_cached_count'] = val
	if not merged:
		return None
	return normalize_usage({**merged, 'model': model_name}, model=model_name, source=source, cloud=cloud)


def aggregate_usage(usages: list[dict]) -> dict | None:
	"""Sum a sequence of normalised usages into one (chat-loop totals)."""
	clean = [u for u in usages or [] if u]
	if not clean:
		return None
	summed: dict[str, object] = {'model': clean[0].get('model') or ''}
	for field in _FIELDS:
		summed[field] = sum(int(u.get(field) or 0) for u in clean)
	summed['cloud'] = any(bool(u.get('cloud')) for u in clean)
	summed['source'] = clean[0].get('source') or ''
	summed['calls'] = len(clean)
	return _with_derived(summed)


def record_usage(usage: dict | None, source: str = '') -> dict | None:
	"""Persist one normalised usage row. Best-effort: never raises."""
	if not usage:
		return None
	if source:
		usage = {**usage, 'source': source}
	try:
		from core.chat_store import get_chat_store
		return get_chat_store().record_ollama_usage(usage)
	except Exception as exc:  # metering must never break a model call
		logger.debug('ollama usage record failed: %s', exc)
		return None
