# capabilities/skill_hub.py
"""Skills management surface for Thuon.

Surfaces the SKILL.md plugin system as first-class capabilities so users can
list and run markdown skills from any Thuon entry point (web, CLI, NL router).
"""
from __future__ import annotations

from typing import Any

from core.ai_engine import AIModel
from core.skill_registry import SkillRegistry


class SkillHub:
	"""List, inspect, and run installed markdown skills."""

	def __init__(self, ai_engine: AIModel | None = None):
		self.ai_engine = ai_engine

	def list_skills(self, category: str = '', query: str = '') -> list[dict]:
		"""List markdown skills, optionally filtered by category/query."""
		reg = SkillRegistry.get_instance()
		category = str(category or '').strip()
		query = str(query or '').strip()
		manifests = reg.search(query, top_k=50) if query else reg.all()
		out = []
		for m in manifests:
			if category and m.category != category:
				continue
			out.append({
				'name': m.name,
				'category': m.category,
				'description': m.description,
				'type': 'markdown_skill',
				'has_body': bool(m.body),
				'model_tier': m.model_tier,
				'source': m.source,
			})
		return sorted(out, key=lambda item: item['name'])[:50]

	def run_skill(self, skill: str, instruction: str = '', query: str = '') -> dict[str, Any]:
		"""Run a markdown skill by name, with $ARGUMENTS substituted."""
		from core.capability_support import require_text
		from core.skill_runner import SkillRunner

		require_text(skill=skill)
		text = (instruction or query or '').strip()

		if not text:
			m = SkillRegistry.get_instance().get(skill)
			if m is None:
				return {'status': 'error', 'error': 'unknown skill', 'skill': skill}
			return {
				'name': skill,
				'body': m.body,
				'category': m.category,
				'description': m.description,
				'status': 'ready',
			}
		ai = self.ai_engine
		if ai is None:
			from core.ai_engine import get_ai_engine
			ai = get_ai_engine('standard')
		try:
			result = SkillRunner(skill, ai).run(instruction=text)
		except Exception as exc:
			return {'status': 'error', 'error': str(exc), 'skill': skill}
		if isinstance(result, dict):
			result.setdefault('skill', skill)
			result.setdefault('status', 'success')
			return result
		return {'skill': skill, 'status': 'success', 'result': result}
