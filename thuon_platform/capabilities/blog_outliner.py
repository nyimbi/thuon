# capabilities/blog_outliner.py
"""
Atomic capability: create a detailed structured outline for a blog post.
"""

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call


def _normalise_outline(raw, warnings: list[str]) -> list[dict]:
	outline: list[dict] = []
	for i, item in enumerate(raw if isinstance(raw, list) else []):
		if isinstance(item, str):
			item = {'heading': item}
		if not isinstance(item, dict):
			warnings.append(f'outline item {i} dropped: not an object')
			continue
		heading = str(item.get('heading') or '').strip()
		if not heading:
			warnings.append(f'outline item {i} dropped: no heading')
			continue
		try:
			word_target = max(0, int(item.get('word_target') or 0))
		except (TypeError, ValueError):
			word_target = 0
		outline.append({
			'heading': heading,
			'subheadings': string_list(item.get('subheadings')),
			'notes': str(item.get('notes') or ''),
			'word_target': word_target,
		})
	return outline


class BlogOutliner:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def outline(
		self,
		topic: str,
		audience: str = '',
		target_length: int = 1200,
		seo_keyword: str = '',
		company_context: str = '',
		tone: str = 'authoritative-friendly',
	) -> dict:
		"""
		Create a structured blog post outline.

		Returns:
			{outline, meta_description, seo_title, estimated_word_count,
			 internal_links_suggested, cta_suggestion, status, warnings}
		"""
		require_text(topic=topic)
		target_length = int(clamp(target_length, 200, 10000, default=1200))

		prompt = (
			f'You are a content strategist creating a detailed blog outline.\n\n'
			f'Topic: {topic}\n'
			f'Audience: {audience or "business professionals"}\n'
			f'Target length: ~{target_length} words\n'
			f'Primary keyword: {seo_keyword or topic}\n'
			f'Tone: {tone}\n'
			f'Company context: {company_context[:500] or "Not provided"}\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- outline (list): each item with:\n'
			'  - heading (str): H2 heading\n'
			'  - subheadings (list of str): H3 subheadings under this section\n'
			'  - notes (str): key points, stats, examples to include\n'
			'  - word_target (int): target word count for this section\n'
			'- meta_description (str): 150-160 character meta description\n'
			'- seo_title (str): 50-60 character SEO-optimized title\n'
			'- internal_links_suggested (list of str): topics to link to internally\n'
			'- cta_suggestion (str): call-to-action for end of post'
		)

		result = structured_call(self.ai_engine, prompt, required_keys=['outline'])
		warnings = list(result.get('warnings') or [])
		outline = _normalise_outline(result.get('outline'), warnings)

		# The word count is a sum of the plan, not the model's guess.
		planned = sum(item['word_target'] for item in outline)
		out: dict = {
			'outline': outline,
			'meta_description': str(result.get('meta_description') or ''),
			'seo_title': str(result.get('seo_title') or topic),
			'estimated_word_count': planned or target_length,
			'internal_links_suggested': string_list(result.get('internal_links_suggested')),
			'cta_suggestion': str(result.get('cta_suggestion') or ''),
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
	'blog_outliner': {'description': 'Create a structured, SEO-optimized outline for a blog post.',
	 'method': 'outline',
	 'params': [{'name': 'topic', 'type': 'str', 'required': True},
	            {'name': 'audience', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'target_length', 'type': 'int', 'required': False, 'default': 1200},
	            {'name': 'seo_keyword', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'company_context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'tone',
	             'type': 'str',
	             'required': False,
	             'default': 'authoritative-friendly'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.blog_outliner',
	 'class': 'BlogOutliner',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
