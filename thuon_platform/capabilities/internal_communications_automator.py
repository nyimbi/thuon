# capabilities/internal_communications_automator.py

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

_EXTENSIONS = ('.md', '.docx')


def _valid_date(value: str) -> str:
	try:
		return datetime.date.fromisoformat(str(value)).isoformat()
	except (TypeError, ValueError):
		return ''


class InternalCommunicationsAutomator:
	def __init__(self, ai_engine: AIModel, template_manager: TemplateManager):
		self.ai_engine = ai_engine
		self.template_manager = template_manager

	def draft_internal_communication(
		self,
		communication_type: str,
		context_data: dict,
		audience: str,
		tone: str = 'professional',
		output_path: str = 'internal_communication.docx',
	) -> dict:
		"""
		Draft a communication and return a dict with:
		  - content, subject, to, key_messages, call_to_action
		  - output_path: file path if written, else None
		  - status: 'ok' | 'template_missing'
		  - warnings
		"""
		require_text(communication_type=communication_type, audience=audience)
		require_mapping('context_data', context_data)

		output_path = str(output_path or '').strip() or 'internal_communication.md'
		warnings: list[str] = []
		if not output_path.lower().endswith(_EXTENSIONS):
			warnings.append(f'unsupported output extension; expected one of {_EXTENSIONS}; nothing will be written')
			write_allowed = False
		else:
			write_allowed = True

		template = None
		if self.template_manager is not None:
			template_name = 'announcement' if 'announcement' in communication_type.lower() else 'internal_memo'
			template = self.template_manager.get_template(template_name)
		if not template:
			warnings.append('no matching template; returning drafted content only')

		prompt = (
			f"You are a corporate communications specialist. Draft a {communication_type} internal communication.\n\n"
			f"Audience: {audience}\nTone: {tone}\nContext: {json.dumps(context_data, indent=2)[:3000]}\n\n"
			f"Return JSON with keys: subject, to, from_name, body, headline, contact, key_messages (list), "
			f"call_to_action, follow_up_date (YYYY-MM-DD)."
		)
		result = structured_call(self.ai_engine, prompt, required_keys=['body'])
		warnings += list(result.get('warnings') or [])

		data: dict = {
			'subject': str(result.get('subject') or communication_type.replace('_', ' ').title()),
			'to': str(result.get('to') or audience),
			'from_name': str(result.get('from_name') or ''),
			'body': str(result.get('body') or ''),
			'headline': str(result.get('headline') or ''),
			'contact': str(result.get('contact') or ''),
			'key_messages': string_list(result.get('key_messages')),
			'call_to_action': str(result.get('call_to_action') or ''),
		}
		data.setdefault('date', str(datetime.date.today()))
		data.setdefault('headline', data['subject'])

		follow_up = str(result.get('follow_up_date') or '')
		if follow_up:
			valid = _valid_date(follow_up)
			if not valid:
				warnings.append(f'invalid follow_up_date {follow_up!r} cleared')
			data['follow_up_date'] = valid
		else:
			data['follow_up_date'] = ''

		data.update({k: v for k, v in context_data.items() if k not in data})

		file_written = None
		if template and write_allowed:
			fmt = 'docx' if output_path.endswith('.docx') else 'md'
			if self.template_manager.generate_document_from_template_string(
				template.get('content', ''), data, fmt, output_path
			):
				file_written = output_path

		return {
			'content': data['body'] or data.get('executive_summary', ''),
			'subject': data['subject'],
			'to': data['to'],
			'key_messages': data['key_messages'],
			'call_to_action': data['call_to_action'],
			'follow_up_date': data['follow_up_date'],
			'output_path': file_written,
			'status': 'ok' if template and write_allowed else 'template_missing',
			'comm_type': communication_type,
			'warnings': warnings,
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'internal_communications_automator': {'description': 'Drafts internal communications, memos, and announcements.',
	 'method': 'draft_internal_communication',
	 'params': [{'name': 'communication_type', 'type': 'str', 'required': True},
	            {'name': 'context_data', 'type': 'dict', 'required': True},
	            {'name': 'audience', 'type': 'str', 'required': True},
	            {'name': 'tone', 'type': 'str', 'required': False, 'default': 'professional'},
	            {'name': 'output_path',
	             'type': 'str',
	             'required': False,
	             'default': 'internal_communication.docx'}],
	 'deps': ['ai_engine', 'template_manager'],
	 'module': 'capabilities.internal_communications_automator',
	 'class': 'InternalCommunicationsAutomator',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
