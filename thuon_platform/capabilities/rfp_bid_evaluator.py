# capabilities/rfp_bid_evaluator.py
"""
Atomic capability: evaluate bid/no-bid decision for an RFP.
Scores against bid criteria from company KB.
"""

import json

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list
from core.output_validator import validated_llm_call

_RECOMMENDATIONS = ('go', 'no_bid', 'conditional_go')
_SEVERITIES = ('high', 'medium', 'low')
_BREAKDOWN_KEYS = (
	'strategic_fit', 'relationship', 'win_probability_raw',
	'resource_fit', 'margin_potential', 'competition_level',
)


def _normalise_breakdown(raw, warnings: list[str]) -> dict:
	raw = raw if isinstance(raw, dict) else {}
	out = {}
	for key in _BREAKDOWN_KEYS:
		if key in raw:
			out[key] = clamp(raw.get(key), 1, 5, default=1)
		else:
			warnings.append(f'scoring_breakdown is missing {key!r}')
	return out


class RFPBidEvaluator:
	def __init__(self, ai_engine: AIModel, feedback_store=None):
		self.ai_engine = ai_engine
		self._feedback = feedback_store

	def _get_historical_context(self, naics: str, issuer: str, warnings: list[str] | None = None) -> str:
		"""
		Return a brief historical-performance block drawn from FeedbackStore.
		Returns empty string gracefully when no store or no data is available;
		failures are recorded in *warnings* when provided.
		"""
		if self._feedback is None:
			return ''
		try:
			rate = self._feedback.win_rate(naics=naics, issuer=issuer)
			themes = self._feedback.best_win_themes(naics=naics)
			if rate is None and not themes:
				return ''
			lines = ['Historical performance context:']
			if rate is not None:
				lines.append(
					f'  Win rate for NAICS {naics!r} / issuer {issuer!r}: '
					f'{rate["win_pct"]}% over {rate["sample_size"]} decided bids.'
				)
			if themes:
				lines.append(f'  Top win themes: {", ".join(themes[:5])}.')
			return '\n'.join(lines)
		except Exception as exc:
			if warnings is not None:
				warnings.append(f'historical context unavailable: {exc}')
			return ''

	def evaluate(
		self,
		scope_summary: str,
		requirements: list | str = '',
		evaluation_criteria: list | str = '',
		budget: str = 'Not disclosed',
		company_context: str = '',
		naics: str = '',
		issuer: str = '',
	) -> dict:
		"""
		Score this RFP against bid criteria and return a go/no-go recommendation.

		Returns:
			{bid_score, bid_recommendation, disqualifiers, risks,
			 rationale, estimated_win_probability, scoring_breakdown}
		"""
		require_text(scope_summary=scope_summary)
		warnings: list[str] = []
		reqs_text  = json.dumps(requirements) if isinstance(requirements, list) else str(requirements)
		crit_text  = json.dumps(evaluation_criteria) if isinstance(evaluation_criteria, list) else str(evaluation_criteria)

		historical = self._get_historical_context(naics, issuer, warnings)
		historical_block = f'\n{historical}\n' if historical else ''

		prompt = (
			'You are a business development strategist evaluating whether to bid on an RFP.\n\n'
			f'Company context:\n{company_context or "[No company context provided]"}\n'
			f'{historical_block}\n'
			f'Scope summary:\n{scope_summary}\n\n'
			f'Budget: {budget}\n\n'
			f'Evaluation criteria:\n{crit_text[:2000]}\n\n'
			f'Key requirements:\n{reqs_text[:2000]}\n\n'
			'Score this opportunity and return ONLY a valid JSON object with:\n'
			'- bid_score (int 0-100): overall attractiveness score\n'
			'- bid_recommendation (str): "go" | "no_bid" | "conditional_go"\n'
			'- disqualifiers (list of str): hard reasons to no-bid if any\n'
			'- risks (list of objects): each with {risk, severity: high|medium|low, mitigation}\n'
			'- rationale (str): 2-3 sentences explaining the recommendation\n'
			'- estimated_win_probability (int 0-100): estimated win %\n'
			'- scoring_breakdown (object): {strategic_fit, relationship, win_probability_raw, '
			'resource_fit, margin_potential, competition_level} each 1-5'
		)

		result = validated_llm_call(
			self.ai_engine, prompt,
			required_keys=['bid_score', 'bid_recommendation', 'rationale'],
			optional_keys=['disqualifiers', 'risks', 'estimated_win_probability', 'scoring_breakdown'],
		)
		if result.get('status') == 'parse_failed':
			# Never invent a score: a fabricated 50/conditional_go would
			# silently drive a bid decision. Degrade honestly instead.
			return {
				'bid_score': None,
				'bid_recommendation': 'review',
				'disqualifiers': [],
				'risks': [],
				'estimated_win_probability': None,
				'scoring_breakdown': {},
				'rationale': 'Bid evaluation could not be parsed; review manually.',
				'raw_response': str(result.get('result', ''))[:4000],
				'status': 'degraded',
				'warnings': warnings + ['bid evaluation could not be parsed as JSON'],
			}

		recommendation = str(result.get('bid_recommendation') or '').strip().lower()
		try:
			bid_score = int(round(float(result.get('bid_score'))))
		except (TypeError, ValueError):
			bid_score = 0
			warnings.append('non-numeric bid_score reset to 0')
		bid_score = int(clamp(bid_score, 0, 100, default=0))
		if recommendation not in _RECOMMENDATIONS:
			warnings.append(
				f'unknown bid_recommendation {recommendation!r} derived from the score'
			)
			recommendation = (
				'go' if bid_score >= 70
				else ('no_bid' if bid_score < 40 else 'conditional_go')
			)

		risks: list[dict] = []
		for item in result.get('risks') if isinstance(result.get('risks'), list) else []:
			if isinstance(item, str):
				item = {'risk': item}
			if not isinstance(item, dict):
				continue
			text = str(item.get('risk') or '').strip()
			if not text:
				continue
			severity = str(item.get('severity') or 'medium').lower()
			if severity not in _SEVERITIES:
				warnings.append(f'unknown risk severity {severity!r} replaced with medium')
				severity = 'medium'
			risks.append({
				'risk': text, 'severity': severity,
				'mitigation': str(item.get('mitigation') or ''),
			})

		result.update({
			'bid_score': bid_score,
			'bid_recommendation': recommendation,
			'disqualifiers': string_list(result.get('disqualifiers')),
			'risks': risks,
			'estimated_win_probability': (
				int(clamp(result.get('estimated_win_probability'), 0, 100, default=0))
				if result.get('estimated_win_probability') not in (None, '')
				else None
			),
			'scoring_breakdown': _normalise_breakdown(result.get('scoring_breakdown'), warnings),
			'rationale': str(result.get('rationale') or ''),
			'status': 'success',
			'warnings': warnings,
		})
		return result

	def record_outcome(
		self,
		rfp_id: str,
		title: str = '',
		issuer: str = '',
		naics: str = '',
		budget_est: float = 0.0,
		win_themes: list[str] | None = None,
		outcome: str = 'lost',
		notes: str = '',
	) -> str:
		"""
		Record the outcome of an RFP bid in FeedbackStore.

		Lazy-initialises self._feedback from the module-level singleton when
		no store was injected at construction time.  Returns the new record id.
		"""
		if self._feedback is None:
			from core.feedback_store import get_feedback_store
			self._feedback = get_feedback_store()
		return self._feedback.record_outcome(
			rfp_id=rfp_id,
			title=title,
			issuer=issuer,
			naics=naics,
			budget_est=budget_est,
			win_themes=win_themes or [],
			outcome=outcome,
			notes=notes,
		)


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'rfp_bid_evaluator': {'description': 'Score an RFP for bid/no-bid with win probability and risk assessment.',
	 'method': 'evaluate',
	 'params': [{'name': 'scope_summary', 'type': 'str', 'required': True},
	            {'name': 'requirements', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'evaluation_criteria', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'budget', 'type': 'str', 'required': False, 'default': 'Not disclosed'},
	            {'name': 'company_context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'naics', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'issuer', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.rfp_bid_evaluator',
	 'class': 'RFPBidEvaluator',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
