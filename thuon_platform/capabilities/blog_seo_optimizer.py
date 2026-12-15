# capabilities/blog_seo_optimizer.py
"""
Atomic capability: SEO-optimize a complete blog post and save to disk.
"""

import json
import re
import time

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call

from core.bundle import writable_data_dir as _wdd
_OUTPUT_DIR = _wdd() / 'blog'


def _quote(value: str) -> str:
	"""YAML-safe double-quoted scalar."""
	return json.dumps(str(value or ''), ensure_ascii=False)


def _slugify(value: str, fallback: str) -> str:
	slug = re.sub(r'[^\w\-]', '-', str(value or '').lower()).strip('-')[:80]
	return slug or fallback


class BlogSEOOptimizer:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def optimize(
		self,
		full_content: str,
		target_keyword: str = '',
		meta_description: str = '',
		tone: str = '',
		save_to_disk: bool = True,
		slug: str = '',
	) -> dict:
		"""
		SEO-optimize a complete blog post and write to data/blog/.

		Returns:
			{optimized_content, seo_title, meta_description, keyword_density,
			 improvements, output_path, word_count, reading_time_min,
			 status, warnings}
		"""
		require_text(full_content=full_content)
		target_keyword = str(target_keyword or '').strip()
		meta_description = str(meta_description or '')
		warnings: list[str] = []

		prompt = (
			'You are an SEO specialist and editor. Optimize this blog post for search and readability.\n\n'
			f'Primary keyword: {target_keyword}\n'
			f'Current meta description: {meta_description}\n\n'
			f'BLOG POST:\n{full_content[:8000]}\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- optimized_content (str): improved post in markdown\n'
			'- seo_title (str): 50-60 char SEO title with keyword near front\n'
			'- meta_description (str): 150-160 char compelling description\n'
			'- improvements (list of str): changes made'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['optimized_content'],
			optional_keys=['seo_title', 'meta_description', 'improvements'],
		)
		warnings += list(result.get('warnings') or [])
		ok = result.get('status') == 'success'

		content = str(result.get('optimized_content') or '')
		if not ok:
			content = content or full_content

		words = len(content.split())
		# Density is measured from the text, not trusted from the model.
		if target_keyword and words:
			mentions = len(re.findall(
				re.escape(target_keyword), content, re.IGNORECASE,
			))
			density = mentions / words
		else:
			mentions, density = 0, 0.0
		if target_keyword and mentions == 0:
			warnings.append('target keyword does not appear in the optimized content')

		out: dict = {
			'optimized_content': content,
			'seo_title': str(result.get('seo_title') or target_keyword),
			'meta_description': str(result.get('meta_description') or meta_description),
			'keyword_density': round(density, 6),
			'keyword_mentions': mentions,
			'improvements': string_list(result.get('improvements')),
			'word_count': words,
			'reading_time_min': max(1, -(-words // 200)),
			'slug': _slugify(
				result.get('slug') or slug or target_keyword or 'blog-post',
				'blog-post',
			),
			'output_path': '',
			'status': 'success' if ok else 'degraded',
			'warnings': warnings,
		}
		if not ok:
			out['raw_response'] = result.get('raw_response', '')

		if not save_to_disk:
			return out

		final_slug = out['slug'] or f'post-{time.strftime("%Y%m%d-%H%M%S")}'
		try:
			_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
			out_path = _OUTPUT_DIR / f'{final_slug}.md'
			frontmatter = (
				f'---\ntitle: {_quote(out["seo_title"])}\n'
				f'description: {_quote(out["meta_description"])}\n'
				f'keywords: [{json.dumps(target_keyword, ensure_ascii=False)}]\n'
				f'date: {time.strftime("%Y-%m-%d")}\n---\n\n'
			)
			document = frontmatter + content
			out_path.write_text(document, encoding='utf-8')
		except Exception as exc:
			out['warnings'].append(f'failed to write blog post: {exc}')
			return out

		out['output_path'] = str(out_path)

		try:
			from core.neditor_bridge import get_neditor_bridge
			get_neditor_bridge().open(out['output_path'], {'type': 'blog_post'})
		except Exception as exc:
			out['warnings'].append(f'neditor open failed: {exc}')

		try:
			from core.obsidian_bridge import get_obsidian_bridge
			get_obsidian_bridge().write_blog(out['seo_title'], document)
		except Exception as exc:
			out['warnings'].append(f'Obsidian write failed: {exc}')

		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'blog_seo_optimizer': {'description': 'SEO-optimize a complete blog post and save to data/blog/.',
	 'method': 'optimize',
	 'params': [{'name': 'full_content', 'type': 'str', 'required': True},
	            {'name': 'target_keyword', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'meta_description', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'tone', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'save_to_disk', 'type': 'bool', 'required': False, 'default': True},
	            {'name': 'slug', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.blog_seo_optimizer',
	 'class': 'BlogSEOOptimizer',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
