# capabilities/website_creator.py

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call

_DEFAULT_PAGES = ['homepage', 'about_us', 'contact_form', 'product_catalog']


def _keywords(value) -> list[str]:
	if isinstance(value, str):
		value = value.replace(',', ' ').split()
	return string_list(value)


def _normalise_page(value) -> dict:
	page = value if isinstance(value, dict) else {}
	return {
		'headline': str(page.get('headline') or ''),
		'subheadline': str(page.get('subheadline') or ''),
		'body_content': str(page.get('body_content') or ''),
		'call_to_action': str(page.get('call_to_action') or ''),
		'seo_keywords': _keywords(page.get('seo_keywords')),
	}


class WebsiteCreator:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def generate_website_content(self, website_purpose: str, target_audience: str, key_features: list = _DEFAULT_PAGES) -> dict:
		require_text(website_purpose=website_purpose, target_audience=target_audience)
		features = string_list(key_features) or list(_DEFAULT_PAGES)
		features_str = ', '.join(features)

		prompt = (
			f"You are a web copywriter and UX strategist. Generate comprehensive website content.\n\n"
			f"Website Purpose: {website_purpose}\nTarget Audience: {target_audience}\nPages: {features_str}\n\n"
			f"Return JSON with keys: site_name_suggestion, tagline, value_proposition, "
			f"pages (object, one key per requested page, each with: headline, subheadline, "
			f"body_content, call_to_action, seo_keywords (list)), navigation_structure (list), "
			f"tone_and_voice, color_palette_suggestion, typography_suggestion, "
			f"social_proof_elements (list), trust_signals (list), conversion_goals (list)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['pages'],
			optional_keys=['navigation_structure', 'trust_signals', 'conversion_goals'],
		)
		warnings = list(result.get('warnings') or [])

		raw_pages = result.get('pages') if isinstance(result.get('pages'), dict) else {}
		pages = {slug: _normalise_page(raw_pages.get(slug)) for slug in features}
		for slug in features:
			if slug not in raw_pages:
				warnings.append(f'page {slug!r} was requested but not generated')
		for slug in raw_pages:
			if slug not in features:
				pages[str(slug)] = _normalise_page(raw_pages[slug])

		out: dict = {
			'site_name_suggestion': str(result.get('site_name_suggestion') or ''),
			'tagline': str(result.get('tagline') or ''),
			'value_proposition': str(result.get('value_proposition') or ''),
			'pages': pages,
			'missing_pages': [slug for slug in features if slug not in raw_pages],
			'navigation_structure': string_list(result.get('navigation_structure')),
			'tone_and_voice': result.get('tone_and_voice') or '',
			'color_palette_suggestion': result.get('color_palette_suggestion') or '',
			'typography_suggestion': result.get('typography_suggestion') or '',
			'social_proof_elements': string_list(result.get('social_proof_elements')),
			'trust_signals': string_list(result.get('trust_signals')),
			'conversion_goals': string_list(result.get('conversion_goals')),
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
	'website_creator': {'description': 'Generates comprehensive website content, copy, and structure.',
	 'method': 'generate_website_content',
	 'params': [{'name': 'website_purpose', 'type': 'str', 'required': True},
	            {'name': 'target_audience', 'type': 'str', 'required': True},
	            {'name': 'key_features',
	             'type': 'list',
	             'required': False,
	             'default': ['homepage', 'about_us', 'contact_form', 'product_catalog']}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.website_creator',
	 'class': 'WebsiteCreator',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
