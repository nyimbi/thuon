# core/skill_registry.py
"""
Unified skill / capability registry for Thuon.

Design
------
Phase 0: SkillRegistry wraps both existing hardcoded registries
(CAPABILITY_REGISTRY from web_app and _REGISTRY from thuon.py) through
two bootstrap methods, then augments with any SKILL.md files found in:

  thuon_platform/skills/<skill-name>/SKILL.md
  ~/.thuon/skills/<skill-name>/SKILL.md

SKILL.md files are the extension point for adding new capabilities without
touching Python code.  They take precedence over registry entries when both
exist for the same name.

Backward compatibility
----------------------
Both existing registries stay intact.  web_app.py calls
  SkillRegistry.get_instance().bootstrap(CAPABILITY_REGISTRY, _CATEGORY_MAP)
at app startup, and thuon.py calls
  SkillRegistry.get_instance().augment_cli(_REGISTRY)
after defining _REGISTRY.  Both dicts continue to work as before.
"""

from __future__ import annotations

import logging
import re
import threading
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger('thuon.skill_registry')

from core.bundle import skills_roots as _sr
_SKILL_DIRS: list[Path] = _sr()


# ── Models ────────────────────────────────────────────────────────────────────

class SkillParam(BaseModel):
	model_config = ConfigDict(extra='allow')

	name: str
	type: str = 'str'
	required: bool = False
	default: Any = None
	choices: list[str] = Field(default_factory=list)
	options: list[str] = Field(default_factory=list)
	description: str = ''


class SkillManifest(BaseModel):
	"""Unified descriptor covering both CLI and web capability shapes."""

	model_config = ConfigDict(extra='forbid')

	name: str
	description: str
	module: str = ''
	class_name: str = ''        # serialised as 'class' in legacy dicts
	method: str = ''
	deps: list[str] = Field(default_factory=list)
	keywords: list[str] = Field(default_factory=list)
	category: str = 'general'
	params: list[SkillParam] = Field(default_factory=list)
	example: str = ''
	body: str = ''              # SKILL.md text below frontmatter
	source: str = 'registry'    # 'registry_web' | 'registry_cli' | 'skill_md'
	capability_alias: str = ''  # thuon.capability — maps this skill to an existing cap name
	model_tier: str = 'standard'  # 'fast' | 'standard' | 'frontier'

	# ── Backward-compat serialisation ────────────────────────────────────────

	def as_web_entry(self) -> dict[str, Any]:
		"""Dict compatible with the old CAPABILITY_REGISTRY entry shape."""
		return {
			'description': self.description,
			'method':      self.method,
			'params':      [_param_to_dict(p) for p in self.params],
			'deps':        self.deps,
			'module':      self.module,
			'class':       self.class_name,
		}

	def as_cli_entry(self) -> dict[str, Any]:
		"""Dict compatible with the old _REGISTRY entry shape."""
		return {
			'module':      self.module,
			'class':       self.class_name,
			'deps':        self.deps,
			'method':      self.method,
			'description': self.description,
			'keywords':    self.keywords,
			'example':     self.example,
		}


def _deps_list(value: Any) -> list[str]:
	"""Coerce deps/keywords-ish values: a bare string is ONE dep, not chars."""
	if isinstance(value, str):
		return [value] if value.strip() else []
	if isinstance(value, (list, tuple)):
		return [str(v) for v in value if str(v).strip()]
	return []


def _param_to_dict(p: SkillParam) -> dict[str, Any]:
	d: dict[str, Any] = {'name': p.name, 'type': p.type, 'required': p.required}
	if p.default is not None:
		d['default'] = p.default
	if p.choices:
		d['choices'] = p.choices
	if p.options:
		d['options'] = p.options
	return d


# ── Registry ──────────────────────────────────────────────────────────────────

