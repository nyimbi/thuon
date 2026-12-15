# capabilities/talent_analytics_succession_forecaster.py

import json

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from core.data_handler import DatabaseHandler

_READINESS = ('ready_now', 'ready_1_2_years', 'ready_3_5_years', 'not_ready')
_RISK_LEVELS = ('low', 'medium', 'high', 'critical')


def _normalise_candidates(raw) -> tuple[list[dict], list[str]]:
	candidates: list[dict] = []
	warnings: list[str] = []
	seen: set[str] = set()
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'name': item}
		if not isinstance(item, dict):
			continue
		name = str(item.get('name') or item.get('id') or '').strip()
		if not name:
			warnings.append('candidate dropped: no name/id')
			continue
		if name.lower() in seen:
			warnings.append(f'duplicate candidate {name!r} dropped')
			continue
		seen.add(name.lower())
		readiness = str(item.get('readiness_level') or 'not_ready').lower().replace(' ', '_')
		if readiness not in _READINESS:
			warnings.append(f'{name}: unknown readiness_level {readiness!r} replaced with not_ready')
			readiness = 'not_ready'
		candidates.append({
			'name': name,
			'readiness_level': readiness,
			'strengths': string_list(item.get('strengths')),
			'development_gaps': string_list(item.get('development_gaps')),
			'estimated_readiness_date': str(item.get('estimated_readiness_date') or ''),
			'overall_score': clamp(item.get('overall_score'), 0, 100, default=0),
		})
	return candidates, warnings


class TalentAnalyticsSuccessionForecaster:
	def __init__(self, ai_engine: AIModel, data_handler: DatabaseHandler | None = None):
		self.ai_engine = ai_engine
		self.data_handler = data_handler

	def predict_succession_candidates(self, job_role: str, employee_data_table: str, criteria: list = ['performance_ratings', 'skill_scores', 'leadership_potential']) -> dict:
		require_text(job_role=job_role, employee_data_table=employee_data_table)
		criteria_list = string_list(criteria) or ['performance_ratings']
		warnings: list[str] = []

		employee_data: list = []
		if self.data_handler is None:
			warnings.append('no database handler configured; no employee data loaded')
		else:
			try:
				employee_data = self.data_handler.fetch_data(employee_data_table) or []
			except Exception as exc:
				warnings.append(f'failed to load employee data: {exc}')

		data_summary = json.dumps(employee_data[:10], indent=2, default=str) if employee_data else f"No data loaded from {employee_data_table}"
		criteria_str = ', '.join(criteria_list)

		prompt = (
			f"You are a talent analytics expert. Identify succession candidates for the role of {job_role}.\n\n"
			f"Evaluation criteria: {criteria_str}\n"
			f"Employee data sample: {data_summary}\n\n"
			f"Return JSON with keys: role, top_candidates (list, each with: name/id, readiness_level "
			f"(ready_now/ready_1_2_years/ready_3_5_years/not_ready), strengths (list), "
			f"development_gaps (list), estimated_readiness_date, overall_score (0-100)), "
			f"talent_pipeline_health, critical_gaps (list), development_recommendations (list), "
			f"succession_risk_level (low/medium/high/critical)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['top_candidates'],
			optional_keys=['critical_gaps', 'development_recommendations', 'succession_risk_level'],
		)
		warnings += list(result.get('warnings') or [])

		candidates, candidate_warnings = _normalise_candidates(result.get('top_candidates'))
		warnings += candidate_warnings
		ranked = sorted(candidates, key=lambda c: -c['overall_score'])

		risk = str(result.get('succession_risk_level') or 'medium').lower()
		if risk not in _RISK_LEVELS:
			warnings.append(f'unknown succession_risk_level {risk!r} replaced with medium')
			risk = 'medium'

		out: dict = {
			'role': job_role,
			'criteria': criteria_list,
			'top_candidates': ranked,
			'candidate_count': len(ranked),
			'ready_now_count': sum(1 for c in ranked if c['readiness_level'] == 'ready_now'),
			'talent_pipeline_health': str(result.get('talent_pipeline_health') or ''),
			'critical_gaps': string_list(result.get('critical_gaps')),
			'development_recommendations': string_list(result.get('development_recommendations')),
			'succession_risk_level': risk,
			'rows_analysed': len(employee_data),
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
	'talent_analytics_succession_forecaster': {'description': 'Predicts succession candidates using talent analytics and HR data.',
	 'method': 'predict_succession_candidates',
	 'params': [{'name': 'job_role', 'type': 'str', 'required': True},
	            {'name': 'employee_data_table', 'type': 'str', 'required': True},
	            {'name': 'criteria',
	             'type': 'list',
	             'required': False,
	             'default': ['performance_ratings', 'skill_scores', 'leadership_potential']}],
	 'deps': ['ai_engine', 'db_handler'],
	 'module': 'capabilities.talent_analytics_succession_forecaster',
	 'class': 'TalentAnalyticsSuccessionForecaster',
	 'category': 'hr',
	 'builder': False,
	 'effects': 'write'},
}
