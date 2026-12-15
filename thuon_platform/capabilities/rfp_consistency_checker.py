# capabilities/rfp_consistency_checker.py
"""
Atomic capability: cross-reference all proposal sections against the compliance matrix.
Flags uncovered requirements and internal inconsistencies.
"""

import json

from core.ai_engine import AIModel
from core.capability_support import clamp, string_list, structured_call

_ISSUE_TYPES = ('coverage_gap', 'inconsistency', 'weak_argument', 'missing_proof')
_SEVERITIES = ('high', 'medium', 'low')


def _normalise_issues(raw, warnings: list[str]) -> list[dict]:
	issues: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'description': item}
		if not isinstance(item, dict):
			continue
		description = str(item.get('description') or '').strip()
		if not description:
			warnings.append('issue dropped: no description')
			continue
		issue_type = str(item.get('type') or 'weak_argument').lower()
		if issue_type not in _ISSUE_TYPES:
			warnings.append(f'unknown issue type {issue_type!r} replaced with weak_argument')
			issue_type = 'weak_argument'
		severity = str(item.get('severity') or 'medium').lower()
		if severity not in _SEVERITIES:
			warnings.append(f'unknown severity {severity!r} replaced with medium')
			severity = 'medium'
		issues.append({
			'section': str(item.get('section') or ''),
			'type': issue_type,
			'description': description,
			'severity': severity,
			'recommendation': str(item.get('recommendation') or ''),
		})
	return issues


class RFPConsistencyChecker:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def check(
		self,
		sections: dict | str = '',
		compliance_matrix: list | str = '',
		rfp_title: str = '',
	) -> dict:
		"""
		Check consistency and completeness across all written sections.

		Returns:
			{issues, coverage_pct, uncovered_requirements, red_team_score,
			 strengths, improvement_priorities, status, warnings}
		"""
		if isinstance(sections, dict):
			if not sections:
				raise ValueError('sections must not be empty')
			sections_text = '\n\n'.join(
				f'## {k}\n{v.get("content", str(v)) if isinstance(v, dict) else str(v)[:800]}'
				for k, v in sections.items()
			)
		else:
			sections_text = str(sections).strip()
			if not sections_text:
				raise ValueError('sections must be a non-empty dict or text')

		matrix_text = json.dumps(compliance_matrix) if isinstance(compliance_matrix, list) else str(compliance_matrix)

		prompt = (
			f'You are a Red Team reviewer for the proposal responding to "{rfp_title or "this RFP"}".\n\n'
			'Your job: find gaps, inconsistencies, and weaknesses - be brutal.\n\n'
			f'COMPLIANCE MATRIX:\n{matrix_text[:3000]}\n\n'
			f'WRITTEN SECTIONS:\n{sections_text[:5000]}\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- issues (list): each with {section, type: [coverage_gap|inconsistency|weak_argument|missing_proof], '
			'description, severity: high|medium|low, recommendation}\n'
			'- coverage_pct (int 0-100): percentage of shall requirements addressed\n'
			'- uncovered_requirements (list of str): req_ids not addressed\n'
			'- red_team_score (int 0-100): overall proposal quality score\n'
			'- strengths (list of str): top 3-5 strong points\n'
			'- improvement_priorities (list of str): top 3 things to fix before submission'
		)

		result = structured_call(self.ai_engine, prompt, required_keys=['issues'])
		warnings = list(result.get('warnings') or [])
		issues = _normalise_issues(result.get('issues'), warnings)
		priorities = string_list(result.get('improvement_priorities'))
		if len(priorities) > 3:
			warnings.append(f'improvement_priorities had {len(priorities)} items; kept the top 3')
			priorities = priorities[:3]

		out: dict = {
			'issues': issues,
			'issue_count': len(issues),
			'high_severity_count': sum(1 for i in issues if i['severity'] == 'high'),
			'coverage_pct': clamp(result.get('coverage_pct'), 0, 100, default=0),
			'uncovered_requirements': string_list(result.get('uncovered_requirements')),
			'red_team_score': clamp(result.get('red_team_score'), 0, 100, default=0),
			'strengths': string_list(result.get('strengths')),
			'improvement_priorities': priorities,
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'rfp_consistency_checker': {'description': 'Red-team check: verify all sections cover the compliance matrix and flag '
	                'inconsistencies.',
	 'method': 'check',
	 'params': [{'name': 'sections', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'compliance_matrix', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'rfp_title', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.rfp_consistency_checker',
	 'class': 'RFPConsistencyChecker',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
