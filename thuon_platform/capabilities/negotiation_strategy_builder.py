# capabilities/negotiation_strategy_builder.py

from core.ai_engine import AIModel
from core.capability_support import require_list, require_text, string_list, structured_call
from core.search_engine import SearchEngine


def _concessions(value) -> list[dict]:
	out: list[dict] = []
	for item in value if isinstance(value, list) else []:
		if isinstance(item, str):
			item = {'concession': item}
		if not isinstance(item, dict):
			continue
		text = str(item.get('concession') or '').strip()
		if not text:
			continue
		out.append({
			'concession': text,
			'value_to_us': str(item.get('value_to_us') or ''),
			'value_to_them': str(item.get('value_to_them') or ''),
		})
	return out


def _objections(value) -> list[dict]:
	out: list[dict] = []
	for item in value if isinstance(value, list) else []:
		if isinstance(item, str):
			item = {'objection': item}
		if not isinstance(item, dict):
			continue
		text = str(item.get('objection') or '').strip()
		if not text:
			continue
		out.append({
			'objection': text,
			'counter_response': str(item.get('counter_response') or ''),
		})
	return out


class NegotiationStrategyBuilder:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine | None = None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def develop_negotiation_strategy(
		self,
		negotiation_context: str,
		desired_outcomes: list,
		counterparty_profile: str,
	) -> dict:
		require_text(negotiation_context=negotiation_context, counterparty_profile=counterparty_profile)
		require_list('desired_outcomes', desired_outcomes)
		outcomes = string_list(desired_outcomes)
		warnings: list[str] = []

		comparable_context = ''
		if self.search_engine:
			try:
				results = self.search_engine.search(
					f"negotiation strategy {negotiation_context[:60]} outcomes tactics case studies",
					num_results=4,
				)
				snippets = [f"- {r.get('title', '')}: {r.get('body', '')[:200]}" for r in results]
				if snippets:
					comparable_context = '\n\nComparable negotiation outcomes and research:\n' + '\n'.join(snippets)
			except Exception as exc:
				warnings.append(f'search unavailable: {exc}')

		outcomes_str = '\n'.join(f'- {o}' for o in outcomes)
		prompt = (
			f"You are a master negotiation strategist. Develop a comprehensive negotiation strategy.\n\n"
			f"Context: {negotiation_context}\n"
			f"Desired Outcomes:\n{outcomes_str}\n"
			f"Counterparty Profile: {counterparty_profile}"
			f"{comparable_context}\n\n"
			f"Return JSON with keys: strategy_summary, opening_position, target_position, "
			f"walk_away_point (BATNA), key_arguments (list), concessions_to_offer (list with: "
			f"concession, value_to_us, value_to_them), anticipated_objections (list with: "
			f"objection, counter_response), negotiation_tactics (list), red_lines "
			f"(non-negotiables list), psychological_insights (about counterparty), "
			f"comparable_outcomes (list), success_metrics (list)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['key_arguments'],
			optional_keys=['concessions_to_offer', 'anticipated_objections', 'red_lines',
			               'negotiation_tactics', 'success_metrics', 'comparable_outcomes'],
		)
		warnings += list(result.get('warnings') or [])

		out: dict = {
			'strategy_summary': str(result.get('strategy_summary') or ''),
			'opening_position': str(result.get('opening_position') or ''),
			'target_position': str(result.get('target_position') or ''),
			'walk_away_point': str(result.get('walk_away_point') or ''),
			'desired_outcomes': outcomes,
			'key_arguments': string_list(result.get('key_arguments')),
			'concessions_to_offer': _concessions(result.get('concessions_to_offer')),
			'anticipated_objections': _objections(result.get('anticipated_objections')),
			'negotiation_tactics': string_list(result.get('negotiation_tactics')),
			'red_lines': string_list(result.get('red_lines')),
			'psychological_insights': result.get('psychological_insights') or '',
			'comparable_outcomes': string_list(result.get('comparable_outcomes')),
			'success_metrics': string_list(result.get('success_metrics')),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'negotiation_strategy_builder': {'description': 'Develops BATNA-informed negotiation strategies with tactics and counterarguments.',
	 'method': 'develop_negotiation_strategy',
	 'params': [{'name': 'negotiation_context', 'type': 'str', 'required': True},
	            {'name': 'desired_outcomes', 'type': 'list', 'required': True},
	            {'name': 'counterparty_profile', 'type': 'str', 'required': True}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.negotiation_strategy_builder',
	 'class': 'NegotiationStrategyBuilder',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
