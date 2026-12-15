# capabilities/skill_tree.py
"""Skill tree over the SkillRegistry: skills grouped by category into
a navigable tree, plus learning paths (related skills worth doing
next toward a goal skill). Design adapted from PersonalOS
skill_tree_service — clean-room, deterministic over manifests.
"""

from core.capability_support import require_text


class SkillTreeCap:
	def __init__(self, registry=None):
		self._registry = registry

	def _manifests(self):
		if self._registry is not None:
			return self._registry.all()
		from core.skill_registry import SkillRegistry

		return SkillRegistry.get_instance().all()

	def tree(self) -> dict:
		"""Category → skills tree with counts."""
		groups: dict[str, list[dict]] = {}
		for m in self._manifests():
			groups.setdefault(str(m.category or 'general'), []).append({
				'name': m.name, 'description': str(m.description or '')[:200],
				'model_tier': m.model_tier, 'source': m.source,
				'keywords': list(m.keywords or []),
			})
		for skills in groups.values():
			skills.sort(key=lambda s: s['name'])
		return {'status': 'success', 'total': sum(len(v) for v in groups.values()),
				'categories': {k: groups[k] for k in sorted(groups)}}

	def learning_path(self, goal_skill: str = '') -> dict:
		"""Related skills toward a goal: same-category skills first, then
		keyword-overlap neighbours, ordered by tier then name."""
		require_text(goal_skill=goal_skill)
		manifests = self._manifests()
		goal = next((m for m in manifests if m.name.lower() == str(goal_skill).lower()), None)
		if goal is None:
			return {'status': 'error', 'error': f'unknown skill: {goal_skill}'}
		goal_kw = {str(k).lower() for k in (goal.keywords or [])}
		related: list[dict] = []
		for m in manifests:
			if m.name == goal.name:
				continue
			overlap = len(goal_kw & {str(k).lower() for k in (m.keywords or [])})
			same_cat = str(m.category or '') == str(goal.category or '')
			if same_cat or overlap:
				related.append({'name': m.name, 'category': m.category,
								'model_tier': m.model_tier, 'keyword_overlap': overlap,
								'same_category': same_cat})
		tier_rank = {'fast': 0, 'standard': 1, 'frontier': 2}
		related.sort(key=lambda r: (tier_rank.get(str(r['model_tier']), 1),
									-r['keyword_overlap'], r['name']))
		return {'status': 'success', 'goal': goal.name, 'path': related}


CAPABILITIES: dict[str, dict] = {
	'skill_tree': {
		'description': 'Skill tree over the registry: skills grouped by category with counts, and learning paths (related skills toward a goal skill).',
		'method': 'tree',
		'params': [],
		'deps': [],
		'module': 'capabilities.skill_tree',
		'class': 'SkillTreeCap',
		'category': 'other',
		'builder': True,
		'effects': 'read',
	},
}
