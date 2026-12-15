# capabilities/blog_topic_researcher.py
"""
Atomic capability: research and generate blog topic ideas for a domain.
"""

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from core.search_engine import SearchEngine

_COMPETITION = ('low', 'medium', 'high')
_INTENTS = ('informational', 'navigational', 'commercial', 'transactional')


def _normalise_topics(raw, limit: int, warnings: list[str]) -> list[dict]:
	out: list[dict] = []
	seen: set[str] = set()
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'title': item}
		if not isinstance(item, dict):
			continue
		title = str(item.get('title') or '').strip()
		if not title:
			warnings.append('topic dropped: no title')
			continue
		if title.lower() in seen:
			warnings.append(f'duplicate topic {title!r} dropped')
			continue
		seen.add(title.lower())

		competition = str(item.get('competition_level') or 'medium').lower()
		if competition not in _COMPETITION:
			warnings.append(f'{title!r}: unknown competition_level {competition!r} replaced with medium')
			competition = 'medium'
		intent = str(item.get('search_intent') or 'informational').lower()
		if intent not in _INTENTS:
			warnings.append(f'{title!r}: unknown search_intent {intent!r} replaced with informational')
			intent = 'informational'

		out.append({
			'title': title,
			'angle': str(item.get('angle') or ''),
			'target_keyword': str(item.get('target_keyword') or title.lower()),
			'secondary_keywords': string_list(item.get('secondary_keywords')),
			'competition_level': competition,
			'search_intent': intent,
			'why_now': str(item.get('why_now') or ''),
			'outline_hint': str(item.get('outline_hint') or ''),
		})

	if len(out) > limit:
		warnings.append(f'kept the first {limit} of {len(out)} topics')
		out = out[:limit]
	if len(out) < limit:
		warnings.append(f'only {len(out)} of {limit} requested topics were generated')
	return out


class BlogTopicResearcher:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def research(
		self,
		domain: str,
		audience: str = '',
		num_topics: int = 5,
		company_context: str = '',
	) -> dict:
		"""
		Generate SEO-informed blog topic ideas for a domain and audience.

		Returns:
			{domain, audience, topics: [{title, angle, target_keyword,
			 secondary_keywords, competition_level, search_intent, why_now,
			 outline_hint}], count, status, warnings}
		"""
		require_text(domain=domain)
		num_topics = int(clamp(num_topics, 1, 20, default=5))
		warnings: list[str] = []

		context = ''
		try:
			results = self.search_engine.search(f'{domain} trending topics questions', num_results=5)
			context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:200]}" for r in results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		prompt = (
			f'You are a content strategist and SEO expert.\n\n'
			f'Domain: {domain}\n'
			f'Target audience: {audience or "business professionals"}\n'
			f'Company context: {company_context[:500] or "Not provided"}\n\n'
			f'Trending context:\n{context}\n\n'
			f'Generate {num_topics} high-quality blog topic ideas. '
			f'Return ONLY a valid JSON object with:\n'
			'- topics (list): each with:\n'
			'  - title (str): compelling blog post title\n'
			'  - angle (str): unique angle or hook\n'
			'  - target_keyword (str): primary SEO keyword\n'
			'  - secondary_keywords (list of str): 2-3 related keywords\n'
			'  - competition_level (str): low | medium | high\n'
			'  - search_intent (str): informational | navigational | commercial | transactional\n'
			'  - why_now (str): why this topic is timely\n'
			'  - outline_hint (str): brief 2-sentence outline'
		)
		result = structured_call(self.ai_engine, prompt, required_keys=['topics'])
		warnings += list(result.get('warnings') or [])
		topics = _normalise_topics(result.get('topics'), num_topics, warnings)

		out: dict = {
			'domain': domain,
			'audience': audience,
			'topics': topics,
			'count': len(topics),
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
	'blog_topic_researcher': {'description': 'Generate SEO-informed blog topic ideas for a domain and audience.',
	 'method': 'research',
	 'params': [{'name': 'domain', 'type': 'str', 'required': True},
	            {'name': 'audience', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'num_topics', 'type': 'int', 'required': False, 'default': 5},
	            {'name': 'company_context', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.blog_topic_researcher',
	 'class': 'BlogTopicResearcher',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
