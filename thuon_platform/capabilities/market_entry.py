# capabilities/market_entry.py
"""
Market-entry strategy assessment grounded in a named framework from the
strategy catalog (Ansoff, CAGE distance, Blue Ocean, coopetition,
diversification typology, ...). Entry modes are scored deterministically:
attractiveness is clamped and the recommendation is derived from the scores.
"""

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from capabilities._strategy_catalog import framework_context, resolve_framework

_DEFAULT_FRAMEWORK = 'ansoff'


def _normalise_options(raw, warnings: list[str]) -> list[dict]:
	options: list[dict] = []
	seen: set[str] = set()
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'mode': item}
		if not isinstance(item, dict):
			continue
		mode = str(item.get('mode') or item.get('entry_mode') or '').strip()
		if not mode:
			warnings.append('entry option dropped: no mode')
			continue
		if mode.lower() in seen:
			warnings.append(f'duplicate entry mode {mode!r} dropped')
			continue
		seen.add(mode.lower())
		options.append({
			'mode': mode,
			'attractiveness': clamp(item.get('attractiveness'), 1, 5, default=3),
			'risk': clamp(item.get('risk'), 1, 5, default=3),
			'requirements': string_list(item.get('requirements')),
			'rationale': str(item.get('rationale') or ''),
		})
	return sorted(options, key=lambda o: (-o['attractiveness'], o['risk']))


class MarketEntryAnalyst:
	def __init__(self, ai_engine: AIModel, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def assess(
		self,
		target_market: str,
		company_context: str,
		framework: str = _DEFAULT_FRAMEWORK,
		current_markets: str = '',
	) -> dict:
		require_text(target_market=target_market, company_context=company_context)
		warnings: list[str] = []
		entry = resolve_framework(framework, _DEFAULT_FRAMEWORK, warnings)

		context = ''
		if self.search_engine is not None:
			try:
				results = self.search_engine.search(
					f'{target_market} market entry strategy barriers competition', num_results=4,
				)
				context = '\n'.join(
					f"- {r.get('title', '')}: {r.get('body', '')[:250]}" for r in results
				)
			except Exception as exc:
				warnings.append(f'search unavailable: {exc}')

		prompt = (
			f'You are a market-entry strategist applying the '
			f'{entry.get("name", "Ansoff Matrix")} framework rigorously.\n\n'
			f'{framework_context(entry)}\n\n'
			f'Target market: {target_market}\n'
			f'Company context:\n{company_context[:2500]}\n'
			f'Current markets: {current_markets or "domestic only"}\n'
			+ (f'\nMarket context:\n{context}\n' if context else '')
			+ '\nReturn JSON with keys: summary, entry_options (list with: mode, '
			'attractiveness (1-5), risk (1-5), requirements (list), rationale), '
			'barriers (list), phased_plan (list of {phase, actions, timeframe}), '
			'kill_criteria (list).'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['entry_options'],
			optional_keys=['summary', 'barriers', 'phased_plan', 'kill_criteria'],
		)
		warnings += list(result.get('warnings') or [])
		options = _normalise_options(result.get('entry_options'), warnings)

		phases = []
		for item in result.get('phased_plan') if isinstance(result.get('phased_plan'), list) else []:
			if isinstance(item, str):
				item = {'phase': item}
			if not isinstance(item, dict):
				continue
			name = str(item.get('phase') or '').strip()
			if not name:
				continue
			phases.append({
				'phase': name,
				'actions': string_list(item.get('actions')),
				'timeframe': str(item.get('timeframe') or ''),
			})

		out: dict = {
			'framework': entry.get('id', _DEFAULT_FRAMEWORK),
			'framework_name': entry.get('name', ''),
			'target_market': target_market,
			'summary': str(result.get('summary') or ''),
			'entry_options': options,
			'recommended_entry': options[0]['mode'] if options else '',
			'barriers': string_list(result.get('barriers')),
			'phased_plan': phases,
			'kill_criteria': string_list(result.get('kill_criteria')),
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
	'market_entry': {'description': 'Market-entry assessment grounded in a named framework from the strategy catalog '
	                '(Ansoff, CAGE distance, Blue Ocean, coopetition, diversification). Entry modes '
	                'scored and ranked.',
	 'method': 'assess',
	 'params': [{'name': 'target_market',
	             'type': 'str',
	             'required': True,
	             'description': 'Market/geography/segment to enter'},
	            {'name': 'company_context',
	             'type': 'str',
	             'required': True,
	             'description': 'Company capabilities and current position'},
	            {'name': 'framework',
	             'type': 'str',
	             'required': False,
	             'default': 'ansoff',
	             'description': 'Catalog framework id or short name'},
	            {'name': 'current_markets',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Markets already served'}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.market_entry',
	 'class': 'MarketEntryAnalyst',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
