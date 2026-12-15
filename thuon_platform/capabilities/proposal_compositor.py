# capabilities/proposal_compositor.py

import datetime

from core.ai_engine import AIModel
from core.capability_support import require_mapping, require_text, structured_call
from core.template_manager import TemplateManager

_SECTION_KEYS = (
	'proposal_title', 'executive_summary', 'problem_statement', 'proposed_solution',
	'scope_of_work', 'timeline', 'investment', 'why_us', 'next_steps',
)
_EXTENSIONS = ('.md', '.docx')


class ProposalCompositor:
	def __init__(self, ai_engine: AIModel, template_manager: TemplateManager):
		self.ai_engine = ai_engine
		self.template_manager = template_manager

	def compose_proposal(
		self,
		proposal_type: str,
		context_data: dict,
		output_path: str = 'ai_proposal.docx',
	) -> dict:
		"""
		Compose a proposal and return a dict with:
		  - content: full rendered proposal text
		  - parsed structured fields
		  - output_path: file path if written, else None
		  - status: 'ok' | 'template_missing'
		  - warnings
		"""
		require_text(proposal_type=proposal_type)
		require_mapping('context_data', context_data)

		warnings: list[str] = []
		output_path = str(output_path or '').strip() or 'ai_proposal.md'
		write_allowed = output_path.lower().endswith(_EXTENSIONS)
		if not write_allowed:
			warnings.append(f'unsupported output extension; expected one of {_EXTENSIONS}; nothing will be written')

		template = None
		if self.template_manager is not None:
			template_name = 'project_proposal' if 'project' in proposal_type.lower() else 'business_proposal'
			template = self.template_manager.get_template(template_name)
		if not template:
			warnings.append('no matching template; returning composed content only')

		prompt = (
			f"You are an expert proposal writer. Compose a compelling {proposal_type} proposal.\n\n"
			f"Context: {str(context_data)[:4000]}\n\n"
			f"Return JSON with keys: proposal_title, executive_summary, problem_statement, proposed_solution, "
			f"scope_of_work, timeline, investment, why_us, next_steps, project_name, project_lead, "
			f"objectives, deliverables, resources, risks, budget, client_name, author."
		)
		result = structured_call(self.ai_engine, prompt, required_keys=['executive_summary'])
		warnings += list(result.get('warnings') or [])

		data: dict = {key: result.get(key, '') for key in _SECTION_KEYS}
		data['proposal_title'] = str(
			data['proposal_title'] or f"{proposal_type.replace('_', ' ').title()} Proposal"
		)
		data.setdefault('date', str(datetime.date.today()))
		data.update({k: v for k, v in context_data.items() if k not in data})

		file_written = None
		if template and write_allowed:
			fmt = 'docx' if output_path.endswith('.docx') else 'md'
			if self.template_manager.generate_document_from_template_string(
				template.get('content', ''), data, fmt, output_path
			):
				file_written = output_path

		sections = []
		for key in _SECTION_KEYS:
			value = data.get(key)
			if value:
				rendered = value if isinstance(value, str) else str(value)
				sections.append(f"## {key.replace('_', ' ').title()}\n{rendered}")
		content = '\n\n'.join(sections)

		return {
			'content': content,
			'proposal_title': data['proposal_title'],
			'executive_summary': data['executive_summary'],
			'proposed_solution': data['proposed_solution'],
			'sections_written': [k for k in _SECTION_KEYS if data.get(k)],
			'output_path': file_written,
			'status': 'ok' if template and write_allowed else 'template_missing',
			'proposal_type': proposal_type,
			'warnings': warnings,
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'proposal_compositor': {'description': 'Composes professional business proposals from requirements.',
	 'method': 'compose_proposal',
	 'params': [{'name': 'proposal_type', 'type': 'str', 'required': True},
	            {'name': 'context_data', 'type': 'dict', 'required': True},
	            {'name': 'output_path',
	             'type': 'str',
	             'required': False,
	             'default': 'ai_proposal.docx'}],
	 'deps': ['ai_engine', 'template_manager'],
	 'module': 'capabilities.proposal_compositor',
	 'class': 'ProposalCompositor',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
