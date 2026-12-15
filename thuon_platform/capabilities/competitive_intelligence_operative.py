# capabilities/competitive_intelligence_operative.py

from core.ai_engine import AIModel
from core.capability_support import require_list, string_list, structured_call
from core.search_engine import SearchEngine


def _normalise_competitor(value) -> dict:
	if isinstance(value, dict):
		return value
	if value:
		return {'profile': str(value)}
	return {'profile': ''}


class CompetitiveIntelligenceOperative:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def analyze_competitor_landscape(self, competitors: list, areas_of_focus: list = ['market_share', 'product_strategy', 'financial_performance', 'marketing_tactics']) -> dict:
		require_list('competitors', competitors)
		comps = string_list(competitors)[:5]
		areas = string_list(areas_of_focus) or ['market_share']
		warnings: list[str] = []

		competitor_data: dict[str, str] = {}
		for competitor in comps:
			try:
				results = self.search_engine.search(
					f"{competitor} company analysis {' '.join(areas[:2])}", num_results=3,
				)
				competitor_data[competitor] = ' '.join(r.get('body', '')[:200] for r in results)
			except Exception as exc:
				warnings.append(f'search failed for {competitor}: {exc}')
				competitor_data[competitor] = ''

		context = '\n'.join(f"**{c}**: {d}" for c, d in competitor_data.items())
		prompt = (
			f"You are a competitive intelligence expert. Analyze the competitive landscape for these competitors: {comps}.\n\n"
			f"Focus areas: {areas}\n\n"
			f"Research context:\n{context}\n\n"
			f"Return JSON with keys: competitors (object mapping name to profile), "
			f"landscape_summary, market_dynamics, strategic_threats, opportunities, "
			f"recommendations (list), areas_analyzed."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['competitors'],
			optional_keys=['landscape_summary', 'market_dynamics', 'strategic_threats',
			               'opportunities', 'recommendations'],
		)
		warnings += list(result.get('warnings') or [])

		raw = result.get('competitors') if isinstance(result.get('competitors'), dict) else {}
		profiles = {}
		for competitor in comps:
			if competitor not in raw:
				warnings.append(f'competitor {competitor!r} was requested but not profiled')
			profiles[competitor] = _normalise_competitor(raw.get(competitor))
		for extra, value in raw.items():
			if extra not in profiles:
				profiles[str(extra)] = _normalise_competitor(value)

		out: dict = {
			'competitors': profiles,
			'areas_of_focus': areas,
			'landscape_summary': str(result.get('landscape_summary') or ''),
			'market_dynamics': result.get('market_dynamics') or '',
			'strategic_threats': string_list(result.get('strategic_threats')),
			'opportunities': string_list(result.get('opportunities')),
			'recommendations': string_list(result.get('recommendations')),
			'areas_analyzed': string_list(result.get('areas_analyzed')) or areas,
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
	'competitive_intelligence_operative': {'description': 'Analyzes competitor landscape with positioning and strategic insights.',
	 'method': 'analyze_competitor_landscape',
	 'params': [{'name': 'competitors', 'type': 'list', 'required': True},
	            {'name': 'areas_of_focus',
	             'type': 'list',
	             'required': False,
	             'default': ['market_share',
	                         'product_strategy',
	                         'financial_performance',
	                         'marketing_tactics']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.competitive_intelligence_operative',
	 'class': 'CompetitiveIntelligenceOperative',
	 'category': 'research',
	 'builder': False,
	 'effects': 'read'},
}
