# capabilities/skill_hub.py
"""Skills management surface for Thuon.

Lists and runs the actual SKILL.md corpus (thuon_platform/skills/*/SKILL.md
and ~/.thuon/skills/*/SKILL.md) by parsing the files directly — the unified
SkillRegistry merges most skills into existing capabilities, which made a
registry-wide listing misleading. Each entry reports whether the skill is
prompt-only, backed by a Python capability, a YAML pipeline, or an alias
merged into an existing capability.
"""
from __future__ import annotations

import json
from typing import Any

from core.ai_engine import AIModel
from core.skill_registry import _SKILL_DIRS, SkillRegistry, _parse_skill_md


def _skill_files():
	paths = []
	for root in _SKILL_DIRS:
		if root.exists():
			paths.extend(sorted(root.rglob('SKILL.md')))
	return paths


def _find_skill(name: str):
	"""Locate a parsed skill manifest by name or directory name."""
	wanted = str(name or '').strip()
	for path in _skill_files():
		try:
			manifest = _parse_skill_md(path)
		except Exception:
			continue
		if manifest.name == wanted or path.parent.name == wanted:
			return manifest, path
	return None, None


class SkillHub:
	"""List, inspect, and run installed markdown skills."""

	def __init__(self, ai_engine: AIModel | None = None):
		self.ai_engine = ai_engine

	def list_skills(self, category: str = '', query: str = '') -> dict:
		"""List the SKILL.md corpus, optionally filtered by category/query."""
		category = str(category or '').strip().lower()
		query = str(query or '').strip().lower()
		reg = SkillRegistry.get_instance()
		out: list[dict] = []
		warnings: list[str] = []
		for path in _skill_files():
			try:
				m = _parse_skill_md(path)
			except Exception as exc:
				warnings.append(f'{path.parent.name}: {exc}')
				continue
			if category and m.category.lower() != category:
				continue
			haystack = f'{m.name} {m.description} {" ".join(m.keywords)}'.lower()
			if query and query not in haystack:
				continue
			kind = 'python' if m.module else ('pipeline' if getattr(m, 'pipeline', '') else 'prompt')
			target = reg.get(m.capability_alias) if m.capability_alias else None
			out.append({
				'name': m.name,
				'description': m.description,
				'category': m.category,
				'keywords': list(m.keywords),
				'kind': kind,
				'capability_alias': m.capability_alias,
				'alias_registered': target is not None and target.source != 'skill_md',
				'module': m.module,
				'class': m.class_name,
				'method': m.method,
				'model_tier': m.model_tier,
				'params': [p.name for p in m.params],
				'body_chars': len(m.body or ''),
				'path': str(path),
			})
		out.sort(key=lambda item: item['name'])
		return {'skills': out[:100], 'count': len(out), 'warnings': warnings}

	def run_skill(self, skill: str, instruction: str = '', query: str = '', arguments: str | dict | None = None) -> dict[str, Any]:
		"""Run a markdown skill by name (prompt, python-backed, pipeline, or alias)."""
		from core.capability_support import require_text

		require_text(skill=skill)
		text = (instruction or query or '').strip()
		manifest, _path = _find_skill(skill)
		if manifest is None:
			# Fall back to a registry-only manifest (programmatically registered skills).
			manifest = SkillRegistry.get_instance().get(skill)
		if manifest is None:
			return {'status': 'error', 'error': f'unknown skill {skill!r} (see skills_list)', 'skill': skill}

		extra: dict[str, Any] = {}
		if isinstance(arguments, dict):
			extra = dict(arguments)
		elif isinstance(arguments, str) and arguments.strip().startswith('{'):
			try:
				parsed = json.loads(arguments)
				if isinstance(parsed, dict):
					extra = parsed
			except Exception:
				pass
		if not text and not extra:
			return {
				'status': 'ready',
				'name': manifest.name,
				'description': manifest.description,
				'category': manifest.category,
				'kind': 'python' if manifest.module else 'prompt',
				'capability_alias': manifest.capability_alias,
				'module': manifest.module,
				'body': (manifest.body or '')[:4000],
			}

		ai = self.ai_engine
		if ai is None:
			from core.ai_engine import get_ai_engine
			ai = get_ai_engine('standard')

		# 1) Python-backed skill: dispatch to its class directly.
		if manifest.module and manifest.class_name and manifest.method:
			try:
				import importlib
				import inspect

				mod = importlib.import_module(manifest.module)
				cls = getattr(mod, manifest.class_name)
				dep_map: dict[str, Any] = {'ai_engine': ai}
				try:
					from core.search_engine import DuckDuckGoSearch
					dep_map['search_engine'] = DuckDuckGoSearch()
				except Exception:
					pass
				rename = {'db_handler': 'data_handler'}
				sig_init = inspect.signature(cls.__init__)
				kwargs = {rename.get(k, k): v for k, v in dep_map.items()
				          if k in sig_init.parameters or rename.get(k, k) in sig_init.parameters}
				instance = cls(**kwargs)
				method = getattr(instance, manifest.method)
				call_kwargs = self._skill_call_kwargs(manifest, method, text, extra)
				result = method(**call_kwargs)
				if isinstance(result, dict):
					result.setdefault('skill', manifest.name)
					result.setdefault('status', 'success')
					return result
				return {'skill': manifest.name, 'status': 'success', 'result': result}
			except Exception as exc:
				return {'status': 'error', 'error': str(exc), 'skill': manifest.name}

		# 2) Pipeline-backed skill.
		pipeline_name = getattr(manifest, 'pipeline', '') or ''
		if pipeline_name:
			try:
				from thuon import Thuon
				inputs = extra or ({'instruction': text} if text else {})
				result = Thuon().run_pipeline(pipeline_name, **inputs)
				data = result.to_dict() if hasattr(result, 'to_dict') else {'result': result}
				return {**data, 'skill': manifest.name, 'status': 'success'}
			except Exception as exc:
				return {'status': 'error', 'error': str(exc), 'skill': manifest.name}

		# 3) Prompt skill (standalone or merged into an aliased capability).
		from core.skill_runner import SkillRunner
		target = manifest.capability_alias if (manifest.capability_alias and SkillRegistry.get_instance().get(manifest.capability_alias)) else manifest.name
		if SkillRegistry.get_instance().get(target) is None:
			# Standalone skill not yet bootstrapped into the registry (e.g. CLI use).
			SkillRegistry.get_instance().register(manifest)
			target = manifest.name
		try:
			result = SkillRunner(target, ai).run(instruction=text or json.dumps(extra))
		except Exception as exc:
			return {'status': 'error', 'error': str(exc), 'skill': manifest.name}
		if isinstance(result, dict):
			result.setdefault('skill', manifest.name)
			result.setdefault('status', 'success')
			return result
		return {'skill': manifest.name, 'status': 'success', 'result': result}

	@staticmethod
	def _skill_call_kwargs(manifest, method, text: str, extra: dict) -> dict:
		import inspect

		params = list(inspect.signature(method).parameters.values())
		names = [
			p.name for p in manifest.params
			if p.name in inspect.signature(method).parameters
		]
		call: dict[str, Any] = {k: v for k, v in extra.items() if k in inspect.signature(method).parameters}
		if text and not call:
			preferred = [n for n in ('instruction', 'query', 'prompt', 'topic', 'text', 'input') if n in inspect.signature(method).parameters]
			if preferred:
				call[preferred[0]] = text
			else:
				required = [p.name for p in manifest.params if p.required]
				if required:
					call[required[0]] = text
		_ = names
		return call


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'skills_list': {'description': 'List the installed SKILL.md skills (prompt, Python-backed and pipeline skills), '
	                'optionally filtered by category or query.',
	 'method': 'list_skills',
	 'params': [{'name': 'category', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'query', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': [],
	 'module': 'capabilities.skill_hub',
	 'class': 'SkillHub',
	 'category': 'other',
	 'builder': False,
	 'effects': 'read'},
	'skills_run': {'description': 'Run an installed markdown skill by name: dispatches Python-backed skills to their '
	                'class, pipelines to the runner, prompt skills to the model.',
	 'method': 'run_skill',
	 'params': [{'name': 'skill', 'type': 'str', 'required': True},
	            {'name': 'instruction', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'query', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'arguments',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional JSON object of skill arguments'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.skill_hub',
	 'class': 'SkillHub',
	 'category': 'other',
	 'builder': False,
	 'effects': 'irreversible'},
}
