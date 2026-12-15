# capabilities/website_seo_optimizer.py
"""
Atomic capability: SEO-optimize website page content.
"""

import json

from core.ai_engine import AIModel
from core.capability_support import require_text, structured_call


def _normalise_headings(raw) -> list[dict]:
	out: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, dict) and item.get('text'):
			level = str(item.get('level') or 'h2').lower()
			out.append({
				'level': level if level in ('h1', 'h2', 'h3', 'h4') else 'h2',
				'text': str(item['text']),
			})
		elif isinstance(item, str) and item.strip():
			out.append({'level': 'h2', 'text': item.strip()})
	return out


class WebsiteSEOOptimizer:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def optimize(
		self,
		content: str,
		page_path: str = '/',
		target_keywords: list | str = '',
		site_name: str = '',
	) -> dict:
		"""
		Apply SEO optimization to website page content.

		Returns:
			{optimized_content, title_tag, meta_description,
			 heading_structure, schema_markup_suggestion, canonical_url,
			 og_title, og_description, status, warnings}
		"""
		require_text(content=content)
		kw_text = json.dumps(target_keywords) if isinstance(target_keywords, list) else str(target_keywords)

		prompt = (
			f'You are an SEO specialist optimizing a website page.\n\n'
			f'Page: {page_path}\n'
			f'Site: {site_name or "the website"}\n'
			f'Target keywords: {kw_text}\n\n'
			f'PAGE CONTENT:\n{content[:5000]}\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- optimized_content (str): SEO-improved content in markdown\n'
			'- title_tag (str): 50-60 char title tag with primary keyword\n'
			'- meta_description (str): 150-160 char meta description\n'
			'- heading_structure (list): [{level: h1|h2|h3, text: ...}]\n'
			'- schema_markup_suggestion (str): recommended schema type\n'
			'- canonical_url (str): canonical URL path\n'
			'- og_title (str): Open Graph title\n'
			'- og_description (str): Open Graph description'
		)

		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['optimized_content', 'title_tag', 'meta_description'],
			optional_keys=['heading_structure', 'schema_markup_suggestion', 'canonical_url',
			               'og_title', 'og_description'],
		)
		ok = result.get('status') == 'success'

		optimized: dict = {
			'optimized_content':        result.get('optimized_content') if ok else content,
			'title_tag':                str(result.get('title_tag') or ''),
			'meta_description':         str(result.get('meta_description') or ''),
			'heading_structure':        _normalise_headings(result.get('heading_structure')),
			'schema_markup_suggestion': result.get('schema_markup_suggestion') or 'Organization',
			'canonical_url':            result.get('canonical_url') or page_path,
			'og_title':                 str(result.get('og_title') or ''),
			'og_description':           str(result.get('og_description') or ''),
			'status':                   'success' if ok else 'degraded',
			'warnings':                 list(result.get('warnings') or []),
		}
		title = optimized['title_tag']
		if title and not 30 <= len(title) <= 65:
			optimized['warnings'].append(f'title_tag is {len(title)} chars (target 30-65)')
		meta = optimized['meta_description']
		if meta and not 120 <= len(meta) <= 165:
			optimized['warnings'].append(f'meta_description is {len(meta)} chars (target 120-165)')
		if not ok:
			optimized['raw_response'] = result.get('raw_response', '')
		return optimized


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'website_seo_optimizer': {'description': 'Apply SEO optimization to website page content, generating title tags and meta '
	                'descriptions.',
	 'method': 'optimize',
	 'params': [{'name': 'content', 'type': 'str', 'required': True},
	            {'name': 'page_path', 'type': 'str', 'required': False, 'default': '/'},
	            {'name': 'target_keywords', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'site_name', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.website_seo_optimizer',
	 'class': 'WebsiteSEOOptimizer',
	 'category': 'content',
	 'builder': False,
	 'effects': 'read'},
}
