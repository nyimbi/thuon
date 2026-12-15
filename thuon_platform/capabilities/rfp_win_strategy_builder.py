# capabilities/rfp_win_strategy_builder.py
"""
Atomic capability: build win strategy, themes, and solution outline for an RFP.
"""

import json
import re

from core.ai_engine import AIModel
from core.capability_support import string_list
from core.output_validator import validated_llm_call


def _normalise_themes(raw, warnings: list[str], label: str = 'win theme') -> list[dict]:
	out: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'theme': item}
		if not isinstance(item, dict):
			warnings.append(f'{label} dropped: not an object')
			continue
		name = str(item.get('theme') or '').strip()
		if not name:
			warnings.append(f'{label} dropped: no theme name')
			continue
		out.append({
			'theme': name,
			'headline': str(item.get('headline') or ''),
			'proof_points': string_list(item.get('proof_points')),
			'ghosting_angle': str(item.get('ghosting_angle') or ''),
			'evaluation_criteria_addressed': string_list(item.get('evaluation_criteria_addressed')),
		})
	return out

_STOPWORDS = {
	'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from', 'in',
	'is', 'it', 'of', 'on', 'or', 'our', 'that', 'the', 'their', 'this',
	'to', 'we', 'with', 'will',
}


def _words(text: str) -> set[str]:
	return set(re.findall(r'[a-z]+', str(text).lower())) - _STOPWORDS


def _historical_score(theme_text: str, historical: list[str]) -> int:
	"""How strongly a generated theme echoes themes that have won before."""
	text = str(theme_text).lower()
	words = _words(text)
	score = 0
	for theme in historical:
		theme_l = theme.lower()
		if theme_l and theme_l in text:
			score += 2
		elif len(words & _words(theme)) >= 2:
			score += 1
	return score


class RFPWinStrategyBuilder:
	def __init__(self, ai_engine: AIModel, feedback_store=None):
		self.ai_engine = ai_engine
		self._feedback = feedback_store

	def _get_feedback(self):
		if self._feedback is None:
			try:
				from core.feedback_store import get_feedback_store
				self._feedback = get_feedback_store()
			except Exception:
				self._feedback = None
		return self._feedback

	def _historical_themes(self, naics: str, warnings: list[str] | None = None) -> list[str]:
		store = self._get_feedback()
		if store is None:
			return []
		try:
			return store.best_win_themes(naics=naics, min_win_rate=0.5, limit=8)
		except Exception as exc:
			if warnings is not None:
				warnings.append(f'win-theme history unavailable: {exc}')
			return []

	def build_strategy(
		self,
		evaluation_criteria: list | str = '',
		customer_research: str = '',
		competitor_analysis: str = '',
		company_context: str = '',
		rfp_title: str = '',
		naics: str = '',
	) -> dict:
		"""
		Synthesize customer research and competitor intel into win themes.

		Themes that historically correlate with wins are injected into the
		prompt and weighted up in the returned ordering.

		Returns:
			{win_themes, solution_outline, executive_summary_blueprint,
			 discriminators, pricing_strategy_hint,
			 historical_win_themes_considered}
		"""
		warnings: list[str] = []
		if not isinstance(evaluation_criteria, (list, str)):
			raise ValueError('evaluation_criteria must be a list or string')
		if (
			not str(evaluation_criteria).strip()
			and not str(customer_research or '').strip()
			and not str(company_context or '').strip()
			and not str(rfp_title or '').strip()
			and not str(naics or '').strip()
		):
			raise ValueError(
				'at least one of evaluation_criteria, customer_research, company_context, or rfp_title is required'
			)

		crit_text = json.dumps(evaluation_criteria) if isinstance(evaluation_criteria, list) else str(evaluation_criteria)
		historical = self._historical_themes(naics, warnings)
		history_text = (
			'\nHistorically winning themes from past bids '
			'(weight these up where they fit the criteria):\n'
			+ '\n'.join(f'- {t}' for t in historical) + '\n'
			if historical else ''
		)

		prompt = (
			f'You are a proposal strategist crafting the win strategy for "{rfp_title or "this RFP"}".\n\n'
			f'Evaluation criteria:\n{crit_text[:1500]}\n\n'
			f'Customer research:\n{str(customer_research)[:1500]}\n\n'
			f'Competitor landscape:\n{str(competitor_analysis)[:1000]}\n\n'
			f'Our company context:\n{str(company_context)[:1500]}\n'
			f'{history_text}\n'
			'Return ONLY a valid JSON object with:\n'
			'- win_themes (list): 3-5 items, each with:\n'
			'  - theme (str): short name\n'
			'  - headline (str): one punchy sentence stating the benefit\n'
			'  - proof_points (list of str): 2-3 evidence items from past performance\n'
			'  - ghosting_angle (str): how this implicitly counters a competitor weakness\n'
			'  - evaluation_criteria_addressed (list of str): which criteria this supports\n'
			'- solution_outline (object): {approach_summary, key_phases, staffing_strategy, '
			'risk_mitigation_highlights}\n'
			'- executive_summary_blueprint (str): 3-4 sentence outline for the exec summary\n'
			'- discriminators (list of str): top 3 things that make us uniquely qualified\n'
			'- pricing_strategy_hint (str): how to position price given the competitive landscape'
		)

		result = validated_llm_call(
			self.ai_engine, prompt,
			required_keys=['win_themes'],
			optional_keys=['solution_outline', 'executive_summary_blueprint',
						   'discriminators', 'pricing_strategy_hint'],
		)
		if result.get('status') == 'parse_failed':
			result.update({
				'win_themes': [], 'solution_outline': {},
				'executive_summary_blueprint': result.get('result', '')[:400],
				'discriminators': [], 'pricing_strategy_hint': '',
				'status': 'degraded',
			})
			warnings.append('win strategy could not be parsed as JSON')
		else:
			result['status'] = 'success'
		result['historical_win_themes_considered'] = historical
		themes = _normalise_themes(result.get('win_themes'), warnings)
		if historical and themes:
			# Stable sort: only themes with historical support move up.
			themes = sorted(
				themes,
				key=lambda item: -_historical_score(
					' '.join(str(item.get(k, '')) for k in ('theme', 'headline')),
					historical,
				),
			)
		result['win_themes'] = themes
		result['discriminators'] = string_list(result.get('discriminators'))
		result['warnings'] = warnings
		return result


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'rfp_win_strategy_builder': {'description': 'Build win themes, solution outline, and discriminators from research and '
	                'criteria.',
	 'method': 'build_strategy',
	 'params': [{'name': 'evaluation_criteria', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'customer_research', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'competitor_analysis', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'company_context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'rfp_title', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'naics', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.rfp_win_strategy_builder',
	 'class': 'RFPWinStrategyBuilder',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
