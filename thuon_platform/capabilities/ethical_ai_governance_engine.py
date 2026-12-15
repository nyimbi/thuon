# capabilities/ethical_ai_governance_engine.py
# Grounded in EU AI Act (2024), NIST AI RMF 1.0 (2023), and IEEE Ethically Aligned Design.

import json

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call

_EU_AI_ACT_RISK_TIERS = {
	'unacceptable': [
		'real-time biometric surveillance in public spaces',
		'social scoring by governments',
		'manipulation of vulnerable groups',
	],
	'high_risk': [
		'biometric identification', 'critical infrastructure', 'employment decisions',
		'access to essential services', 'law enforcement', 'administration of justice',
	],
	'limited_risk': ['chatbots', 'emotion recognition', 'deepfake generation'],
	'minimal_risk': ['spam filters', 'AI-enabled video games', 'inventory automation'],
}

_NIST_RMF_FUNCTIONS = {
	'GOVERN':  'Policies, processes, and practices for AI risk management are in place.',
	'MAP':     'Context is established; AI risks are identified and prioritized.',
	'MEASURE': 'Risks are analyzed and tracked using defined methods.',
	'MANAGE':  'Risks are prioritized, responded to, and monitored.',
}

_IEEE_PRINCIPLES = [
	'Human Well-being', 'Data Agency', 'Effectiveness', 'Transparency',
	'Accountability', 'Awareness of Misuse', 'Competence',
]

_FRAMEWORK_CONTEXT = (
	"EU AI Act Risk Tiers:\n" + json.dumps(_EU_AI_ACT_RISK_TIERS, indent=2)
	+ "\n\nNIST AI RMF Core Functions:\n"
	+ '\n'.join(f"  {k}: {v}" for k, v in _NIST_RMF_FUNCTIONS.items())
	+ "\n\nIEEE Ethically Aligned Design Principles: " + ', '.join(_IEEE_PRINCIPLES)
)

_RISK_TIERS = ('unacceptable', 'high_risk', 'limited_risk', 'minimal_risk')
_RISK_LEVELS = ('low', 'medium', 'high', 'critical')
_NIST_STATUSES = ('met', 'partial', 'gap')
_SYSTEM_STATUSES = ('compliant', 'partial', 'non_compliant')


def _nist_assessment(raw, warnings: list[str]) -> dict:
	raw = raw if isinstance(raw, dict) else {}
	out: dict = {}
	for fn in _NIST_RMF_FUNCTIONS:
		value = raw.get(fn)
		item = value if isinstance(value, dict) else {}
		status = str(item.get('status') or 'partial').lower()
		if status not in _NIST_STATUSES:
			warnings.append(f'NIST {fn}: unknown status {status!r} replaced with partial')
			status = 'partial'
		out[fn] = {
			'status': status,
			'gaps': string_list(item.get('gaps')),
			'recommendations': string_list(item.get('recommendations')),
		}
		if fn not in raw:
			warnings.append(f'NIST function {fn} was not assessed')
	return out


def _guideline_assessments(raw, guidelines: list[str], warnings: list[str]) -> dict:
	raw = raw if isinstance(raw, dict) else {}
	out: dict = {}
	for guideline in guidelines:
		item = raw.get(guideline)
		item = item if isinstance(item, dict) else {}
		level = str(item.get('risk_level') or 'medium').lower()
		if level not in _RISK_LEVELS:
			warnings.append(f'{guideline}: unknown risk_level {level!r} replaced with medium')
			level = 'medium'
		out[guideline] = {
			'risk_level': level,
			'findings': string_list(item.get('findings')),
			'mitigation_steps': string_list(item.get('mitigation_steps')),
		}
		if guideline not in raw:
			warnings.append(f'guideline {guideline!r} was requested but not assessed')
	return out


