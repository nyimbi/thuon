# capabilities/website_content_auditor.py
"""
Atomic capability: fetch and analyze current website page content.
"""

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from tools.web_fetch import _validate_url, _links

_TONES = ('formal', 'conversational', 'technical', 'marketing', 'unknown')


class WebsiteContentAuditor:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def audit(
		self,
		url: str,
		page_path: str = '/',
	) -> dict:
		"""
		Fetch a website page and analyze its current content quality.

		Returns:
			{current_content, word_count, tone, top_keywords, readability_issues,
			 seo_issues, last_updated_est, content_gaps, overall_quality_score,
			 status, warnings}
		"""
		require_text(url=url)

		from core.settings_manager import get_settings
		settings = get_settings()
		allow_private = bool(settings.get_setting('tools.web_fetch.allow_private_hosts', False))
		try:
			url = _validate_url(str(url).strip(), allow_private)
		except ValueError as exc:
			return {
				'status': 'error', 'error': str(exc), 'word_count': 0,
				'top_keywords': [], 'readability_issues': [], 'seo_issues': [],
				'content_gaps': [], 'current_content': '', 'warnings': [],
			}

		warnings: list[str] = []
		try:
			current_content = self._fetch(url)
		except Exception as exc:
			return {
				'status': 'error', 'error': str(exc), 'url': url, 'word_count': 0,
				'top_keywords': [], 'readability_issues': [], 'seo_issues': [],
				'content_gaps': [], 'current_content': '', 'warnings': warnings,
			}
		if not current_content:
			warnings.append('fetched page produced no text')

		prompt = (
			f'You are a content strategist auditing a website page.\n\n'
			f'URL: {url}\n'
			f'Page path: {page_path}\n\n'
			f'PAGE CONTENT:\n{current_content[:5000]}\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- tone (str): formal|conversational|technical|marketing\n'
			'- top_keywords (list of str): top 5 keywords used\n'
			'- readability_issues (list of str): jargon, passive voice, long sentences, etc.\n'
			'- seo_issues (list of str): missing keywords, thin content, etc.\n'
			'- last_updated_est (str): best guess at when content was last updated\n'
			'- content_gaps (list of str): topics absent but needed\n'
			'- overall_quality_score (int 0-100)'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['overall_quality_score'],
			optional_keys=['tone', 'top_keywords', 'readability_issues', 'seo_issues',
			               'content_gaps', 'last_updated_est'],
		)
		warnings += list(result.get('warnings') or [])

		tone = str(result.get('tone') or 'unknown').lower()
		if tone not in _TONES:
			warnings.append(f'unknown tone {tone!r} replaced with unknown')
			tone = 'unknown'

		out: dict = {
			'url': url,
			'page_path': page_path,
			# Word count is measured, never the model's guess.
			'current_content': current_content[:2000],
			'word_count': len(current_content.split()),
			'tone': tone,
			'top_keywords': string_list(result.get('top_keywords'))[:5],
			'readability_issues': string_list(result.get('readability_issues')),
			'seo_issues': string_list(result.get('seo_issues')),
			'last_updated_est': str(result.get('last_updated_est') or 'unknown'),
			'content_gaps': string_list(result.get('content_gaps')),
			'overall_quality_score': clamp(result.get('overall_quality_score'), 0, 100, default=0),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out

	def _fetch(self, url: str) -> str:
		try:
			import trafilatura
			downloaded = trafilatura.fetch_url(url)
			if downloaded:
				text = trafilatura.extract(downloaded)
				if text:
					return text
		except ImportError:
			pass
		import requests
		from bs4 import BeautifulSoup
		r = requests.get(url, timeout=15, headers={'User-Agent': 'Thuon/1.0'})
		r.raise_for_status()
		soup = BeautifulSoup(r.text, 'html.parser')
		for tag in soup(['script', 'style', 'nav', 'footer', 'header']):
			tag.decompose()
		return soup.get_text('\n', strip=True)[:15000]


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'website_content_auditor': {'description': 'Fetch and analyze current website page content for quality and SEO.',
	 'method': 'audit',
	 'params': [{'name': 'url', 'type': 'str', 'required': True},
	            {'name': 'page_path', 'type': 'str', 'required': False, 'default': '/'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.website_content_auditor',
	 'class': 'WebsiteContentAuditor',
	 'category': 'content',
	 'builder': False,
	 'effects': 'read'},
}
