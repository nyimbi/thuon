# capabilities/cultural_transformation_designer.py

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call


class CulturalTransformationDesigner:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def design_cultural_transformation_plan(self, current_culture_description: str, desired_culture_description: str, change_objectives: list = ['improved_collaboration', 'increased_innovation', 'enhanced_customer_centricity']) -> dict:
		require_text(
			current_culture_description=current_culture_description,
			desired_culture_description=desired_culture_description,
		)
		objectives = string_list(change_objectives) or ['improved_collaboration']
		objectives_str = ', '.join(objectives)

		prompt = (
			f"You are an organizational change expert. Design a cultural transformation plan.\n\n"
			f"Current Culture: {current_culture_description}\n"
			f"Desired Culture: {desired_culture_description}\n"
			f"Change Objectives: {objectives_str}\n\n"
			f"Return JSON with keys: transformation_vision, gap_analysis (list of gaps between "
			f"current and desired), transformation_phases (list, each with: phase_name, duration, "
			f"key_initiatives (list), success_metrics (list), change_agents), leadership_actions "
			f"(list), employee_engagement_strategies (list), resistance_management (list), "
			f"measurement_framework (list of KPIs), timeline_months, estimated_roi, risks (list)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['transformation_phases'],
			optional_keys=['leadership_actions', 'measurement_framework', 'risks', 'gap_analysis'],
		)

		phases: list[dict] = []
		for i, phase in enumerate(result.get('transformation_phases') if isinstance(result.get('transformation_phases'), list) else []):
			if not isinstance(phase, dict):
				continue
			phases.append({
				'phase_name': str(phase.get('phase_name') or f'Phase {i + 1}'),
				'duration': str(phase.get('duration') or ''),
				'key_initiatives': string_list(phase.get('key_initiatives')),
				'success_metrics': string_list(phase.get('success_metrics')),
				'change_agents': string_list(phase.get('change_agents')),
			})

		out: dict = {
			'transformation_vision': str(result.get('transformation_vision') or ''),
			'change_objectives': objectives,
			'gap_analysis': string_list(result.get('gap_analysis')),
			'transformation_phases': phases,
			'leadership_actions': string_list(result.get('leadership_actions')),
			'employee_engagement_strategies': string_list(result.get('employee_engagement_strategies')),
			'resistance_management': string_list(result.get('resistance_management')),
			'measurement_framework': string_list(result.get('measurement_framework')),
			'timeline_months': int(clamp(result.get('timeline_months'), 1, 60, default=12)),
			'estimated_roi': result.get('estimated_roi') or '',
			'risks': string_list(result.get('risks')),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': list(result.get('warnings') or []),
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'cultural_transformation_designer': {'description': 'Designs organizational culture transformation plans with KPIs and phases.',
	 'method': 'design_cultural_transformation_plan',
	 'params': [{'name': 'current_culture_description', 'type': 'str', 'required': True},
	            {'name': 'desired_culture_description', 'type': 'str', 'required': True},
	            {'name': 'change_objectives',
	             'type': 'list',
	             'required': False,
	             'default': ['improved_collaboration', 'increased_innovation']}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.cultural_transformation_designer',
	 'class': 'CulturalTransformationDesigner',
	 'category': 'hr',
	 'builder': False,
	 'effects': 'write'},
}
