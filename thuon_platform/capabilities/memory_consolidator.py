"""
Background memory consolidation — Hermes-inspired.

Runs after conversations or on schedule:
- Extracts new facts from recent episodes -> adds to MEMORY.md or USER.md
- Detects user preferences, corrections, and preferences -> updates USER.md
- Summarises old episodes into semantic facts
- Deduplicates conflicting facts

This is the "background review fork" pattern from Hermes.
"""
from __future__ import annotations

import json
import re
from typing import Any

from core.capability_support import string_list, text_engine


def _tokens(text: str) -> set[str]:
	return set(re.findall(r'[a-z0-9]{4,}', str(text or '').lower()))


def _new_facts(candidates, existing_text: str, warnings: list[str], label: str) -> list[str]:
	"""Normalise and dedupe candidate facts against each other and memory."""
	out: list[str] = []
	seen: set[str] = set()
	existing_tokens = _tokens(existing_text)
	for item in candidates:
		fact = str(item or '').strip()
		if not fact:
			continue
		key = fact.lower()
		tokens = _tokens(fact)
		is_existing = bool(
			key in (existing_text or '').lower()
			or (tokens and len(tokens & existing_tokens) / len(tokens) >= 2 / 3)
		)
		if key in seen:
			warnings.append(f'duplicate {label} fact dropped')
			continue
		seen.add(key)
		if is_existing:
			warnings.append(f'existing {label} fact skipped: {fact[:60]}')
			continue
		out.append(fact)
	return out


class MemoryConsolidator:
	def __init__(self, ai_engine: Any) -> None:
		self._ai = ai_engine

	def consolidate(
		self,
		conversation: str = '',
		force_full_scan: bool = False,
	) -> dict[str, Any]:
		"""
		Consolidate memory from recent activity.

		Returns: {user_facts_added, memory_facts_added, episodes_processed,
		          summary, status, warnings}
		"""
		try:
			from core.memory_store import get_memory_store
			ms = get_memory_store()
		except ImportError:
			return {'status': 'error', 'error': 'memory_store not available', 'warnings': []}

		warnings: list[str] = []
		total = {'user_facts': 0, 'memory_facts': 0, 'episodes_processed': 0}

		if str(conversation or '').strip():
			result = self._extract_from_text(conversation, ms, warnings)
			total['user_facts'] += result['user_facts']
			total['memory_facts'] += result['memory_facts']

		if force_full_scan or not str(conversation or '').strip():
			try:
				episodes = ms.recent_episodes(limit=20)
			except Exception as exc:
				warnings.append(f'episode scan unavailable: {exc}')
				episodes = []
			total['episodes_processed'] = len(episodes)
			episode_text = '\n'.join(
				f"[{e['type']}] {e['content'][:300]}" for e in episodes
			)
			if episode_text:
				result = self._extract_from_text(episode_text, ms, warnings)
				total['user_facts'] += result['user_facts']
				total['memory_facts'] += result['memory_facts']

		return {
			'user_facts_added': total['user_facts'],
			'memory_facts_added': total['memory_facts'],
			'episodes_processed': total['episodes_processed'],
			'summary': (
				f"Consolidated memory: {total['user_facts']} user facts, "
				f"{total['memory_facts']} company/context facts extracted."
			),
			'status': 'success',
			'warnings': warnings,
		}

	def _extract_from_text(self, text: str, ms: Any, warnings: list[str]) -> dict[str, int]:
		current_user   = ms.read_user()
		current_memory = ms.read_memory()

		prompt = f"""You are a memory consolidation agent. Extract new, durable facts from this text.

EXISTING USER PROFILE:
{current_user[:1500]}

EXISTING MEMORY:
{current_memory[:1500]}

TEXT TO ANALYZE:
{text[:4000]}

Extract only NEW facts not already in the existing profile/memory.
Focus on:
USER FACTS: personal preferences, working style, communication preferences, role details, goals, corrections the user made to prior behavior
COMPANY/CONTEXT FACTS: company wins, new hires, contract awards, strategic decisions, market intelligence, operational facts

Return JSON:
{{
  "user_facts": [
    "specific fact about the user (e.g. 'Prefers bullet lists over paragraphs')"
  ],
  "memory_facts": [
    "specific fact about the company or context (e.g. 'Won DHS contract worth $2.4M in June 2026')"
  ]
}}

Only include facts that are:
- Specific and durable (will still be true in 6 months)
- Not already captured in existing profile/memory
- Genuinely useful for future interactions

Return empty lists if nothing new and durable was found. Return only the JSON object."""

		response = text_engine(self._ai).generate_text(prompt)
		data = self._parse_json(response, warnings)

		user_facts = _new_facts(data.get('user_facts'), current_user, warnings, 'user')
		memory_facts = _new_facts(data.get('memory_facts'), current_memory, warnings, 'memory')

		user_count = 0
		for fact in user_facts:
			try:
				ms.add_user_fact(fact)
				user_count += 1
			except Exception as exc:
				warnings.append(f'failed to save user fact: {exc}')

		mem_count = 0
		for fact in memory_facts:
			try:
				ms.add_memory_fact(fact)
				mem_count += 1
			except Exception as exc:
				warnings.append(f'failed to save memory fact: {exc}')

		return {'user_facts': user_count, 'memory_facts': mem_count}

	@staticmethod
	def _parse_json(text: str, warnings: list[str] | None = None) -> dict[str, Any]:
		text = (text or '').strip()
		match = re.search(r'\{.*\}', text, re.DOTALL)
		if match:
			try:
				data = json.loads(match.group())
			except json.JSONDecodeError:
				data = None
			if isinstance(data, dict):
				def _raw_list(value):
					if isinstance(value, list):
						return [str(v) for v in value]
					return [str(value)] if value not in (None, '') else []
				return {
					'user_facts': _raw_list(data.get('user_facts')),
					'memory_facts': _raw_list(data.get('memory_facts')),
				}
		if warnings is not None:
			warnings.append('model output could not be parsed as JSON')
		return {'user_facts': [], 'memory_facts': []}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'memory_consolidator': {'description': 'Background memory consolidation: extract durable facts from recent activity into '
	                'USER.md and MEMORY.md.',
	 'method': 'consolidate',
	 'params': [{'name': 'conversation', 'type': 'text', 'required': False, 'default': ''},
	            {'name': 'force_full_scan', 'type': 'bool', 'required': False, 'default': False}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.memory_consolidator',
	 'class': 'MemoryConsolidator',
	 'category': 'research',
	 'builder': False,
	 'effects': 'write'},
}
