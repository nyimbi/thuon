# capabilities/intellectual_property_strategist.py

from core.ai_engine import AIModel
from core.capability_support import require_list, string_list, structured_call
from core.search_engine import SearchEngine


def _normalise_jurisdictions(raw, requested: list[str], warnings: list[str]) -> dict:
	raw = raw if isinstance(raw, dict) else {}
	out: dict = {}
	for jurisdiction in requested:
		item = raw.get(jurisdiction)
		if item is None:
			warnings.append(f'jurisdiction {jurisdiction!r} was requested but not analysed')
			out[jurisdiction] = {'activity_level': '', 'key_players': [], 'notable_patents': []}
		elif isinstance(item, dict):
			out[jurisdiction] = {
				'activity_level': str(item.get('activity_level') or ''),
				'key_players': string_list(item.get('key_players')),
				'notable_patents': string_list(item.get('notable_patents')),
			}
		else:
			out[jurisdiction] = {'activity_level': str(item), 'key_players': [], 'notable_patents': []}
	for extra, item in raw.items():
		if extra not in out:
			out[str(extra)] = item
	return out


class IntellectualPropertyStrategist:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def conduct_patent_landscape_analysis(
		self,
		keywords: list,
		jurisdictions: list = ['US', 'EP', 'CN', 'JP'],
	) -> dict:
		require_list('keywords', keywords)
		kws = string_list(keywords)[:10]
		jurs = [j.upper() for j in string_list(jurisdictions)] or ['US']
		warnings: list[str] = []

		real_patents: list = []
		patent_context = ''
		try:
			from core.data_sources.patents import search_patents, format_patents_for_context
			real_patents = search_patents(' '.join(kws[:5]), limit=10)
			if real_patents:
				patent_context = (
					f"\nUSPTO PatentsView ({len(real_patents)} patents found):\n"
					f"{format_patents_for_context(real_patents[:6])}"
				)
		except Exception as exc:
			warnings.append(f'patent data source unavailable: {exc}')

		web_context = ''
		try:
			web_results = self.search_engine.search(
				f"patents {' '.join(kws)} landscape analysis {' '.join(jurs[:2])}", num_results=5,
			)
			web_context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:300]}" for r in web_results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		prompt = (
			f"You are an IP strategy expert. Conduct a patent landscape analysis for the following technology area.\n\n"
			f"Keywords: {kws}\nJurisdictions: {jurs}\n\n"
			f"Research context:\n{web_context}{patent_context}\n\n"
			f"Return JSON with keys: technology_area, landscape_summary, key_patent_holders (list), "
			f"patent_trends (list), white_spaces (list of unprotected areas), "
			f"jurisdiction_analysis (object per jurisdiction with: activity_level, key_players, "
			f"notable_patents), competitive_threats (list), ip_opportunities (list), "
			f"strategic_recommendations (list), freedom_to_operate_assessment."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['landscape_summary'],
			optional_keys=['jurisdiction_analysis', 'key_patent_holders', 'patent_trends',
			               'white_spaces', 'competitive_threats', 'ip_opportunities',
			               'strategic_recommendations'],
		)
		warnings += list(result.get('warnings') or [])

		out: dict = {
			'technology_area': str(result.get('technology_area') or ' '.join(kws[:3])),
			'keywords': kws,
			'jurisdictions': jurs,
			'landscape_summary': str(result.get('landscape_summary') or ''),
			'key_patent_holders': string_list(result.get('key_patent_holders')),
			'patent_trends': string_list(result.get('patent_trends')),
			'white_spaces': string_list(result.get('white_spaces')),
			'jurisdiction_analysis': _normalise_jurisdictions(
				result.get('jurisdiction_analysis'), jurs, warnings,
			),
			'competitive_threats': string_list(result.get('competitive_threats')),
			'ip_opportunities': string_list(result.get('ip_opportunities')),
			'strategic_recommendations': string_list(result.get('strategic_recommendations')),
			'freedom_to_operate_assessment': result.get('freedom_to_operate_assessment') or '',
			'patents_retrieved': len(real_patents),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if real_patents:
			out['sample_patents'] = [
				{'id': p.get('patent_id'), 'title': p.get('patent_title'), 'date': p.get('patent_date')}
				for p in real_patents[:5]
			]
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'intellectual_property_strategist': {'description': 'Conducts patent landscape analysis and IP strategy development.',
	 'method': 'conduct_patent_landscape_analysis',
	 'params': [{'name': 'keywords', 'type': 'list', 'required': True},
	            {'name': 'jurisdictions',
	             'type': 'list',
	             'required': False,
	             'default': ['US', 'EP', 'CN', 'JP']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.intellectual_property_strategist',
	 'class': 'IntellectualPropertyStrategist',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
