# capabilities/regulatory_change_manager.py

import datetime as _dt

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call
from core.search_engine import SearchEngine

_IMPACT_LEVELS = ('low', 'medium', 'high', 'critical')


class RegulatoryChangeManager:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def monitor_regulatory_changes(self, industry: str, region: str, keywords: list = ['regulation', 'compliance']) -> dict:
		require_text(industry=industry, region=region)
		kw = string_list(keywords) or ['regulation']
		warnings: list[str] = []

		context = ''
		try:
			results = self.search_engine.search(
				f"{industry} regulatory changes {region} {' '.join(kw)}", num_results=5,
			)
			context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:300]}" for r in results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		prompt = (
			f"You are a regulatory compliance expert. Analyze regulatory changes for the following context.\n\n"
			f"Industry: {industry}\nRegion: {region}\nKeywords: {kw}\n\n"
			f"Recent regulatory news:\n{context}\n\n"
			f"Return JSON with keys: regulatory_summary, recent_changes (list with: regulation_name, "
			f"effective_date (YYYY-MM-DD), impact_level (low/medium/high/critical), description, "
			f"required_actions (list)), compliance_deadlines (list), risk_areas (list), "
			f"recommended_actions (list), monitoring_frequency."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['recent_changes'],
			optional_keys=['risk_areas', 'recommended_actions', 'monitoring_frequency'],
		)
		warnings += list(result.get('warnings') or [])

		changes: list[dict] = []
		for item in result.get('recent_changes') if isinstance(result.get('recent_changes'), list) else []:
			if not isinstance(item, dict):
				continue
			name = str(item.get('regulation_name') or '').strip()
			if not name:
				warnings.append('dropped regulatory change without a regulation_name')
				continue
			raw_date = str(item.get('effective_date') or '').strip()
			effective = ''
			if raw_date:
				try:
					effective = _dt.date.fromisoformat(raw_date).isoformat()
				except ValueError:
					warnings.append(f'{name}: invalid effective_date {raw_date!r} cleared')
			impact = str(item.get('impact_level') or 'medium').lower()
			if impact not in _IMPACT_LEVELS:
				warnings.append(f'{name}: unknown impact_level {impact!r} replaced with medium')
				impact = 'medium'
			changes.append({
				'regulation_name': name,
				'effective_date': effective,
				'impact_level': impact,
				'description': str(item.get('description') or ''),
				'required_actions': string_list(item.get('required_actions')),
			})
		# Dated changes first, soonest first; undated changes last.
		changes.sort(key=lambda c: (c['effective_date'] == '', c['effective_date']))

		out: dict = {
			'industry': industry,
			'region': region,
			'keywords': kw,
			'regulatory_summary': str(result.get('regulatory_summary') or ''),
			'recent_changes': changes,
			# Deadlines are derived from the dated changes, not trusted from the model.
			'compliance_deadlines': [
				{'regulation_name': c['regulation_name'], 'effective_date': c['effective_date']}
				for c in changes if c['effective_date']
			],
			'risk_areas': string_list(result.get('risk_areas')),
			'recommended_actions': string_list(result.get('recommended_actions')),
			'monitoring_frequency': str(result.get('monitoring_frequency') or 'monthly'),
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
	'regulatory_change_manager': {'description': 'Monitors regulatory changes and assesses business impact.',
	 'method': 'monitor_regulatory_changes',
	 'params': [{'name': 'industry', 'type': 'str', 'required': True},
	            {'name': 'region', 'type': 'str', 'required': True},
	            {'name': 'keywords',
	             'type': 'list',
	             'required': False,
	             'default': ['regulation', 'compliance']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.regulatory_change_manager',
	 'class': 'RegulatoryChangeManager',
	 'category': 'risk',
	 'builder': False,
	 'effects': 'write'},
}
