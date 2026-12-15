# capabilities/website_gap_analyzer.py
"""
Atomic capability: identify content gaps and improvement priorities for a website page.
"""

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call
from core.search_engine import SearchEngine


class WebsiteGapAnalyzer:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def analyze(
		self,
		current_content: str,
		company_context: str = '',
		target_audience: str = '',
		page_path: str = '/',
		competitor_urls: list | str = '',
	) -> dict:
		"""
		Identify what's missing, outdated, or under-optimized on a page.

		Returns:
			{missing_topics, outdated_claims, seo_gaps, competitor_advantages,
			 improvement_priority, recommended_structure,
			 value_propositions_to_add, status, warnings}
		"""
		require_text(current_content=current_content)
		page = '/' + str(page_path or '').strip().strip('/')
		if page != '/':
			page = page.rstrip('/')
		competitors = string_list(competitor_urls)
		warnings: list[str] = []

		context = ''
		try:
			results = self.search_engine.search(
				f'best {page.strip("/") or "homepage"} content {target_audience}', num_results=4,
			)
			context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:200]}" for r in results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		competitor_block = (
			'\nKNOWN COMPETITOR URLS:\n' + '\n'.join(f'- {u}' for u in competitors) + '\n'
			if competitors else ''
		)
		prompt = (
			f'You are a content strategist analyzing a website page for improvement.\n\n'
			f'Page: {page}\n'
			f'Target audience: {target_audience or "business decision makers"}\n\n'
			f'CURRENT PAGE CONTENT:\n{current_content[:3000]}\n\n'
			f'COMPANY CAPABILITIES:\n{company_context[:1500]}\n\n'
			f'COMPETITOR / INDUSTRY CONTEXT:\n{context}\n'
			f'{competitor_block}\n'
			'Return ONLY a valid JSON object with:\n'
			'- missing_topics (list of str): important topics absent from the page\n'
			'- outdated_claims (list of str): statements that may be stale\n'
			'- seo_gaps (list of str): keywords and topics to target\n'
			'- competitor_advantages (list of str): things competitors cover that we do not\n'
			'- improvement_priority (list of str): top 5 changes, ordered by impact\n'
			'- recommended_structure (list of str): suggested section order\n'
			'- value_propositions_to_add (list of str): strengths not yet highlighted\n'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['missing_topics'],
			optional_keys=['seo_gaps', 'improvement_priority', 'recommended_structure',
			               'value_propositions_to_add'],
		)
		warnings += list(result.get('warnings') or [])

		priority = string_list(result.get('improvement_priority'))
		if len(priority) > 5:
			warnings.append(f'improvement_priority had {len(priority)} items; kept the top 5')
			priority = priority[:5]

		out: dict = {
			'page_path': page,
			'target_audience': target_audience,
			'competitor_urls': competitors,
			'missing_topics': string_list(result.get('missing_topics')),
			'outdated_claims': string_list(result.get('outdated_claims')),
			'seo_gaps': string_list(result.get('seo_gaps')),
			'competitor_advantages': string_list(result.get('competitor_advantages')),
			'improvement_priority': priority,
			'recommended_structure': string_list(result.get('recommended_structure')),
			'value_propositions_to_add': string_list(result.get('value_propositions_to_add')),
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
	'website_gap_analyzer': {'description': 'Identify content gaps, outdated claims, and SEO opportunities on a page.',
	 'method': 'analyze',
	 'params': [{'name': 'current_content', 'type': 'str', 'required': True},
	            {'name': 'company_context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'target_audience', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'page_path', 'type': 'str', 'required': False, 'default': '/'},
	            {'name': 'competitor_urls', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.website_gap_analyzer',
	 'class': 'WebsiteGapAnalyzer',
	 'category': 'content',
	 'builder': False,
	 'effects': 'read'},
}
