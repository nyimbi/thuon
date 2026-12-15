# capabilities/accessibility_compliance_verifier.py

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from core.search_engine import SearchEngine

_STATUSES = ('compliant', 'partial', 'non_compliant')
_SEVERITIES = ('critical', 'high', 'medium', 'low')
_RISK_LEVELS = ('low', 'medium', 'high', 'critical')


def _violations(value, warnings: list[str], label: str) -> list[dict]:
	out: list[dict] = []
	for item in value if isinstance(value, list) else []:
		if isinstance(item, str):
			item = {'criterion': item}
		if not isinstance(item, dict):
			continue
		criterion = str(item.get('criterion') or '').strip()
		if not criterion:
			warnings.append(f'{label}: dropped violation without a criterion')
			continue
		severity = str(item.get('severity') or 'medium').lower()
		if severity not in _SEVERITIES:
			warnings.append(f'{label}: unknown severity {severity!r} replaced with medium')
			severity = 'medium'
		out.append({
			'criterion': criterion,
			'description': str(item.get('description') or ''),
			'severity': severity,
			'remediation': str(item.get('remediation') or ''),
		})
	return out


def _standard_item(value, standard: str, warnings: list[str]) -> dict:
	item = value if isinstance(value, dict) else {}
	status = str(item.get('status') or 'partial').lower()
	if status not in _STATUSES:
		warnings.append(f'{standard}: unknown status {status!r} replaced with partial')
		status = 'partial'
	return {
		'score': clamp(item.get('score'), 0, 100, default=0),
		'status': status,
		'violations': _violations(item.get('violations'), warnings, standard),
	}


class AccessibilityComplianceVerifier:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def verify_accessibility_compliance(self, digital_asset_description: str, compliance_standards: list = ['WCAG', 'Section508', 'ADA']) -> dict:
		require_text(digital_asset_description=digital_asset_description)
		standards = string_list(compliance_standards) or ['WCAG']
		warnings: list[str] = []

		context = ''
		try:
			results = self.search_engine.search(
				f"accessibility compliance {', '.join(standards)} checklist requirements", num_results=4,
			)
			context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:300]}" for r in results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		prompt = (
			f"You are an accessibility compliance expert. Evaluate the digital asset against accessibility standards.\n\n"
			f"Digital Asset: {digital_asset_description}\nStandards: {', '.join(standards)}\n\n"
			f"Reference context:\n{context}\n\n"
			f"Return JSON with keys: overall_compliance_score (0-100), "
			f"standards_compliance (object per standard with: score, status "
			f"(compliant/partial/non_compliant), violations (list with: criterion, description, "
			f"severity (critical/high/medium/low), remediation)), priority_violations (top 5 list), "
			f"quick_fixes (list), estimated_remediation_effort (days), recommended_tools (list), "
			f"compliance_roadmap (phases list), legal_risk_level (low/medium/high/critical)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['overall_compliance_score'],
			optional_keys=['standards_compliance', 'quick_fixes', 'recommended_tools',
			               'compliance_roadmap', 'legal_risk_level'],
		)
		warnings += list(result.get('warnings') or [])

		raw = result.get('standards_compliance') if isinstance(result.get('standards_compliance'), dict) else {}
		per_standard = {}
		for standard in standards:
			per_standard[standard] = _standard_item(raw.get(standard), standard, warnings)
			if standard not in raw:
				warnings.append(f'standard {standard!r} was requested but not assessed')
		for extra, item in raw.items():
			if extra not in per_standard:
				per_standard[str(extra)] = _standard_item(item, str(extra), warnings)

		all_violations = [v for item in per_standard.values() for v in item['violations']]
		priority = _violations(result.get('priority_violations'), warnings, 'priority_violations') or all_violations[:5]

		risk = str(result.get('legal_risk_level') or 'medium').lower()
		if risk not in _RISK_LEVELS:
			warnings.append(f'unknown legal_risk_level {risk!r} replaced with medium')
			risk = 'medium'

		out: dict = {
			'asset': digital_asset_description,
			'standards': standards,
			'overall_compliance_score': clamp(result.get('overall_compliance_score'), 0, 100, default=0),
			'standards_compliance': per_standard,
			'priority_violations': priority,
			'quick_fixes': string_list(result.get('quick_fixes')),
			'estimated_remediation_effort_days': clamp(result.get('estimated_remediation_effort'), 0, 365, default=0),
			'recommended_tools': string_list(result.get('recommended_tools')),
			'compliance_roadmap': result.get('compliance_roadmap') or [],
			'legal_risk_level': risk,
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
	'accessibility_compliance_verifier': {'description': 'Verifies digital assets against WCAG, Section 508, and ADA accessibility '
	                'standards.',
	 'method': 'verify_accessibility_compliance',
	 'params': [{'name': 'digital_asset_description', 'type': 'str', 'required': True},
	            {'name': 'compliance_standards',
	             'type': 'list',
	             'required': False,
	             'default': ['WCAG', 'Section508', 'ADA']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.accessibility_compliance_verifier',
	 'class': 'AccessibilityComplianceVerifier',
	 'category': 'risk',
	 'builder': False,
	 'effects': 'write'},
}
