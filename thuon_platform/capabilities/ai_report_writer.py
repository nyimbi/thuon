# capabilities/ai_report_writer.py

import datetime
import json

from core.ai_engine import AIModel
from core.capability_support import (
	require_mapping,
	require_text,
	string_list,
	structured_call,
)
from core.template_manager import TemplateManager

_TEMPLATE_MAP = {
	'market_analysis': 'market_analysis_report',
	'executive': 'executive_report',
	'technical': 'technical_report',
}
_EXTENSIONS = ('.md', '.docx')


class AIReportWriter:
	def __init__(self, ai_engine: AIModel, template_manager: TemplateManager):
		self.ai_engine = ai_engine
		self.template_manager = template_manager

	def generate_report(
		self,
		report_type: str,
		context_data: dict,
		output_path: str = 'ai_report.docx',
	) -> dict:
		"""
		Generate a report and return a dict with:
		  - content: the full rendered report text
		  - title, executive_summary, key_findings, recommendations
		  - output_path: where the file was written (or None)
		  - status: 'ok' | 'template_missing'
		  - warnings
		"""
		require_text(report_type=report_type)
		require_mapping('context_data', context_data)

		output_path = str(output_path or '').strip() or 'ai_report.md'
		write_allowed = output_path.lower().endswith(_EXTENSIONS)
		warnings: list[str] = []
		if not write_allowed:
			warnings.append(f'unsupported output extension; expected one of {_EXTENSIONS}; nothing will be written')

		template_name = _TEMPLATE_MAP.get(report_type, 'executive_report')
		template = None
		if self.template_manager is not None:
			template = self.template_manager.get_template(template_name)
		if not template:
			warnings.append('no matching template; returning report content only')

		prompt = (
			f"You are an expert business analyst writing a {report_type} report.\n"
			f"Context data: {json.dumps(context_data, indent=2)[:4000]}\n\n"
			f"Generate report content. Return JSON with keys: title, executive_summary, key_findings, "
			f"recommendations, conclusion, market, region, market_overview, market_size, "
			f"customer_segments, competitive_landscape, opportunities_threats, "
			f"overview, methodology, analysis, results."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['executive_summary'],
			optional_keys=['title', 'key_findings', 'recommendations', 'conclusion',
			               'market_overview', 'methodology', 'analysis', 'results'],
		)
		warnings += list(result.get('warnings') or [])

		data: dict = {
			'title': str(result.get('title') or f"{report_type.replace('_', ' ').title()} Report"),
			'date': str(datetime.date.today()),
			'executive_summary': str(result.get('executive_summary') or ''),
			'key_findings': result.get('key_findings') if isinstance(result.get('key_findings'), list) else string_list(result.get('key_findings')),
			'recommendations': result.get('recommendations') if isinstance(result.get('recommendations'), list) else string_list(result.get('recommendations')),
			'conclusion': str(result.get('conclusion') or ''),
			'market_overview': str(result.get('market_overview') or ''),
			'methodology': str(result.get('methodology') or ''),
			'analysis': str(result.get('analysis') or ''),
			'results': str(result.get('results') or ''),
		}
		data.update({k: v for k, v in context_data.items() if k not in data})

		file_written = None
		if template and write_allowed:
			fmt = 'docx' if output_path.endswith('.docx') else 'md'
			if self.template_manager.generate_document_from_template_string(
				template.get('content', ''), data, fmt, output_path
			):
				file_written = output_path

		sections = []
		for key in ('title', 'executive_summary', 'key_findings', 'recommendations', 'conclusion'):
			value = data.get(key)
			if value:
				sections.append(
					f"## {key.replace('_', ' ').title()}\n"
					f"{value if isinstance(value, str) else json.dumps(value, indent=2)}"
				)
		content = '\n\n'.join(sections) or str(result.get('raw_response') or '')

		return {
			'content': content,
			'title': data['title'],
			'executive_summary': data['executive_summary'],
			'key_findings': data['key_findings'],
			'recommendations': data['recommendations'],
			'output_path': file_written,
			'status': 'ok' if template and write_allowed else 'template_missing',
			'report_type': report_type,
			'model_status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'ai_report_writer': {'description': 'Generates structured business reports from context data using templates.',
	 'method': 'generate_report',
	 'params': [{'name': 'report_type', 'type': 'str', 'required': True},
	            {'name': 'context_data', 'type': 'str', 'required': True},
	            {'name': 'output_path', 'type': 'str', 'required': False, 'default': 'report.docx'}],
	 'deps': ['ai_engine', 'template_manager'],
	 'module': 'capabilities.ai_report_writer',
	 'class': 'AIReportWriter',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