class SkillRegistry:
	"""
	Singleton registry.

	Usage (web app):
	  SkillRegistry.get_instance().bootstrap(CAPABILITY_REGISTRY, _CATEGORY_MAP)

	Usage (CLI / Thuon facade):
	  SkillRegistry.get_instance().augment_cli(_REGISTRY)

	Lookup:
	  manifest = SkillRegistry.get_instance().get('deep_researcher')
	  results  = SkillRegistry.get_instance().search('find government tenders')
	"""

	_instance: ClassVar[SkillRegistry | None] = None
	_instance_lock: ClassVar = threading.Lock()

	def __init__(self) -> None:
		self._manifests: dict[str, SkillManifest] = {}
		self._category_map: dict[str, str] = {}
		self._bootstrapped: bool = False
		self._skills_discovered: bool = False

	@classmethod
	def get_instance(cls) -> SkillRegistry:
		with cls._instance_lock:
			if cls._instance is None:
				cls._instance = cls()
			return cls._instance

	@classmethod
	def reset(cls) -> None:
		"""Reset singleton — for tests only."""
		cls._instance = None

	# ── Bootstrap methods ─────────────────────────────────────────────────────

	def bootstrap(
		self,
		web_registry: dict[str, dict],
		category_map: dict[str, str],
	) -> None:
		"""
		Seed from CAPABILITY_REGISTRY + _CATEGORY_MAP (web_app.py).
		Safe to call multiple times; subsequent calls only add/update.
		"""
		for name, entry in web_registry.items():
			raw_params = entry.get('params') or []
			params = [SkillParam(**p) for p in raw_params if isinstance(p, dict)]
			self._manifests[name] = SkillManifest(
				name=name,
				description=entry.get('description', ''),
				module=entry.get('module', ''),
				class_name=entry.get('class', ''),
				method=entry.get('method', ''),
				deps=_deps_list(entry.get('deps')),
				params=params,
				category=category_map.get(name, 'general'),
				source='registry_web',
				model_tier=str(entry.get('model_tier') or 'standard'),
			)
		self._category_map.update(category_map)
		self._discover_skills()
		self._skills_discovered = True
		self._bootstrapped = True

	def augment_cli(self, cli_registry: dict[str, dict]) -> None:
		"""
		Augment with _REGISTRY (thuon.py CLI facade).
		Adds keywords/example to entries already known from web registry;
		creates new entries for CLI-only capabilities (document_generator, etc.).
		"""
		for name, entry in cli_registry.items():
			if name in self._manifests:
				m = self._manifests[name]
				updates: dict[str, Any] = {}
				if not m.keywords:
					updates['keywords'] = _deps_list(entry.get('keywords'))
				if not m.example:
					updates['example'] = entry.get('example', '')
				if updates:
					self._manifests[name] = m.model_copy(update=updates)
			else:
				self._manifests[name] = SkillManifest(
					name=name,
					description=entry.get('description', ''),
					module=entry.get('module', ''),
					class_name=entry.get('class', ''),
					method=entry.get('method', ''),
					deps=_deps_list(entry.get('deps')),
					keywords=_deps_list(entry.get('keywords')),
					example=entry.get('example', ''),
					source='registry_cli',
				)
		if not getattr(self, '_skills_discovered', False):
			self._discover_skills()
			self._skills_discovered = True

	def _discover_skills(self) -> None:
		"""Walk SKILL.md directories; merge into existing capability entries when aliased."""
		for skill_dir in _SKILL_DIRS:
			if not skill_dir.exists():
				continue
			for skill_md in sorted(skill_dir.rglob('SKILL.md')):
				try:
					manifest = _parse_skill_md(skill_md)
					alias = manifest.capability_alias
					if alias and alias in self._manifests:
						# Merge SKILL.md keywords/body/description into the existing capability
						# entry without overwriting its module/class/method/params.
						existing = self._manifests[alias]
						merged_keywords = list(dict.fromkeys(existing.keywords + manifest.keywords))
						updates: dict[str, Any] = {
							'keywords':         merged_keywords,
							'body':             manifest.body or existing.body,
							'description':      manifest.description or existing.description,
							'capability_alias': alias,
						}
						# A non-default tier in the frontmatter is an explicit routing
						# hint; 'standard' is the parse default, so it never overrides.
						if manifest.model_tier and manifest.model_tier != 'standard':
							updates['model_tier'] = manifest.model_tier
						self._manifests[alias] = existing.model_copy(update=updates)
						logger.debug('Merged skill %s into capability %s', manifest.name, alias)
					else:
						self._manifests[manifest.name] = manifest
						if manifest.category != 'general':
							self._category_map[manifest.name] = manifest.category
						logger.debug('Loaded skill %s from %s', manifest.name, skill_md)
				except Exception as exc:
					logger.warning('Failed to parse %s: %s', skill_md, exc)

	# ── Lookup API ────────────────────────────────────────────────────────────

	def get(self, name: str) -> SkillManifest | None:
		return self._manifests.get(name)

	def all(self) -> list[SkillManifest]:
		return list(self._manifests.values())

	def by_category(self, category: str) -> list[SkillManifest]:
		return [m for m in self._manifests.values() if m.category == category]

	def categories(self) -> set[str]:
		return {m.category for m in self._manifests.values()}

	def category_of(self, name: str) -> str:
		return self._category_map.get(name, 'general')

	def search(self, query: str, top_k: int = 5) -> list[SkillManifest]:
		try:
			top_k = max(0, int(top_k or 0))
		except (TypeError, ValueError):
			top_k = 5
		"""
		BM25-lite keyword search over name + description + keywords.
		Returns up to top_k manifests ranked by token overlap score.
		Matching is whole-token (not substring) with stopwords removed,
		so "ict" does not match "friction" and "for" does not match "forces".
		"""
		_stop = {'the', 'a', 'an', 'in', 'on', 'for', 'of', 'to', 'and', 'or', 'e', 'i'}

		def _stem(tok: str) -> str:
			if len(tok) > 4 and tok.endswith('ies'):
				return tok[:-3] + 'y'
			if len(tok) > 3 and tok.endswith('s') and not tok.endswith('ss'):
				return tok[:-1]
			return tok

		tokens = {_stem(t) for t in re.findall(r'\w+', query.lower()) if t not in _stop}
		if not tokens:
			return []

		scores: list[tuple[float, SkillManifest]] = []
		for m in self._manifests.values():
			haystack = (
				m.name.replace('_', ' ') + ' '
				+ m.description + ' '
				+ ' '.join(m.keywords)
			).lower()
			hay_tokens = {_stem(t) for t in re.findall(r'\w+', haystack)}
			name_tokens = {_stem(t) for t in re.findall(r'\w+', m.name.replace('_', ' ').lower())}
			score = sum(1.0 for t in tokens if t in hay_tokens) + 2.0 * len(tokens & name_tokens)
			if score:
				scores.append((score, m))

		scores.sort(key=lambda x: x[0], reverse=True)
		return [m for _, m in scores[:top_k]]

	def register(self, manifest: SkillManifest, category: str = 'general') -> None:
		"""Programmatically register a skill (e.g. from @t.capability decorator)."""
		self._manifests[manifest.name] = manifest
		self._category_map[manifest.name] = category

	# ── Backward-compat views ─────────────────────────────────────────────────

	def as_web_registry(self) -> dict[str, dict]:
		return {name: m.as_web_entry() for name, m in self._manifests.items()}

	def as_cli_registry(self) -> dict[str, dict]:
		return {
			name: m.as_cli_entry()
			for name, m in self._manifests.items()
			if m.module and m.class_name and m.method
		}

	def as_category_map(self) -> dict[str, str]:
		return dict(self._category_map)

	def __len__(self) -> int:
		return len(self._manifests)

	def __contains__(self, name: str) -> bool:
		return name in self._manifests


