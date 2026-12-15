# capabilities/LegalComplianceOfficer.py

import json
from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, structured_call
from core.llm_utils import extract_json
from core.search_engine import SearchEngine

_RISK_RATINGS = ('low', 'medium', 'high', 'critical')


def _risk_rating(value) -> str:
	rating = str(value or 'medium').lower()
	return rating if rating in _RISK_RATINGS else 'medium'

_CHUNK_SIZE   = 2500
_CHUNK_OVERLAP = 300


def _chunk_text(text: str, size: int = _CHUNK_SIZE, overlap: int = _CHUNK_OVERLAP) -> list[str]:
	"""Split text into overlapping chunks so no clause is cut mid-analysis."""
	if len(text) <= size:
		return [text]
	chunks = []
	start = 0
	while start < len(text):
		end = min(start + size, len(text))
		chunks.append(text[start:end])
		start += size - overlap
	return chunks


class LegalComplianceOfficer:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def review_contract_for_compliance(
		self,
		contract_text: str,
		compliance_standards: list = ['GDPR', 'CCPA', 'HIPAA'],
	) -> dict:
		require_text(contract_text=contract_text)
		if not isinstance(compliance_standards, list) or not compliance_standards:
			compliance_standards = ['GDPR', 'CCPA', 'HIPAA']
		standards_str = ', '.join(compliance_standards)
		web_results = self.search_engine.search(
			f"contract compliance {standards_str} requirements legal checklist", num_results=4
		)
		reference_context = '\n'.join(
			f"- {r.get('title','')}: {r.get('body','')[:250]}" for r in web_results
		)

		chunks = _chunk_text(contract_text)
		per_chunk_gaps: list[list] = []
		per_chunk_problems: list[list] = []
		chunks_failed: list[int] = []

		for i, chunk in enumerate(chunks):
			chunk_prompt = (
				f"You are a legal compliance officer. Review the following contract excerpt "
				f"(part {i+1} of {len(chunks)}) for compliance with {standards_str}.\n\n"
				f"Contract excerpt:\n{chunk}\n\n"
				f"Compliance references:\n{reference_context}\n\n"
				f"Return JSON with keys: "
				f"gaps (list with: clause, issue, severity, recommendation), "
				f"problematic_clauses (list with: clause_excerpt, issue, recommendation)."
			)
			chunk_response = self.ai_engine.generate_text(chunk_prompt)
			chunk_data = extract_json(chunk_response)
			if not isinstance(chunk_data, dict):
				chunks_failed.append(i)
				continue
			per_chunk_gaps.extend(chunk_data.get('gaps') or [])
			per_chunk_problems.extend(chunk_data.get('problematic_clauses') or [])

		# Final synthesis across all chunks
		merged_gaps    = json.dumps(per_chunk_gaps[:30], indent=2)
		merged_problems = json.dumps(per_chunk_problems[:20], indent=2)
		summary_prompt = (
			f"You are a legal compliance officer. Synthesize these compliance findings from a full contract review.\n\n"
			f"Standards: {standards_str}\n"
			f"Contract length: {len(contract_text)} characters across {len(chunks)} sections.\n\n"
			f"Gaps found:\n{merged_gaps}\n\n"
			f"Problematic clauses:\n{merged_problems}\n\n"
			f"Return JSON with keys: overall_compliance_score (0-100), "
			f"standards_analysis (object per standard with: compliant (bool), score, gaps (list)), "
			f"risk_areas (list with: area, risk_level, description), "
			f"missing_clauses (list with: clause_name, why_required, suggested_language), "
			f"problematic_clauses (list), recommended_changes (list), "
			f"legal_risk_rating (low/medium/high/critical), requires_legal_counsel (bool), summary."
		)
		result = structured_call(
			self.ai_engine, summary_prompt,
			required_keys=['overall_compliance_score', 'standards_analysis'],
			optional_keys=['risk_areas', 'missing_clauses', 'problematic_clauses',
			               'recommended_changes', 'summary'],
		)
		review: dict = {
			'overall_compliance_score': clamp(result.get('overall_compliance_score'), 0, 100, default=0),
			'standards_analysis':       result.get('standards_analysis') or {},
			'risk_areas':               result.get('risk_areas') or [],
			'missing_clauses':          result.get('missing_clauses') or [],
			'problematic_clauses':      result.get('problematic_clauses') or per_chunk_problems[:20],
			'recommended_changes':      result.get('recommended_changes') or [],
			'legal_risk_rating':        _risk_rating(result.get('legal_risk_rating')),
			'requires_legal_counsel':   bool(result.get('requires_legal_counsel', True)),
			'summary':                  result.get('summary') or '',
			'standards':                compliance_standards,
			'chunks_analyzed':          len(chunks),
			'chunks_failed':            chunks_failed,
			'contract_length':          len(contract_text),
			'status':                   'success' if result.get('status') == 'success' else 'degraded',
			'warnings':                 list(result.get('warnings') or []) + (
				[f'{len(chunks_failed)} section(s) could not be parsed'] if chunks_failed else []
			),
		}
		if result.get('status') == 'degraded':
			review['raw_response'] = result.get('raw_response', '')
		return review


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'legal_compliance_officer': {'description': 'Reviews contracts for GDPR, CCPA, HIPAA, and other compliance gaps.',
	 'method': 'review_contract_for_compliance',
	 'params': [{'name': 'contract_text', 'type': 'str', 'required': True},
	            {'name': 'compliance_standards',
	             'type': 'list',
	             'required': False,
	             'default': ['GDPR', 'CCPA', 'HIPAA']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.LegalComplianceOfficer',
	 'class': 'LegalComplianceOfficer',
	 'category': 'risk',
	 'builder': False,
	 'effects': 'write'},
}
