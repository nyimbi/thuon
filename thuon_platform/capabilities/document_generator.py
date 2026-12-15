# capabilities/document_generator.py
"""
LLM-powered document generator. Produces real DOCX/PDF/PPTX/XLSX files
from a topic description or structured data.
"""

from __future__ import annotations
import os
import re

from core.capability_support import require_text, string_list

_FORMATS = {'docx', 'pdf', 'pptx', 'xlsx'}
_DOC_TYPES = {'report', 'proposal', 'memo', 'presentation', 'spreadsheet'}


def _validated_rows(rows, warnings: list[str]) -> list[dict]:
	out: list[dict] = []
	for i, row in enumerate(rows):
		if not isinstance(row, dict):
			warnings.append(f'row {i} dropped: not an object')
			continue
		out.append(row)
	return out


def _validated_slides(slides, warnings: list[str]) -> list[dict]:
	out: list[dict] = []
	for i, slide in enumerate(slides):
		if isinstance(slide, str):
			slide = {'content': slide}
		if not isinstance(slide, dict):
			warnings.append(f'slide {i} dropped: not an object')
			continue
		out.append({
			'title': str(slide.get('title') or f'Slide {i + 1}'),
			'content': str(slide.get('content') or ''),
		})
	return out


class DocumentGenerator:
	def __init__(self, ai_engine, output_dir: str = '/tmp/thuon_docs'):
		self.ai_engine = ai_engine
		self.output_dir = output_dir
		os.makedirs(output_dir, exist_ok=True)

	def generate(
		self,
		topic: str,
		format: str = 'docx',
		doc_type: str = 'report',
		context: str = '',
		output_path: str | None = None,
		rows: list[dict] | None = None,
		slides: list[dict] | None = None,
	) -> dict:
		"""
		Generate a document from a topic description.

		Args:
			topic:       Subject matter or title
			format:      'docx' | 'pdf' | 'pptx' | 'xlsx'
			doc_type:    'report' | 'proposal' | 'memo' | 'presentation' | 'spreadsheet'
			context:     Optional extra context to include in the LLM prompt
			output_path: Override output file path
			rows:        For xlsx — list of dicts (bypasses LLM generation)
			slides:      For pptx — explicit slide list [{title, content}]
		"""
		from core.document_engine import generate_document

		require_text(topic=topic)
		fmt = str(format or 'docx').lower().lstrip('.')
		warnings: list[str] = []
		if fmt not in _FORMATS:
			return {
				'status': 'error',
				'error': f'unsupported format {fmt!r}; expected one of {sorted(_FORMATS)}',
				'format': fmt, 'topic': topic, 'warnings': warnings,
			}
		doc_type = str(doc_type or 'report').lower()
		if doc_type not in _DOC_TYPES:
			warnings.append(f'unknown doc_type {doc_type!r} kept as-is')

		safe = re.sub(r'[^\w\s-]', '', topic)[:50].strip().replace(' ', '_') or 'document'
		out = output_path or os.path.join(self.output_dir, f'{safe}.{fmt}')

		if fmt == 'xlsx' and rows:
			clean_rows = _validated_rows(rows, warnings)
			if not clean_rows:
				return {
					'status': 'error', 'error': 'rows contains no objects',
					'format': fmt, 'topic': topic, 'warnings': warnings,
				}
			path = generate_document('xlsx', '', topic, out, rows=clean_rows)
			return {
				'output_path': path, 'format': 'xlsx', 'topic': topic,
				'row_count': len(clean_rows), 'status': 'ok', 'warnings': warnings,
			}

		content = self.ai_engine.generate_text(self._build_prompt(topic, doc_type, context, fmt))
		title = self._extract_title(content, topic)

		if fmt == 'pptx' and slides is None:
			slides = self._extract_slides(content)
		elif fmt == 'pptx' and slides is not None:
			slides = _validated_slides(slides, warnings)

		path = generate_document(fmt, content, title, out, slides=slides)
		return {
			'output_path':  path,
			'format':       fmt,
			'doc_type':     doc_type,
			'title':        title,
			'word_count':   len(content.split()),
			'slide_count':  len(slides) if isinstance(slides, list) else 0,
			'topic':        topic,
			'status':       'ok',
			'warnings':     warnings,
		}

	def _build_prompt(self, topic: str, doc_type: str, context: str, fmt: str) -> str:
		fmt_hints = {
			'pptx': 'Use ## headings to separate slides. Keep each section concise.',
			'xlsx': 'Return a pipe-delimited table with headers.',
			'pdf':  'Write professional flowing prose suitable for a formal PDF report.',
			'docx': 'Use # for main headings, ## for sections, - for bullet points.',
		}
		return (
			f'You are a senior business analyst. Write a professional {doc_type} about: {topic}.\n'
			+ (f'Context: {context}\n' if context else '')
			+ f'{fmt_hints.get(fmt, "")}\n'
			'Structure: executive summary, key findings/content sections, recommendations/conclusions.\n'
			'Be specific, data-informed, and actionable. Minimum 500 words.\n\nDocument:'
		)

	def _extract_title(self, content: str, fallback: str) -> str:
		for line in content.split('\n'):
			stripped = line.lstrip('#').strip()
			if stripped and len(stripped) < 120:
				return stripped
		return fallback

	def _extract_slides(self, content: str) -> list[dict]:
		slides: list[dict] = []
		current_title = ''
		current_lines: list[str] = []

		def flush():
			if current_title or current_lines:
				slides.append({'title': current_title, 'content': '\n'.join(current_lines)})

		for line in content.split('\n'):
			line = line.rstrip()
			if line.startswith('#'):
				flush()
				current_title = line.lstrip('#').strip()
				current_lines = []
			elif line:
				current_lines.append(line)

		flush()
		return slides


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'document_generator': {'description': 'Generate a report, proposal, memo or presentation as docx, pdf, pptx or xlsx.',
	 'method': 'generate',
	 'params': [{'name': 'topic', 'type': 'str', 'required': True},
	            {'name': 'format', 'type': 'str', 'required': False, 'default': 'docx'},
	            {'name': 'doc_type', 'type': 'str', 'required': False, 'default': 'report'},
	            {'name': 'context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'output_path', 'type': 'str', 'required': False, 'default': None},
	            {'name': 'rows', 'type': 'str', 'required': False, 'default': None},
	            {'name': 'slides', 'type': 'str', 'required': False, 'default': None}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.document_generator',
	 'class': 'DocumentGenerator',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