def _tolerant_frontmatter(text: str) -> dict[str, Any]:
	import yaml
	"""
	Line-oriented fallback used when yaml.safe_load rejects a SKILL.md
	frontmatter block.

	Extracts the fields we actually need (name, description, keywords,
	category, model_tier, license, the `thuon:` block).  Values may be
	inline scalars or YAML block scalars (`>`, `>-`, `|`, `|-`); block
	scalars consume indented continuation lines the same way YAML does,
	joining them with spaces.

	The entire `thuon:` mapping is JSON-ish TOML-no — we just grab its raw
	text and try safe_load on it; if that fails (a malformed embedded block)
	it is discarded rather than bricking the rest of discovery.
	"""
	import re as _re

	result: dict[str, Any] = {}
	lines = text.splitlines()
	i = 0
	n = len(lines)
	while i < n:
		line = lines[i]
		stripped = line.strip()
		if not stripped or stripped.startswith('#'):
			i += 1; continue
		if ':' not in line or line[:1].isspace():
			i += 1; continue
		key, _, value = line.partition(':')
		key = key.strip()
		value = value.strip()
		# block scalar: consume indented children
		if value in ('>', '>-', '|', '|-', '>-', '>+'):
			chunks = []
			i += 1
			while i < n and (lines[i].startswith('  ') or lines[i].startswith('\t')):
				chunks.append(lines[i].strip())
				i += 1
			result[key] = ' '.join(chunks) if chunks else ''
			continue
		# top-level nested thuon: mapping
		if key == 'thuon':
			block_lines = []
			i += 1
			while i < n and (lines[i].startswith('  ') or lines[i].startswith('\t')):
				block_lines.append(lines[i])
				i += 1
			block = '\n'.join(block_lines)
			try:
				result['thuon'] = yaml.safe_load(block) or {}
			except yaml.YAMLError:
				result['thuon'] = {}
			continue
		result[key] = value
		i += 1

	# Keywords may be inline `[a, b]`, strip brackets and split on commas
	if isinstance(result.get('keywords'), str):
		kw = result['keywords'].strip().strip('[]')
		result['keywords'] = [x.strip(' \"\'') for x in kw.split(',') if x.strip()]
	# description block scalars may include a leading sentence on the same line
	if isinstance(result.get('description'), str) and result['description'] == '':
		result.pop('description', None)
	if 'name' not in result:
		# best effort from the dir, caller will fall back to path.parent.name
		result.setdefault('name', None)
	return result


