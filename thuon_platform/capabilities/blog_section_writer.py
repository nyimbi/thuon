# capabilities/blog_section_writer.py
"""
Atomic capability: write one or more blog post sections from an outline.
Can write the full post when given the full outline.
"""

import json

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, structured_call


class BlogSectionWriter:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def write(
		self,
		heading: str,
		subheadings: list | str = '',
		context: str = '',
		tone: str = 'authoritative-friendly',
		company_context: str = '',
		seo_keyword: str = '',
		word_target: int = 300,
		is_full_post: bool = False,
		outline: list | str = '',
	) -> dict:
		"""
		Write a blog section or a full post.

		Returns:
			{content, word_count, sections_written, status, warnings}
		"""
		if not is_full_post:
			require_text(heading=heading)
		word_target = int(clamp(word_target, 50, 3000, default=300))

		subs_text    = json.dumps(subheadings) if isinstance(subheadings, list) else str(subheadings)
		outline_text = json.dumps(outline)      if isinstance(outline, list)      else str(outline)

		if is_full_post:
			prompt = (
				f'Write a complete, publication-ready blog post in markdown.\n\n'
				f'Outline:\n{outline_text[:3000]}\n\n'
				f'Tone: {tone}\n'
				f'Primary keyword to include naturally: {seo_keyword}\n'
				f'Company context / examples to draw from:\n{company_context[:1000]}\n\n'
				f'Write the full post. Start with the H1 title. Use proper markdown headings. '
				f'Each section should flow naturally, no robotic structure. '
				f'Return ONLY a valid JSON object with:\n'
				'- content (str): complete blog post in markdown\n'
				'- sections_written (list of str): heading names written'
			)
		else:
			prompt = (
				f'Write the "{heading}" section of a blog post.\n\n'
				f'Subheadings to cover: {subs_text}\n'
				f'Notes / key points: {context[:800]}\n'
				f'Tone: {tone}\n'
				f'Primary keyword to weave in naturally: {seo_keyword}\n'
				f'Company examples / context: {company_context[:600]}\n'
				f'Target: ~{word_target} words\n\n'
				'Write this section in clean markdown. No meta-commentary.\n'
				'Return ONLY a valid JSON object with:\n'
				'- content (str): section content in markdown\n'
				'- sections_written (list of str): [heading name]'
			)

		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['content'],
			optional_keys=['sections_written'],
		)
		ok = result.get('status') == 'success'
		content = str(result.get('content') or '')
		if not ok and not content:
			content = str(result.get('raw_response') or '')

		written = result.get('sections_written')
		out: dict = {
			'content': content,
			'word_count': len(content.split()),
			'sections_written': (
				[str(s) for s in written] if isinstance(written, list)
				else ([heading] if heading else [])
			),
			'status': 'success' if ok else 'degraded',
			'warnings': list(result.get('warnings') or []),
		}
		if not is_full_post and out['word_count'] < word_target * 0.6:
			out['warnings'].append(
				f'section is {out["word_count"]} words, well below the {word_target}-word target'
			)
		if not ok:
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'blog_section_writer': {'description': 'Write a blog section or full post from an outline.',
	 'method': 'write',
	 'params': [{'name': 'heading', 'type': 'str', 'required': True},
	            {'name': 'subheadings', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'tone', 'type': 'str', 'required': False, 'default': 'authoritative-friendly'},
	            {'name': 'company_context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'seo_keyword', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'word_target', 'type': 'int', 'required': False, 'default': 300},
	            {'name': 'is_full_post', 'type': 'bool', 'required': False, 'default': False},
	            {'name': 'outline', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.blog_section_writer',
	 'class': 'BlogSectionWriter',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
