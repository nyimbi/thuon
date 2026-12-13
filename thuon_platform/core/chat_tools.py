# core/chat_tools.py
"""
Model tool-calling chat loop for the Thuon home/chat surface.

Unlike /api/do (platform-side BM25 routing to a single capability), this
loop puts the *model* in charge: it advertises capability tool definitions
(function schemas), the model decides which tools to call with which
arguments, results are fed back as tool messages, and the model writes the
final human-readable answer. A `thuon_search_tools` meta-tool lets the
model pull additional capability schemas into context when the initial
shortlist (BM25 top-k over the registry) doesn't cover the request.

Transport is Ollama's native /api/chat (tools parameter). The loop is a
generator of events so the web layer can stream progress
(tool_start / tool_end / done) over SSE while execution happens.

Executor contract: executor(cap_name, args: dict) -> result (any JSON-able).
"""

import json
import re
import time

import requests

SEARCH_TOOLS_NAME = 'thuon_search_tools'
SEARCH_DOCS_NAME = 'thuon_search_docs'

_TYPE_MAP = {
	'str': 'string', 'string': 'string', 'int': 'integer', 'float': 'number',
	'bool': 'boolean', 'list': 'array', 'dict': 'object', 'text': 'string',
	'select': 'string', 'textarea': 'string', 'number': 'number',
	'checkbox': 'boolean',
}

_SYSTEM_PROMPT = (
	'You are Thuon, an AI business-automation assistant. You have tools: '
	'Thuon capabilities. Use them whenever the request needs research, '
	'writing, analysis, documents, or any business task — do not answer '
	'from memory when a tool can do the work. You may call several tools '
	'in sequence, and you can call thuon_search_tools to discover more '
	'capabilities by keyword before acting. '
	'Write the final answer for a busy human: clear markdown with short '
	'headings, bullets and tables where they help. Never dump raw JSON. '
	'Summarise tool results faithfully — name the key findings, numbers '
	'and entities — and say plainly when a tool returned little or failed. '
	'For questions about Thuon itself — how a capability, skill, pipeline or subsystem '
	'works, where code lives, or which capability fits a need — call thuon_search_docs '
	'first and cite the returned titles.'
)


def _params_schema(params: list[dict]) -> dict:
	properties: dict[str, dict] = {}
	required: list[str] = []
	for p in params or []:
		if not isinstance(p, dict) or not p.get('name'):
			continue
		prop: dict = {'type': _TYPE_MAP.get(str(p.get('type') or 'str'), 'string')}
		if p.get('description'):
			prop['description'] = str(p['description'])
		if 'default' in p and p['default'] is not None:
			prop['default'] = p['default']
		properties[str(p['name'])] = prop
		if p.get('required'):
			required.append(str(p['name']))
	schema: dict = {'type': 'object', 'properties': properties}
	if required:
		schema['required'] = required
	return schema


def tool_definition(name: str, cfg: dict) -> dict:
	if not isinstance(cfg, dict):
		cfg = {}
	return {
		'type': 'function',
		'function': {
			'name': name,
			'description': str(cfg.get('description') or name.replace('_', ' ')),
			'parameters': _params_schema(list(cfg.get('params') or []) if isinstance(cfg.get('params'), list) else []),
		},
	}


def build_tools(registry: dict, names: list[str]) -> list[dict]:
	tools = [tool_definition(n, registry[n]) for n in names if n in registry]
	tools.append({
		'type': 'function',
		'function': {
			'name': SEARCH_TOOLS_NAME,
			'description': (
				'Search the Thuon capability catalog by keyword and return '
				'matching capability names and descriptions. Use this first '
				'if none of the currently available tools fits the request; '
				'call the returned tools on the next step.'
			),
			'parameters': {
				'type': 'object',
				'properties': {
					'query': {'type': 'string', 'description': 'Keywords describing the task, e.g. "lead generation prospects"'},
				},
				'required': ['query'],
			},
		},
	})
	tools.append({
		'type': 'function',
		'function': {
			'name': SEARCH_DOCS_NAME,
			'description': (
				'Search Thuon\'s own system knowledge base: capability registry entries, '
				'capability and core source code, docs, and SKILL.md skills. Use this '
				'whenever the user asks how Thuon works, how a capability/skill/pipeline '
				'is designed, where something lives, or which capability fits a need. '
				'Cite the returned titles in your answer.'
			),
			'parameters': {
				'type': 'object',
				'properties': {
					'query': {'type': 'string', 'description': 'Search terms, e.g. "lead_discovery Tier-3 push gate" or "how are capabilities registered"'},
				},
				'required': ['query'],
			},
		},
	})
	return tools


_TOKEN_RE = re.compile(r'[a-z0-9]{3,}')


def _token_score(text: str, haystack: str) -> int:
	tokens = set(_TOKEN_RE.findall(text.lower()))
	return sum(1 for t in tokens if t in haystack.lower())


def shortlist_names(registry: dict, text: str, top_k: int = 14) -> list[str]:
	"""BM25/SkillRegistry search when bootstrapped, lexical fallback otherwise."""
	names: list[str] = []
	try:
		from core.skill_registry import SkillRegistry
		for manifest in SkillRegistry.get_instance().search(text, top_k=top_k + 6):
			if manifest.name in registry and manifest.name not in names:
				names.append(manifest.name)
	except Exception:
		names = []
	if len(names) < top_k:
		scored = []
		for name, cfg in registry.items():
			haystack = f"{name.replace('_', ' ')} {cfg.get('description') or ''}"
			scored.append((_token_score(text, haystack), name))
		for _, name in sorted(scored, key=lambda p: -p[0]):
			if name not in names and len(names) < top_k:
				names.append(name)
	return names[:top_k]


