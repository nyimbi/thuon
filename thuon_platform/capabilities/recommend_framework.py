# capabilities/recommend_framework.py
"""Recommend the right strategic framework for a decision, and run
deterministic frameworks (BCG/Porter/Ansoff/VRIO/SWOT/weighted
matrices) from typed inputs. Narrative frameworks need the big
decision workflow (docs/plans/strategic-thinking-core.md).
"""

import json

from core.capability_support import clamp, require_text
from core.strategy_engine import recommend_frameworks, run_framework


class RecommendFrameworkCap:
	def recommend(self, context: str = '', decision_type: str = '',
				  reversibility: str = 'reversible', limit: str = '5') -> dict:
		require_text(context=context)
		lim = int(clamp(limit, 1, 20, default=5))
		results = recommend_frameworks(context_text=context,
										   decision_type=decision_type,
										   reversibility=reversibility, limit=lim)
		return {'status': 'success', 'count': len(results), 'frameworks': results}

	def run(self, framework: str = '', subject: str = '', inputs: str = '') -> dict:
		"""Run a deterministic framework. inputs = JSON object string,
		e.g. BCG: {"units":[{"name":"X","market_growth_pct":15,"relative_share":1.4}]};
		Porter: {"forces":{"competitive_rivalry":4,...}} (1-5 each)."""
		require_text(framework=framework)
		parsed: dict = {}
		if str(inputs or '').strip():
			try:
				parsed = json.loads(inputs)
			except (TypeError, ValueError) as exc:
				return {'status': 'error', 'error': f'inputs must be a JSON object: {exc}'}
			if not isinstance(parsed, dict):
				return {'status': 'error', 'error': 'inputs must be a JSON object'}
		out = run_framework(framework, subject=subject, inputs=parsed)
		return out


CAPABILITIES: dict[str, dict] = {
	'recommend_framework': {
		'description': 'Recommend strategic frameworks for a decision (deterministic scoring over the 110-framework catalog triggers/tags/archetypes), and run deterministic frameworks (BCG, Porter Five Forces, Ansoff, VRIO, SWOT, EFE/IFE/GE weighted matrices) from typed JSON inputs.',
		'method': 'recommend',
		'params': [
			{'name': 'context', 'type': 'str', 'required': True, 'default': '',
			 'description': 'The decision in your own words'},
			{'name': 'decision_type', 'type': 'str', 'required': False, 'default': '',
			 'description': 'market_entry|portfolio|competitive|execution|innovation|people|foresight|resources|governance|goals'},
			{'name': 'reversibility', 'type': 'str', 'required': False, 'default': 'reversible',
			 'description': 'reversible (default) or irreversible (favours foresight/risk lenses)'},
			{'name': 'limit', 'type': 'str', 'required': False, 'default': '5',
			 'description': 'Max recommendations to return'},
		],
		'deps': [],
		'module': 'capabilities.recommend_framework',
		'class': 'RecommendFrameworkCap',
		'category': 'analytics',
		'builder': True,
		'effects': 'read',
	},
}
