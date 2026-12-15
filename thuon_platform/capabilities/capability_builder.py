# capabilities/capability_builder.py
"""
New Capability Builder — describe a capability, get a buildable design.

Flow:
1. Search the existing catalog (SkillRegistry + token overlap) for close
   analogs of the request.
2. Ask the model to judge equivalence and, when a genuinely new capability
   is needed, design it: name, method, typed params, full Python code
   (house style), a wrapping SKILL.md, and a test skeleton.
3. Validate server-side: snake_case name, params shape, and the generated
   code must parse (ast) before anything is trusted.
4. Optionally write the files (capability module + SKILL.md). Registration
   snippets for both registries are generated deterministically.
"""

import ast
import re
from pathlib import Path

from core.ai_engine import AIModel
from core.capability_support import require_text, structured_call

_ROOT = Path(__file__).resolve().parent.parent
_NAME_RE = re.compile(r'^[a-z][a-z0-9_]*$')
_REF_TYPES = {'str', 'list', 'int', 'float', 'bool', 'date', 'dict'}


def _pascal(snake: str) -> str:
	return ''.join(part.capitalize() for part in snake.split('_') if part)


def _slugify(text: str) -> str:
	slug = re.sub(r'[^a-z0-9]+', '_', str(text or '').lower()).strip('_')
	return slug[:60].strip('_') or 'new_capability'


def _analog_candidates(description: str, limit: int = 8) -> list[dict]:
	candidates: list[dict] = []
	seen: set[str] = set()
	# Primary: token overlap over the web registry (clean descriptions,
	# capability-name tokens weighted — avoids merged-skill keyword noise).
	try:
		from core.registry import CAPABILITY_REGISTRY
		tokens = set(re.findall(r'[a-z0-9]{3,}', description.lower()))
		scored = []
		for name, cfg in CAPABILITY_REGISTRY.items():
			name_tokens = set(re.findall(r'[a-z0-9]{3,}', name.replace('_', ' ')))
			desc = str(cfg.get('description') or '')
			score = 3 * len(tokens & name_tokens) + sum(1 for t in tokens if t in desc.lower())
			scored.append((score, name, desc))
		for score, name, desc in sorted(scored, key=lambda p: -p[0]):
			if score and len(candidates) < limit:
				seen.add(name)
				candidates.append({'name': name, 'description': desc})
	except Exception:
		pass
	if len(candidates) < limit:
		try:
			from core.skill_registry import SkillRegistry
			for m in SkillRegistry.get_instance().search(description, top_k=limit):
				if m.name not in seen:
					seen.add(m.name)
					candidates.append({'name': m.name, 'description': m.description})
		except Exception:
			pass
	return candidates[:limit]


def _normalise_params(raw) -> list[dict]:
	params: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		name = str(item.get('name') or '').strip()
		if not _NAME_RE.match(name):
			continue
		ptype = str(item.get('type') or 'str').strip().lower()
		param: dict = {
			'name': name,
			'type': ptype if ptype in _REF_TYPES else 'str',
			'required': bool(item.get('required')),
			'description': str(item.get('description') or '')[:200],
		}
		if 'default' in item:
			param['default'] = item['default']
		params.append(param)
	return params


def _registry_snippets(name: str, description: str, method: str, params: list[dict]) -> dict:
	cls = _pascal(name)
	param_lines = ',\n'.join(
		'\t\t\t' + repr({
			'name': p['name'], 'type': p['type'], 'required': p['required'],
			**({'default': p['default']} if 'default' in p else {}),
			'description': p['description'],
		})
		for p in params
	)
	web_snippet = (
		f"\t'{name}': {{\n"
		f"\t\t'description': {description!r},\n"
		f"\t\t'method': '{method}',\n"
		f"\t\t'params': [\n{param_lines},\n\t\t],\n"
		f"\t\t'deps': ['ai_engine'],\n"
		f"\t\t'module': 'capabilities.{name}',\n"
		f"\t\t'class': '{cls}',\n"
		f"\t}},\n"
	)
	facade_snippet = (
		f"\t'{name}': {{\n"
		f"\t\t'module': 'capabilities.{name}',\n"
		f"\t\t'class': '{cls}',\n"
		f"\t\t'deps': ['ai_engine'],\n"
		f"\t\t'method': '{method}',\n"
		f"\t\t'description': {description!r},\n"
		f"\t\t'keywords': ['{name.replace('_', ' ')}'],\n"
		f"\t\t'example': 't.{name}(...)',\n"
		f"\t}},\n"
	)
	return {'web_app_registry': web_snippet, 'thuon_facade': facade_snippet}


