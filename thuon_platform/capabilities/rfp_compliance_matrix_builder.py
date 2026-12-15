# capabilities/rfp_compliance_matrix_builder.py
"""
Atomic capability: build a compliance matrix from a list of parsed requirements.
"""

import json

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call

_REQUIREMENT_TYPES = ('shall', 'should', 'may', 'informational')


def _normalise_matrix(raw, warnings: list[str]) -> list[dict]:
	matrix: list[dict] = []
	seen: set[str] = set()
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'text': item}
		if not isinstance(item, dict):
			warnings.append('matrix row dropped: not an object')
			continue
		text = str(item.get('text') or '').strip()
		if not text:
			warnings.append('matrix row dropped: no requirement text')
			continue
		req_id = str(item.get('req_id') or f'R-{len(matrix) + 1}').strip()
		base, suffix = req_id, 2
		while req_id in seen:
			req_id = f'{base}-{suffix}'
			suffix += 1
		if req_id != base:
			warnings.append(f'duplicate requirement id {base!r} renamed to {req_id!r}')
		seen.add(req_id)
		req_type = str(item.get('type') or 'shall').lower()
		if req_type not in _REQUIREMENT_TYPES:
			warnings.append(f'{req_id}: unknown type {req_type!r} replaced with shall')
			req_type = 'shall'
		matrix.append({
			'req_id': req_id,
			'text': text,
			'type': req_type,
			'section': str(item.get('section') or ''),
			'response_location': str(item.get('response_location') or ''),
			'keywords': string_list(item.get('keywords')),
			'status': 'to_address',
			'notes': str(item.get('notes') or ''),
		})
	return matrix


class RFPComplianceMatrixBuilder:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def build_matrix(
		self,
		requirements: list | str,
		rfp_title: str = '',
	) -> dict:
		"""
		Build a compliance matrix from parsed requirements.

		Returns:
			{matrix: [{req_id, text, type, section, response_location,
			           keywords, status, notes}], total_shall, total_should}
		"""
		if isinstance(requirements, str):
			require_text(requirements=requirements)
			reqs_text = requirements
		else:
			if not isinstance(requirements, list) or not requirements:
				raise ValueError('requirements must be a non-empty list or text')
			reqs_text = json.dumps(requirements, indent=2)

		prompt = (
			f'You are a proposal compliance expert. For the RFP "{rfp_title}", '
			'build a full compliance matrix from the requirements below.\n\n'
			'Return ONLY a valid JSON object with these keys:\n'
			'- matrix (list): each item has keys:\n'
			'  - req_id (str): e.g. "L-1", "C-3", "M-2"\n'
			'  - text (str): requirement text verbatim\n'
			'  - type (str): "shall" | "should" | "may" | "informational"\n'
			'  - section (str): proposal section to address it\n'
			'  - response_location (str): e.g. "Section 3.2, Page 12"\n'
			'  - keywords (list of str): key evaluation terms\n'
			'  - notes (str): any flags or special handling needed\n\n'
			f'REQUIREMENTS:\n{reqs_text}'
		)

		result = structured_call(self.ai_engine, prompt, required_keys=['matrix'])
		warnings = list(result.get('warnings') or [])
		matrix = _normalise_matrix(result.get('matrix'), warnings)

		out: dict = {
			'matrix': matrix,
			# Counts are derived from the normalised matrix, never trusted.
			'total_shall': sum(1 for row in matrix if row['type'] == 'shall'),
			'total_should': sum(1 for row in matrix if row['type'] == 'should'),
			'total_requirements': len(matrix),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
			out['error'] = 'Could not parse compliance matrix'
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'rfp_compliance_matrix_builder': {'description': 'Build a compliance matrix mapping every RFP requirement to a response location.',
	 'method': 'build_matrix',
	 'params': [{'name': 'requirements', 'type': 'str', 'required': True},
	            {'name': 'rfp_title', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.rfp_compliance_matrix_builder',
	 'class': 'RFPComplianceMatrixBuilder',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
