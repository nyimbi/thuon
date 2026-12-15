# capabilities/website_section_writer.py
"""
Atomic capability: write new/updated website page content.
"""

import json

from core.ai_engine import AIModel
from core.capability_support import require_text, structured_call


def _keywords(value) -> list[str]:
	if isinstance(value, str):
		value = [k for k in value.replace(',', ' ').split()]
	out: list[str] = []
	seen: set[str] = set()
	for item in value if isinstance(value, list) else []:
		keyword = str(item).strip().lstrip('#')
		if keyword and keyword.lower() not in seen:
			seen.add(keyword.lower())
			out.append(keyword)
	return out


class WebsiteSectionWriter:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def write(
		self,
		section_name: str,
		purpose: str = '',
		current_content: str = '',
		improvements: list | str = '',
		company_context: str = '',
		target_audience: str = '',
		tone: str = 'professional-conversational',
	) -> dict:
		"""
		Rewrite or create website content for a specific page/section.

		Returns:
			{new_content, change_summary, seo_keywords, word_count,
			 headline, subheadline, status, warnings}
		"""
		require_text(section_name=section_name)
		improvements_text = (
			json.dumps(improvements) if isinstance(improvements, list) else str(improvements)
		)

		prompt = (
			f'You are a professional copywriter writing website content.\n\n'
			f'Page/section: {section_name}\n'
			f'Purpose: {purpose or "Communicate value to potential clients"}\n'
			f'Target audience: {target_audience or "Business decision makers"}\n'
			f'Tone: {tone}\n\n'
			f'CURRENT CONTENT (to improve upon):\n{current_content[:2000]}\n\n'
			f'IMPROVEMENTS TO MAKE:\n{improvements_text[:1500]}\n\n'
			f'COMPANY CONTEXT (capabilities, differentiators, examples):\n{company_context[:2000]}\n\n'
			'Write compelling, conversion-focused website copy. Lead with benefits, not features. '
			'Be specific. Avoid jargon and "we are pleased to" language.\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- new_content (str): the rewritten page content in markdown\n'
			'- change_summary (str): what changed and why\n'
			'- seo_keywords (list of str): keywords naturally incorporated\n'
			'- headline (str): proposed H1 for this page\n'
			'- subheadline (str): supporting H2 or tagline'
		)

		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['new_content'],
			optional_keys=['change_summary', 'seo_keywords', 'headline', 'subheadline'],
		)
		ok = result.get('status') == 'success'
		content = str(result.get('new_content') or '')
		if not ok and not content:
			content = str(result.get('raw_response') or '')

		out: dict = {
			'new_content':    content,
			'change_summary': str(result.get('change_summary') or ''),
			'seo_keywords':   _keywords(result.get('seo_keywords')),
			'word_count':     len(content.split()),
			'headline':       str(result.get('headline') or ''),
			'subheadline':    str(result.get('subheadline') or ''),
			'status':         'success' if ok else 'degraded',
			'warnings':       list(result.get('warnings') or []),
		}
		if not ok:
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'website_section_writer': {'description': 'Rewrite or create compelling website copy for a page or section.',
	 'method': 'write',
	 'params': [{'name': 'section_name', 'type': 'str', 'required': True},
	            {'name': 'purpose', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'current_content', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'improvements', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'company_context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'target_audience', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'tone',
	             'type': 'str',
	             'required': False,
	             'default': 'professional-conversational'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.website_section_writer',
	 'class': 'WebsiteSectionWriter',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