# ── SKILL.md parser ───────────────────────────────────────────────────────────

def _parse_skill_md(path: Path) -> SkillManifest:
	"""
	Parse a SKILL.md file into a SkillManifest.

	Expected format::

	  ---
	  name: my_skill
	  description: What this skill does
	  keywords: [keyword1, keyword2]
	  thuon:
	    module: capabilities.my_module
	    class: MyClass
	    method: run
	    deps: [ai_engine]
	    category: research
	    params:
	      - name: topic
	        type: str
	        required: true
	  ---

	  Body text: natural language description, trigger phrases,
	  usage examples.  Injected into context when the skill activates.
	"""
	import yaml  # already in requirements

	text = path.read_text(encoding='utf-8-sig')
	fm: dict[str, Any] = {}
	body = text

	if text.startswith('---'):
		parts = text.split('---', 2)
		if len(parts) >= 3:
			try:
				fm = yaml.safe_load(parts[1]) or {}
			except yaml.YAMLError as exc:
				# Some source bundles (Claude-skill imports) use YAML that
				# PyYAML rejects — e.g. description: >- followed by a bare
				# sentence on the same line instead of a block. Keep the body.
				logger.warning('Tolerant YAML parse for %s: %s', path.name, exc)
				fm = _tolerant_frontmatter(parts[1])
				if not fm.get('name'):
					raise ValueError('no name recovered from frontmatter')
			body = parts[2].strip()

	if not isinstance(fm, dict):
		fm = {}
	thuon_ns: dict[str, Any] = fm.pop('thuon', {}) or {}
	if not isinstance(thuon_ns, dict):
		thuon_ns = {}
	name = str(fm.get('name') or path.parent.name)

	# thuon.params may be a list of SkillParam dicts OR a dict of fixed exec kwargs;
	# top-level fm.params is always a list of SkillParam dicts.
	thuon_params_raw = thuon_ns.get('params')
	if isinstance(thuon_params_raw, list):
		raw_params = thuon_params_raw
	else:
		raw_params = fm.get('params') or []
	if not isinstance(raw_params, list):
		raw_params = []
	params = [SkillParam(**p) for p in raw_params if isinstance(p, dict)]

	keywords_raw = fm.get('keywords') or []
	if isinstance(keywords_raw, str):
		keywords = [k.strip() for k in keywords_raw.split(',') if k.strip()]
	else:
		keywords = _deps_list(keywords_raw)
	return SkillManifest(
		name=name,
		description=str(fm.get('description', '')),
		module=str(thuon_ns.get('module') or fm.get('module') or ''),
		class_name=str(thuon_ns.get('class') or fm.get('class') or ''),
		method=str(thuon_ns.get('method') or fm.get('method') or ''),
		deps=_deps_list(thuon_ns.get('deps') or fm.get('deps')),
		keywords=keywords,
		category=str(thuon_ns.get('category') or fm.get('category') or 'general'),
		params=params,
		example=str(fm.get('example') or ''),
		body=body,
		source='skill_md',
		capability_alias=str(thuon_ns.get('capability') or ''),
		model_tier=str(thuon_ns.get('model_tier') or fm.get('model_tier') or 'standard'),
	)