class CapabilityBuilder:
	def __init__(self, ai_engine: AIModel, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine
		self.capabilities_dir = _ROOT / 'capabilities'
		self.skills_dir = _ROOT / 'skills'

	def build(self, description: str, capability_name: str = '', write_files: bool | str = False) -> dict:
		require_text(description=description)
		warnings: list[str] = []
		write = write_files is True or (isinstance(write_files, str) and write_files.strip().lower() in ('true', '1', 'yes'))
		requested_name = str(capability_name or '').strip()

		candidates = _analog_candidates(description)
		try:
			from core.registry import CAPABILITY_REGISTRY as _reg
			catalog_lines = '\n'.join(
				f"- {n}: {str(cfg.get('description') or '')[:140]}"
				for n, cfg in sorted(_reg.items())
			)
		except Exception:
			catalog_lines = ''
		prompt = (
			'You design new Thuon capabilities. Thuon capabilities are Python classes in '
			'thuon_platform/capabilities/ with tabs indentation, constructor dependency '
			'injection (ai_engine, search_engine, db_handler, rag_engine, template_manager), '
			'one entry method returning a dict, input validation via core.capability_support, '
			'and structured_call for LLM work.\n\n'
			f'Requested capability: {description.strip()[:2000]}\n'
			+ (f'Requested name: {requested_name}\n' if requested_name else '')
			+ f'\nExisting capabilities (name: description):\n{catalog_lines}\n\n'
			+ (f'Closest token matches: {", ".join(c["name"] for c in candidates)}\n\n' if candidates else '')
			+ 'Decide: if an existing capability already does this (or a close analog covers '
			'it with minor gaps), set analog_found=true, analog_name to it, '
			'analog_similarity 0..1, gaps to what is missing, and recommendation '
			'"use_existing". Otherwise design a new capability: snake_case '
			'capability_name, method_name, params (list of {name,type,required,description,default?}; '
			'types: str/list/int/float/bool/date/dict), complete Python code for the class '
			'(valid syntax, tabs, imports, docstring), a SKILL.md that wraps it via the thuon '
			'frontmatter block (module/class/method/deps/category/params), and a pytest skeleton '
			'with a fake AI engine. recommendation is "build_new".\n'
			'Return JSON with keys: analog_found (bool), analog_name (string), '
			'analog_similarity (number 0..1), gaps (string), recommendation '
			'("use_existing" or "build_new"), capability_name, method_name, description, '
			'params, code, skill_md, test_code.'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['recommendation'],
			optional_keys=['analog_found', 'analog_name', 'analog_similarity', 'gaps',
			               'capability_name', 'method_name', 'description', 'params',
			               'code', 'skill_md', 'test_code'],
		)
		warnings += list(result.get('warnings') or [])

		analog_name = str(result.get('analog_name') or '').strip()
		try:
			similarity = max(0.0, min(1.0, float(result.get('analog_similarity') or 0)))
		except Exception:
			similarity = 0.0
		analog_found = bool(result.get('analog_found')) and similarity >= 0.55
		recommendation = 'use_existing' if analog_found else str(result.get('recommendation') or 'build_new')
		if analog_found and analog_name not in {c['name'] for c in candidates}:
			warnings.append(f'model named analog {analog_name!r} outside the candidate search results')

		name = requested_name or str(result.get('capability_name') or '').strip()
		raw_name = name
		name = _slugify(name) if name else ''
		if name and not _NAME_RE.match(name):
			# slugify can leave a leading digit ("123-report" -> "123_report"),
			# which is not a valid module/class stem — prefix it.
			name = 'cap_' + name.lstrip('_')
			warnings.append(f'name {raw_name!r} is not snake_case; slugified to {name!r}')
		method = str(result.get('method_name') or 'run').strip()
		if not _NAME_RE.match(method):
			method = 'run'
			warnings.append('method_name invalid; defaulted to run')
		params = _normalise_params(result.get('params'))
		code = str(result.get('code') or '')
		skill_md = str(result.get('skill_md') or '')
		test_code = str(result.get('test_code') or '')
		new_description = str(result.get('description') or description).strip()[:300]

		code_valid = False
		ast_safety: dict | None = None
		if code:
			try:
				ast.parse(code)
				code_valid = True
			except SyntaxError as exc:
				warnings.append(f'generated code does not parse: {exc}')
				code_valid = False
			if code_valid:
				from core.ast_safety import validate_python

				ast_safety = validate_python(code)
				if not ast_safety['ok']:
					code_valid = False
					for v in ast_safety['violations']:
						warnings.append(f"AST safety violation L{v['line']} [{v['rule']}]: {v['detail']}")
				for w in ast_safety['warnings']:
					warnings.append(f"AST safety warning L{w['line']} [{w['rule']}]: {w['detail']}")

		written: list[str] = []
		if write and recommendation != 'use_existing' and name:
			if not code_valid:
				warnings.append('not writing files: generated code is invalid')
			else:
				cap_path = self.capabilities_dir / f'{name}.py'
				if cap_path.exists():
					warnings.append(f'capability file already exists: {cap_path}')
				else:
					cap_path.write_text(code if code.endswith('\n') else code + '\n', encoding='utf-8')
					written.append(str(cap_path))
				skill_dir = self.skills_dir / name
				skill_path = skill_dir / 'SKILL.md'
				if skill_md and not skill_path.exists():
					skill_dir.mkdir(parents=True, exist_ok=True)
					skill_path.write_text(skill_md if skill_md.endswith('\n') else skill_md + '\n', encoding='utf-8')
					written.append(str(skill_path))
				elif skill_path.exists():
					warnings.append(f'skill file already exists: {skill_path}')

		snippets = _registry_snippets(name or 'new_capability', new_description, method, params) if name else {}
		status = 'degraded' if result.get('status') == 'degraded' or (code and not code_valid) else 'success'
		out: dict = {
			'status': status,
			'recommendation': recommendation,
			'analog': {
				'found': analog_found,
				'name': analog_name,
				'similarity': round(similarity, 2),
				'gaps': str(result.get('gaps') or ''),
				'candidates_searched': [c['name'] for c in candidates],
			},
			'capability': {
				'name': name,
				'description': new_description,
				'method': method,
				'class': _pascal(name) if name else '',
				'params': params,
			},
			'code': code,
			'code_valid': code_valid,
			'ast_safety': ast_safety,
			'skill_md': skill_md,
			'test_code': test_code,
			'registry_snippets': snippets,
			'written_files': written,
			'next_steps': (
				['Use the existing analog — see analog.gaps for any extension worth adding.']
				if recommendation == 'use_existing' else [
					'Review the generated code, apply the registry snippets, add the catalog entry,',
					'add tests, then restart Thuon to register it everywhere.',
				]
			),
			'warnings': warnings,
		}
		if status == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'capability_builder': {'description': 'New Capability Builder: describe a capability you need — it checks for a close '
	                'existing analog first, otherwise designs the new capability (Python code, '
	                'SKILL.md, tests, registry snippets) and can write the files.',
	 'method': 'build',
	 'params': [{'name': 'capability_name',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional snake_case name; otherwise proposed by the builder'},
	            {'name': 'description',
	             'type': 'textarea',
	             'required': True,
	             'description': 'What the new capability should do, in plain words (multiple lines '
	                            'welcome)'},
	            {'name': 'write_files',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'Optional: when true, also writes capabilities/<name>.py and '
	                            'skills/<name>/SKILL.md into the repo (never overwrites). Leave off to '
	                            'just preview the design.'}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.capability_builder',
	 'class': 'CapabilityBuilder',
	 'category': 'dev',
	 'builder': False,
	 'effects': 'write'},
}
