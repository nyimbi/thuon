# capabilities/supply_chain_resilience_planner.py

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, structured_call
from core.search_engine import SearchEngine

_LEVELS = ('low', 'medium', 'high')


def _level(value) -> str:
	level = str(value or 'medium').lower()
	return level if level in _LEVELS else 'medium'


def _normalise_risk_assessment(raw) -> tuple[list[dict], list[str]]:
	risks: list[dict] = []
	warnings: list[str] = []
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		factor = str(item.get('risk_factor') or '').strip()
		if not factor:
			warnings.append('dropped risk entry without a risk_factor')
			continue
		signals = item.get('current_signals')
		mitigations = item.get('mitigation_strategies')
		risks.append({
			**item,
			'risk_factor': factor,
			'likelihood': _level(item.get('likelihood')),
			'impact': _level(item.get('impact')),
			'risk_score': clamp(item.get('risk_score'), 1, 10, default=5),
			'description': str(item.get('description') or ''),
			'current_signals': [str(s) for s in signals] if isinstance(signals, list) else [],
			'mitigation_strategies': [str(s) for s in mitigations] if isinstance(mitigations, list) else [],
		})
	return risks, warnings


class SupplyChainResiliencePlanner:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	_DISRUPTION_QUERIES = [
		'supply chain disruption latest news',
		'port congestion shipping delays current',
		'geopolitical trade disruption tariffs sanctions current',
	]

	def assess_supply_chain_risks(
		self,
		supply_chain_description: str,
		risk_factors: list = ['geopolitical_instability', 'natural_disasters', 'supplier_financial_health'],
	) -> dict:
		require_text(supply_chain_description=supply_chain_description)
		if not isinstance(risk_factors, list) or not risk_factors:
			risk_factors = ['geopolitical_instability']
		warnings: list[str] = []

		# Best-practice mitigation context
		risk_context = ''
		try:
			risk_query = f"supply chain risk {' '.join(str(r) for r in risk_factors[:2])} mitigation strategies"
			risk_results = self.search_engine.search(risk_query, num_results=4)
			risk_context = '\n'.join(f"- {r.get('body', '')[:250]}" for r in risk_results)
		except Exception as exc:
			warnings.append(f'mitigation search unavailable: {exc}')

		# Live disruption signals
		live_signals: list[str] = []
		for query in self._DISRUPTION_QUERIES:
			try:
				for r in self.search_engine.search(query, num_results=2):
					headline = r.get('title', '') or r.get('body', '')[:80]
					if headline:
						live_signals.append(headline)
			except Exception as exc:
				warnings.append(f'disruption search failed: {exc}')

		live_context = ''
		if live_signals:
			live_context = '\n\nLive disruption signals (current events):\n' + '\n'.join(
				f'- {s}' for s in live_signals[:8]
			)

		risk_factors_str = ', '.join(str(r) for r in risk_factors)
		prompt = (
			f'You are a supply chain resilience expert. Assess risks for the following supply chain.\n\n'
			f'Supply Chain: {supply_chain_description}\nRisk Factors: {risk_factors_str}\n\n'
			f'Industry context:\n{risk_context}{live_context}\n\n'
			f'Return JSON with keys: supply_chain_summary, risk_assessment (list, each with: '
			f'risk_factor, likelihood (low/medium/high), impact (low/medium/high), risk_score (1-10), '
			f'description, current_signals (list), mitigation_strategies (list)), '
			f'overall_resilience_score (1-10), critical_vulnerabilities (list), '
			f'recommended_actions (list with priority), diversification_opportunities (list), '
			f'monitoring_indicators (list), live_disruptions_detected (list).'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['risk_assessment'],
			optional_keys=['critical_vulnerabilities', 'recommended_actions',
			               'diversification_opportunities', 'monitoring_indicators'],
		)

		risks, risk_warnings = _normalise_risk_assessment(result.get('risk_assessment'))
		warnings += risk_warnings + list(result.get('warnings') or [])

		plan: dict = {
			'supply_chain_summary':         str(result.get('supply_chain_summary') or ''),
			'risk_assessment':              risks,
			'overall_resilience_score':     clamp(result.get('overall_resilience_score'), 1, 10, default=5),
			'critical_vulnerabilities':     result.get('critical_vulnerabilities') or [],
			'recommended_actions':          result.get('recommended_actions') or [],
			'diversification_opportunities': result.get('diversification_opportunities') or [],
			'monitoring_indicators':        result.get('monitoring_indicators') or [],
			'live_disruptions_detected':    result.get('live_disruptions_detected') or [],
			'live_signals_checked':         len(live_signals),
			'risk_factors':                 risk_factors,
			'status':                       'success' if result.get('status') == 'success' else 'degraded',
			'warnings':                     warnings,
		}
		if result.get('status') == 'degraded':
			plan['raw_response'] = result.get('raw_response', '')
		return plan


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'supply_chain_resilience_planner': {'description': 'Assesses supply chain risks and builds resilience strategies.',
	 'method': 'assess_supply_chain_risks',
	 'params': [{'name': 'supply_chain_description', 'type': 'str', 'required': True},
	            {'name': 'risk_factors',
	             'type': 'list',
	             'required': False,
	             'default': ['geopolitical',
	                         'supplier_concentration',
	                         'logistics',
	                         'demand_volatility']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.supply_chain_resilience_planner',
	 'class': 'SupplyChainResiliencePlanner',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