def _parse_args(raw) -> dict:
	if isinstance(raw, dict):
		return dict(raw)
	if isinstance(raw, str) and raw.strip():
		try:
			parsed = json.loads(raw)
			return dict(parsed) if isinstance(parsed, dict) else {}
		except Exception:
			return {}
	return {}


def _sanitise_messages(messages: list[dict]) -> list[dict]:
	out: list[dict] = []
	for m in (messages or [])[-20:]:
		if not isinstance(m, dict):
			continue
		role = str(m.get('role') or '')
		content = str(m.get('content') or '').strip()
		if role in ('user', 'assistant') and content:
			out.append({'role': role, 'content': content[:8000]})
	return out


def _ollama_chat(endpoint: str, model: str, messages: list[dict], tools: list[dict]) -> dict:
	resp = requests.post(
		f"{endpoint.rstrip('/')}/api/chat",
		json={
			'model': model,
			'messages': messages,
			'tools': tools,
			'stream': False,
			'options': {'temperature': 0.2},
		},
		timeout=300,
	)
	resp.raise_for_status()
	payload = resp.json() or {}
	try:
		from core.ollama_usage import is_cloud_model, normalize_usage, record_usage
		usage = normalize_usage(payload, model=model, source='chat_tools',
		                        cloud=is_cloud_model(model, endpoint))
		if usage:
			payload['_usage'] = usage
			record_usage(usage)
	except Exception:
		pass
	return payload


def stream_chat(
	messages: list[dict],
	registry: dict,
	executor,
	endpoint: str,
	model: str,
	max_iterations: int = 8,
	post=None,
	system_extra: str = '',
):
	"""
	Yield chat events: tool_start / tool_end per call, then a final done
	event {'type': 'done', 'reply': str, 'calls': [...], 'model': str}.
	"""
	post = post or _ollama_chat
	system_prompt = _SYSTEM_PROMPT
	if system_extra and system_extra.strip():
		system_prompt += '\n\nProject context (standing instructions and attached files — treat as provided by the user):\n\n' + system_extra.strip()
	history: list[dict] = [{'role': 'system', 'content': system_prompt}]
	history += _sanitise_messages(messages)
	last_user = next((m['content'] for m in reversed(history) if m['role'] == 'user'), '')
	names = shortlist_names(registry, last_user)
	calls: list[dict] = []
	usages: list[dict] = []

	for _ in range(max_iterations):
		payload = post(endpoint, model, history, build_tools(registry, names))
		try:
			from core.ollama_usage import extract_usage, is_cloud_model
			usage = payload.get('_usage') or extract_usage(payload, model=model, source='chat_tools',
			                                               cloud=is_cloud_model(model, endpoint))
			if usage:
				usages.append(usage)
		except Exception:
			pass
		msg = payload.get('message') or {}
		if not isinstance(msg, dict):
			msg = {}
		tool_calls = msg.get('tool_calls') or []
		if not isinstance(tool_calls, list):
			tool_calls = []
		content = str(msg.get('content') or '').strip()
		if not tool_calls:
			from core.ollama_usage import aggregate_usage
			yield {
				'type': 'done',
				'reply': content or 'I could not produce an answer for that request.',
				'calls': calls,
				'model': model,
				'usage': aggregate_usage(usages),
			}
			return
		history.append({'role': 'assistant', 'content': content, 'tool_calls': tool_calls})

		for tc in tool_calls:
			if not isinstance(tc, dict):
				continue
			fn = tc.get('function') or {}
			if not isinstance(fn, dict):
				fn = {}
			name = str(fn.get('name') or '')
			args = _parse_args(fn.get('arguments'))
			yield {'type': 'tool_start', 'name': name, 'arguments': args}
			started = time.time()
			meta = name in (SEARCH_TOOLS_NAME, SEARCH_DOCS_NAME)
			if name == SEARCH_DOCS_NAME:
				from core.rag_index import search_system
				hits = search_system(str(args.get('query') or ''), top_k=6)
				result: object = {
					'results': [
						{'title': h.get('title', ''), 'path': h.get('path', ''), 'source': h.get('source', ''), 'text': str(h.get('text') or '')[:1500]}
						for h in hits if isinstance(h, dict)
					],
					'note': 'Ground your answer in these sources and cite their titles.',
				}
			elif meta:
				found = shortlist_names(registry, str(args.get('query') or ''), top_k=8)
				for n in found:
					if n not in names:
						names.append(n)
				result: object = {
					'tools': [
						{'name': n, 'description': str(registry[n].get('description') or '')}
						for n in found
					],
					'note': 'These tools are now available; call the fitting one next.',
				}
			elif name not in registry:
				result = {'error': f'Unknown capability {name!r}'}
			else:
				try:
					result = executor(name, args)
				except Exception as exc:  # tool failure is data for the model, not a crash
					result = {'error': str(exc)}
			elapsed = round(time.time() - started, 2)
			status = 'error' if isinstance(result, dict) and result.get('error') else 'success'
			call = {
				'name': name, 'arguments': args, 'elapsed': elapsed,
				'status': status, 'meta': meta, 'result': result,
			}
			calls.append(call)
			yield {'type': 'tool_end', **call}
			history.append({
				'role': 'tool',
				'tool_name': name,
				'content': json.dumps(result, default=str)[:6000],
			})

	from core.ollama_usage import aggregate_usage
	yield {
		'type': 'done',
		'reply': 'I stopped after several tool rounds — try narrowing the request, or ask me to continue.',
		'calls': calls,
		'model': model,
		'usage': aggregate_usage(usages),
	}
