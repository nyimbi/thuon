# capabilities/sustainability_impact_simulator.py

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call

_SEVERITIES = ('low', 'medium', 'high', 'critical')


def _normalise_impact(raw, categories: list[str], warnings: list[str]) -> dict:
	raw = raw if isinstance(raw, dict) else {}
	out: dict = {}
	for category in categories:
		item = raw.get(category)
		if item is None:
			warnings.append(f'impact category {category!r} was requested but not assessed')
			out[category] = {
				'estimated_value': None, 'unit': '', 'severity': 'medium',
				'comparison_to_industry_average': '', 'reduction_potential': '',
			}
			continue
		item = item if isinstance(item, dict) else {'estimated_value': item}
		severity = str(item.get('severity') or 'medium').lower()
		if severity not in _SEVERITIES:
			warnings.append(f'{category}: unknown severity {severity!r} replaced with medium')
			severity = 'medium'
		try:
			value = float(item.get('estimated_value')) if item.get('estimated_value') is not None else None
		except (TypeError, ValueError):
			value = None
			warnings.append(f'{category}: non-numeric estimated_value dropped')
		out[category] = {
			'estimated_value': value,
			'unit': str(item.get('unit') or ''),
			'severity': severity,
			'comparison_to_industry_average': str(item.get('comparison_to_industry_average') or ''),
			'reduction_potential': str(item.get('reduction_potential') or ''),
		}
	for extra in raw:
		if extra not in out:
			out[str(extra)] = raw[extra]
	return out


class SustainabilityImpactSimulator:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def simulate_environmental_impact(self, product_lifecycle_description: str, impact_categories: list = ['carbon_footprint', 'water_usage', 'waste_generation', 'resource_depletion']) -> dict:
		require_text(product_lifecycle_description=product_lifecycle_description)
		categories = string_list(impact_categories) or ['carbon_footprint']
		categories_str = ', '.join(categories)

		prompt = (
			f"You are a sustainability analyst. Simulate the environmental impact of a product lifecycle.\n\n"
			f"Product Lifecycle: {product_lifecycle_description}\n"
			f"Impact Categories: {categories_str}\n\n"
			f"Return JSON with keys: product_summary, impact_assessment (object per category with: "
			f"estimated_value, unit, severity (low/medium/high/critical), comparison_to_industry_average, "
			f"reduction_potential), overall_sustainability_score (1-100), lifecycle_hotspots (list), "
			f"improvement_opportunities (list with: action, estimated_reduction_percent, implementation_cost), "
			f"regulatory_compliance (list of relevant standards), certification_eligibility (list), "
			f"net_zero_pathway."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['impact_assessment'],
			optional_keys=['improvement_opportunities', 'regulatory_compliance',
			               'certification_eligibility', 'lifecycle_hotspots'],
		)
		warnings = list(result.get('warnings') or [])

		opportunities = []
		for item in result.get('improvement_opportunities') if isinstance(result.get('improvement_opportunities'), list) else []:
			if not isinstance(item, dict):
				continue
			action = str(item.get('action') or '').strip()
			if not action:
				continue
			opportunities.append({
				'action': action,
				'estimated_reduction_percent': clamp(item.get('estimated_reduction_percent'), 0, 100, default=0),
				'implementation_cost': str(item.get('implementation_cost') or ''),
			})

		out: dict = {
			'product_summary': str(result.get('product_summary') or ''),
			'impact_categories': categories,
			'impact_assessment': _normalise_impact(result.get('impact_assessment'), categories, warnings),
			'overall_sustainability_score': clamp(result.get('overall_sustainability_score'), 1, 100, default=50),
			'lifecycle_hotspots': string_list(result.get('lifecycle_hotspots')),
			'improvement_opportunities': opportunities,
			'regulatory_compliance': string_list(result.get('regulatory_compliance')),
			'certification_eligibility': string_list(result.get('certification_eligibility')),
			'net_zero_pathway': result.get('net_zero_pathway') or '',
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
	'sustainability_impact_simulator': {'description': 'Simulates environmental impact and generates sustainability roadmaps.',
	 'method': 'simulate_environmental_impact',
	 'params': [{'name': 'product_lifecycle_description', 'type': 'str', 'required': True},
	            {'name': 'impact_categories',
	             'type': 'list',
	             'required': False,
	             'default': ['carbon_footprint',
	                         'water_usage',
	                         'waste_generation',
	                         'resource_depletion']}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.sustainability_impact_simulator',
	 'class': 'SustainabilityImpactSimulator',
	 'category': 'analytics',
	 'builder': False,
	 'effects': 'write'},
}
