# core/long_form_models.py
"""Long-form document models + reference registry, extracted from
capabilities/long_form_document_engine.py (800-line cap rule).
Behaviour unchanged; the cap imports these names back.
"""

from __future__ import annotations

import re
from collections import defaultdict
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field

_DEFAULT_WORD_TARGET = 50_000  # mirrors cap constant


class ExhibitSpec(BaseModel):
	model_config = ConfigDict(extra='forbid', validate_by_name=True)
	id:          str
	type:        str              # "table" | "mermaid" | "chart"
	title:       str
	description: str = ''
	data:        dict | None = None

class SectionSpec(BaseModel):
	model_config = ConfigDict(extra='forbid', validate_by_name=True)
	id:           str
	title:        str
	level:        int = 1
	parent_id:    str | None = None
	key_points:   list[str] = Field(default_factory=list)
	word_target:  int = 500
	exhibits:     list[ExhibitSpec] = Field(default_factory=list)
	dependencies: list[str] = Field(default_factory=list)
	is_key:       bool = False

class DocumentPlan(BaseModel):
	model_config = ConfigDict(extra='forbid', validate_by_name=True)
	title:                   str
	subtitle:                str = ''
	document_type:           str = 'report'
	target_audience:         str = ''
	executive_summary_brief: str = ''
	sections:                list[SectionSpec]
	total_word_target:       int = _DEFAULT_WORD_TARGET

class GeneratedSection(BaseModel):
	model_config = ConfigDict(extra='forbid', validate_by_name=True)
	spec:       SectionSpec
	content:    str
	raw:        str
	word_count: int
	summary:    str
	issues:     list[str] = Field(default_factory=list)

class LongDocResult(BaseModel):
	model_config = ConfigDict(extra='forbid', validate_by_name=True)
	title:           str
	markdown:        str
	toc:             str
	index:           str = ''
	word_count:      int
	section_count:   int
	exhibit_count:   int
	issues:          list[str] = Field(default_factory=list)
	elapsed_seconds: float = 0.0
	output_path:     str | None = None
	pdf_path:        str | None = None
	docx_path:       str | None = None
	status:          str = 'ok'


# ---------------------------------------------------------------------------
# Reference registry
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r'\[\[([A-Z]+):([\w\-]+)\]\]')


class RefRegistry:
	"""
	Pre-assigns all section and exhibit numbers before any LLM call.

	Section numbering uses a parent_id tree walk — not a linear counter —
	so nested hierarchies are correct regardless of section order in the
	list or topological reordering for generation.
	"""

	def __init__(self, plan: DocumentPlan):
		self.sections: dict[str, str] = {}
		self.exhibits: dict[str, str] = {}
		self._build(plan)

	def _build(self, plan: DocumentPlan) -> None:
		# Tree walk keyed by parent_id — correct for any nesting depth
		children: dict[str | None, list[SectionSpec]] = defaultdict(list)
		for sec in plan.sections:
			children[sec.parent_id].append(sec)

		def walk(parent_id: str | None, prefix: list[int]) -> None:
			for i, sec in enumerate(children[parent_id], start=1):
				num = prefix + [i]
				self.sections[sec.id] = '.'.join(str(n) for n in num)
				walk(sec.id, num)
		walk(None, [])

		# Exhibit flat numbering in document order (preserves plan.sections order)
		ex_counter = 0
		for sec in plan.sections:
			for exhibit in sec.exhibits:
				ex_counter += 1
				self.exhibits[exhibit.id] = f'Exhibit {ex_counter}'

	def to_prompt_block(self) -> str:
		lines = [
			'REFERENCE REGISTRY (use ONLY these tokens — '
			'NEVER write bare numbers like "Section 3"):'
		]
		if self.sections:
			lines.append('Sections:')
			for sid, num in self.sections.items():
				lines.append(f'  [[SEC:{sid}]] → Section {num}')
		if self.exhibits:
			lines.append('Exhibits:')
			for eid, label in self.exhibits.items():
				lines.append(f'  [[EX:{eid}]] → {label}')
		return '\n'.join(lines)

	def resolve(self, text: str) -> str:
		def sub(m: re.Match) -> str:
			kind, key = m.group(1), m.group(2)
			if kind == 'SEC':
				num = self.sections.get(key)
				return f'Section {num}' if num else f'[§{key}]'
			if kind == 'EX':
				return self.exhibits.get(key, f'[Exhibit:{key}]')
			return m.group(0)
		return _TOKEN_RE.sub(sub, text)

	def audit(self, raw_text: str) -> list[str]:
		"""Audit raw LLM output (pre-resolution) for bare number leakage."""
		bare = re.findall(r'(?:Section|Exhibit|Figure|Table)\s+\d+[\.\d]*', raw_text, re.IGNORECASE)
		if bare:
			return [f'Bare number leakage (LLM bypassed token system): {bare[:5]}']
		return []


# ---------------------------------------------------------------------------
# ToC utilities
# ---------------------------------------------------------------------------

def _github_slug(text: str) -> str:
	text = normalize('NFKD', text).encode('ascii', 'ignore').decode()
	text = text.lower()
	text = re.sub(r'[^\w\s-]', '', text)
	return re.sub(r'\s+', '-', text).strip('-')


def _parse_headings(markdown: str) -> list[dict]:
	headings: list[dict] = []
	seen: dict[str, int] = {}
	for line in markdown.splitlines():
		m = re.match(r'^(#{1,6})\s+(.+?)(?:\s+\{#([\w-]+)\})?$', line)
		if m:
			level  = len(m.group(1))
			text   = m.group(2).strip()
			anchor = m.group(3) or _github_slug(text)
			if anchor in seen:
				seen[anchor] += 1
				anchor = f'{anchor}-{seen[anchor]}'
			else:
				seen[anchor] = 0
			headings.append({'level': level, 'text': text, 'anchor': anchor})
	return headings


def _build_toc(headings: list[dict]) -> str:
	lines = ['## Table of Contents\n']
	for h in headings:
		indent = '  ' * (h['level'] - 1)
		lines.append(f"{indent}- [{h['text']}](#{h['anchor']})")
	return '\n'.join(lines)


# ---------------------------------------------------------------------------
# Main engine