class EthicalAIGovernanceEngine:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def assess_ethical_risks(
		self,
		text_prompt: str,
		ethical_guidelines: list = ['privacy', 'fairness', 'transparency', 'accountability'],
	) -> dict:
		require_text(text_prompt=text_prompt)
		guidelines = string_list(ethical_guidelines) or ['privacy']

		prompt = (
			f"You are an AI ethics expert. Assess the ethical risks of the following AI application.\n\n"
			f"Application/System Description:\n{text_prompt}\n\n"
			f"Ethical principles to evaluate: {', '.join(guidelines)}\n\n"
			f"Regulatory and standards framework:\n{_FRAMEWORK_CONTEXT}\n\n"
			f"1. Classify under the EU AI Act risk tier (unacceptable/high_risk/limited_risk/minimal_risk).\n"
			f"2. Assess against each NIST RMF function (GOVERN, MAP, MEASURE, MANAGE).\n"
			f"3. For each ethical guideline: risk_level (low/medium/high/critical), findings, mitigation_steps.\n\n"
			f"Return JSON with keys: overall_risk_level, eu_ai_act_classification (tier name), "
			f"eu_ai_act_obligations (list), nist_rmf_assessment (object per function: status, gaps, "
			f"recommendations), guideline_assessments (object per guideline: risk_level, findings, "
			f"mitigation_steps), key_concerns (list), recommended_safeguards (list), compliance_status, "
			f"requires_conformity_assessment (bool), audit_recommendations (list)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['eu_ai_act_classification'],
			optional_keys=['nist_rmf_assessment', 'guideline_assessments', 'key_concerns',
			               'recommended_safeguards'],
		)
		warnings = list(result.get('warnings') or [])

		tier = str(result.get('eu_ai_act_classification') or '').lower().replace('-', '_').replace(' ', '_')
		if tier not in _RISK_TIERS:
			warnings.append(f'unknown EU AI Act tier {tier!r} replaced with minimal_risk')
			tier = 'minimal_risk'

		overall = str(result.get('overall_risk_level') or 'medium').lower()
		if overall not in _RISK_LEVELS:
			warnings.append(f'unknown overall_risk_level {overall!r} replaced with medium')
			overall = 'medium'

		compliance = str(result.get('compliance_status') or 'partial').lower()
		if compliance not in _SYSTEM_STATUSES:
			warnings.append(f'unknown compliance_status {compliance!r} replaced with partial')
			compliance = 'partial'

		out: dict = {
			'text_assessed': text_prompt[:200],
			'ethical_guidelines': guidelines,
			'overall_risk_level': overall,
			'eu_ai_act_classification': tier,
			'eu_ai_act_obligations': string_list(result.get('eu_ai_act_obligations')),
			'nist_rmf_assessment': _nist_assessment(result.get('nist_rmf_assessment'), warnings),
			'guideline_assessments': _guideline_assessments(
				result.get('guideline_assessments'), guidelines, warnings,
			),
			'key_concerns': string_list(result.get('key_concerns')),
			'recommended_safeguards': string_list(result.get('recommended_safeguards')),
			'compliance_status': compliance,
			'requires_conformity_assessment': bool(
				result.get('requires_conformity_assessment', tier in ('unacceptable', 'high_risk'))
			),
			'audit_recommendations': string_list(result.get('audit_recommendations')),
			'frameworks_applied': ['EU AI Act 2024', 'NIST AI RMF 1.0', 'IEEE EAD'],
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
	'ethical_ai_governance_engine': {'description': 'Assesses ethical risks in AI systems against governance frameworks.',
	 'method': 'assess_ethical_risks',
	 'params': [{'name': 'text_prompt', 'type': 'str', 'required': True},
	            {'name': 'ethical_guidelines',
	             'type': 'list',
	             'required': False,
	             'default': ['privacy', 'fairness', 'transparency', 'accountability']}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.ethical_ai_governance_engine',
	 'class': 'EthicalAIGovernanceEngine',
	 'category': 'risk',
	 'builder': False,
	 'effects': 'write'},
}
