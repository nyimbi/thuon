# capabilities/crisis_simulation_response_architect.py

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call

_SEVERITIES = ('low', 'medium', 'high', 'critical')


class CrisisSimulationResponseArchitect:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def simulate_crisis_scenario(self, crisis_type: str, organization_profile: str, external_factors: list = ['economic_downturn', 'natural_disaster', 'reputational_damage']) -> dict:
		require_text(crisis_type=crisis_type, organization_profile=organization_profile)
		factors = string_list(external_factors) or ['economic_downturn']
		factors_str = ', '.join(factors)

		prompt = (
			f"You are a crisis management expert. Simulate a {crisis_type} crisis scenario and develop a response plan.\n\n"
			f"Organization Profile: {organization_profile}\n"
			f"External Factors: {factors_str}\n\n"
			f"Return JSON with keys: scenario_description, impact_assessment (object with: financial_impact, "
			f"operational_impact, reputational_impact, severity_level (low/medium/high/critical)), "
			f"response_phases (list, each with: phase, timeframe, actions (list), responsible_parties), "
			f"communication_plan, resource_requirements (list), recovery_timeline, lessons_learned (list), "
			f"prevention_measures (list)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['response_phases'],
			optional_keys=['impact_assessment', 'communication_plan', 'resource_requirements',
			               'lessons_learned', 'prevention_measures'],
		)
		warnings = list(result.get('warnings') or [])

		impact = result.get('impact_assessment') if isinstance(result.get('impact_assessment'), dict) else {}
		severity = str(impact.get('severity_level') or 'medium').lower()
		if severity not in _SEVERITIES:
			warnings.append(f'unknown severity_level {severity!r} replaced with medium')
			severity = 'medium'

		phases: list[dict] = []
		for i, phase in enumerate(result.get('response_phases') if isinstance(result.get('response_phases'), list) else []):
			if not isinstance(phase, dict):
				continue
			phases.append({
				'phase': str(phase.get('phase') or f'Phase {i + 1}'),
				'timeframe': str(phase.get('timeframe') or ''),
				'actions': string_list(phase.get('actions')),
				'responsible_parties': string_list(phase.get('responsible_parties')),
			})

		out: dict = {
			'crisis_type': crisis_type,
			'external_factors': factors,
			'scenario_description': str(result.get('scenario_description') or ''),
			'impact_assessment': {**impact, 'severity_level': severity},
			'response_phases': phases,
			'immediate_actions': phases[0]['actions'] if phases else [],
			'communication_plan': result.get('communication_plan') or '',
			'resource_requirements': string_list(result.get('resource_requirements')),
			'recovery_timeline': result.get('recovery_timeline') or '',
			'lessons_learned': string_list(result.get('lessons_learned')),
			'prevention_measures': string_list(result.get('prevention_measures')),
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
	'crisis_simulation_response_architect': {'description': 'Simulates crisis scenarios and builds response playbooks.',
	 'method': 'simulate_crisis_scenario',
	 'params': [{'name': 'crisis_type', 'type': 'str', 'required': True},
	            {'name': 'organization_profile', 'type': 'str', 'required': True},
	            {'name': 'external_factors',
	             'type': 'list',
	             'required': False,
	             'default': ['economic_downturn', 'natural_disaster', 'reputational_damage']}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.crisis_simulation_response_architect',
	 'class': 'CrisisSimulationResponseArchitect',
	 'category': 'risk',
	 'builder': False,
	 'effects': 'write'},
}
