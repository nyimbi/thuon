# capabilities/website_change_assembler.py
"""
Atomic capability: write finalized website page content to the static site repo.
Does NOT git push — human reviews and commits manually.
"""

import json
import re
import time
from pathlib import Path

from core.capability_support import string_list
from core.settings_manager import get_settings


def _quote(value: str) -> str:
	return json.dumps(str(value or ''), ensure_ascii=False)


def _slug_for(path: str, repo: Path | None) -> Path:
	clean = re.sub(r'[^A-Za-z0-9_-]+', '-', str(path or '/').strip('/')) or 'index'
	if repo is not None:
		return repo / f'{clean}.md'
	from pathlib import Path as _P
	return _P(__file__).parent.parent / 'data' / 'website_output' / f'{clean}.md'


class WebsiteChangeAssembler:
	def assemble(
		self,
		page_path: str = '/',
		optimized_content: str = '',
		title_tag: str = '',
		meta_description: str = '',
		site_repo_path: str = '',
		additional_pages: dict | str = '',
	) -> dict:
		"""
		Write generated page content to the local static site repo directory.

		Args:
			page_path:         URL path e.g. "/" or "/about" or "/services".
			optimized_content: Markdown content for this page.
			title_tag:         SEO title tag.
			meta_description:  SEO meta description.
			site_repo_path:    Override for site repo location from config.
			additional_pages:  Dict {path: content} for additional pages in one run.

		Returns:
			{files_written, change_summary, git_commit_message, repo_path}
		"""
		settings = get_settings()
		repo = None
		repo_setting = site_repo_path or settings.get_setting('website.site_repo_path', '')
		if repo_setting:
			candidate = Path(repo_setting)
			if candidate.is_dir():
				repo = candidate
			else:
				repo = None

		files_written = []
		errors        = []
		warnings: list[str] = []
		if repo_setting and repo is None:
			warnings.append(f'site repo {repo_setting!r} does not exist; writing to the fallback output directory')
		pages_to_write: dict[str, dict] = {}
		if optimized_content:
			pages_to_write[page_path] = {
				'content':          optimized_content,
				'title_tag':        title_tag,
				'meta_description': meta_description,
			}
		if additional_pages:
			# The registry exposes this param as a free-text field, so a caller can
			# hand over a malformed string. Parse it as untrusted input rather than
			# letting a JSONDecodeError take down a run that already has a valid
			# primary page to write.
			extra = additional_pages
			if isinstance(additional_pages, str):
				try:
					extra = json.loads(additional_pages)
				except json.JSONDecodeError as exc:
					errors.append(f'additional_pages is not valid JSON: {exc}')
					extra = {}
			if isinstance(extra, dict):
				pages_to_write.update(extra)

		for path, page_data in pages_to_write.items():
			try:
				content = page_data.get('content', '') if isinstance(page_data, dict) else str(page_data)
				t_tag   = page_data.get('title_tag', title_tag) if isinstance(page_data, dict) else ''
				m_desc  = page_data.get('meta_description', meta_description) if isinstance(page_data, dict) else ''

				if not str(content).strip():
					errors.append(f'{path}: empty content, page skipped')
					continue

				frontmatter = ''
				if t_tag or m_desc:
					frontmatter = (
						f'---\ntitle: {_quote(t_tag)}\ndescription: {_quote(m_desc)}\n'
						f'date: {time.strftime("%Y-%m-%d")}\n---\n\n'
					)

				out_file = _slug_for(path, repo)
				if repo is None:
					out_file.parent.mkdir(parents=True, exist_ok=True)
				out_file.write_text(frontmatter + content, encoding='utf-8')
				files_written.append(str(out_file))

			except Exception as exc:
				errors.append(f'{path}: {exc}')

		# Generate commit message
		changed = ', '.join(
			p.strip('/') or 'homepage' for p in pages_to_write.keys()
		)
		commit_msg = (
			f'chore(website): refresh content for {changed} — {time.strftime("%Y-%m-%d")}'
		)

		return {
			'files_written':      files_written,
			'file_count':         len(files_written),
			'change_summary':     f'Updated {len(files_written)} page(s). Errors: {errors}',
			'git_commit_message': commit_msg,
			'repo_path':          str(repo) if repo else '',
			'configured_repo':    str(repo_setting or ''),
			'warnings':           warnings,
			'errors':             errors,
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'website_change_assembler': {'description': 'Write finalized website content to the static site repo (human reviews and '
	                'pushes).',
	 'method': 'assemble',
	 'params': [{'name': 'page_path', 'type': 'str', 'required': False, 'default': '/'},
	            {'name': 'optimized_content', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'title_tag', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'meta_description', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'site_repo_path', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'additional_pages', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.website_change_assembler',
	 'class': 'WebsiteChangeAssembler',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
