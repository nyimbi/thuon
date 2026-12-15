# capabilities/corporate_strategy.py
"""
Corporate strategy analysis grounded in a named framework from the strategy
catalog (110 frameworks extracted from the strategy-execution-platform
registry). The framework's own principles and limitations are put in the
prompt so the analysis follows the method instead of improvising.
"""

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from capabilities._strategy_catalog import framework_context, load_catalog, resolve_framework

_DEFAULT_FRAMEWORK = 'swot'


def _normalise_findings(raw, warnings: list[str]) -> list[dict]:
	findings: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'finding': item}
		if not isinstance(item, dict):
			continue
		text = str(item.get('finding') or item.get('title') or '').strip()
		if not text:
			warnings.append('finding dropped: no text')
			continue
		findings.append({
			'finding': text,
			'evidence': str(item.get('evidence') or ''),
			'implication': str(item.get('implication') or ''),
			'importance': int(clamp(item.get('importance'), 1, 5, default=3)),
		})
	return sorted(findings, key=lambda f: -f['importance'])


class CorporateStrategyAnalyst:
	def __init__(self, ai_engine: AIModel, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def analyse(
		self,
		company_context: str,
		framework: str = _DEFAULT_FRAMEWORK,
		industry: str = '',
		competitors: str = '',
		horizon_years: int = 3,
	) -> dict:
		require_text(company_context=company_context)
		warnings: list[str] = []
		entry = resolve_framework(framework, _DEFAULT_FRAMEWORK, warnings)
		horizon_years = int(clamp(horizon_years, 1, 10, default=3))

		warning_context = ''
		if self.search_engine is not None:
			try:
				results = self.search_engine.search(
					f"{industry or company_context[:60]} competitive strategy market", num_results=4,
				)
				warning_context = '\n'.join(
					f"- {r.get('title', '')}: {r.get('body', '')[:250]}" for r in results
				)
			except Exception as exc:
				warnings.append(f'search unavailable: {exc}')

		prompt = (
			f'You are a corporate strategy consultant applying the '
			f'{entry.get("name", "SWOT")} framework rigorously.\n\n'
			f'{framework_context(entry)}\n\n'
			f'Company context:\n{company_context[:3000]}\n'
			f'Industry: {industry or "not specified"}\n'
			f'Known competitors: {competitors or "not specified"}\n'
			f'Planning horizon: {horizon_years} years\n'
			+ (f'\nMarket context:\n{warning_context}\n' if warning_context else '')
			+ '\nReturn JSON with keys: summary, findings (list with: finding, evidence, '
			'implication, importance (1-5)), strategic_options (list with: option, rationale, '
			'risk), recommendations (list), limitations_to_watch (list).'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['summary', 'findings'],
			optional_keys=['strategic_options', 'recommendations', 'limitations_to_watch'],
		)
		warnings += list(result.get('warnings') or [])

		options = []
		for item in result.get('strategic_options') if isinstance(result.get('strategic_options'), list) else []:
			if isinstance(item, str):
				item = {'option': item}
			if not isinstance(item, dict):
				continue
			name = str(item.get('option') or '').strip()
			if not name:
				continue
			options.append({
				'option': name,
				'rationale': str(item.get('rationale') or ''),
				'risk': str(item.get('risk') or ''),
			})

		out: dict = {
			'framework': entry.get('id', _DEFAULT_FRAMEWORK),
			'framework_name': entry.get('name', ''),
			'framework_category': entry.get('category', ''),
			'summary': str(result.get('summary') or ''),
			'findings': _normalise_findings(result.get('findings'), warnings),
			'strategic_options': options,
			'recommendations': string_list(result.get('recommendations')),
			'limitations_to_watch': string_list(result.get('limitations_to_watch')),
			'horizon_years': horizon_years,
			'catalog_size': len(load_catalog()),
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
	'corporate_strategy': {'description': 'Corporate strategy analysis grounded in a named framework from the 110-framework '
	                'strategy catalog (SWOT, Porter, VRIO, BCG, GE-McKinsey, Ansoff, Blue Ocean, ...).',
	 'method': 'analyse',
	 'params': [{'name': 'company_context',
	             'type': 'str',
	             'required': True,
	             'description': 'Company situation, capabilities and position'},
	            {'name': 'framework',
	             'type': 'str',
	             'required': False,
	             'default': 'swot',
	             'description': 'Catalog framework id or short name'},
	            {'name': 'industry',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Industry context'},
	            {'name': 'competitors',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Known competitors'},
	            {'name': 'horizon_years',
	             'type': 'int',
	             'required': False,
	             'default': 3,
	             'description': 'Planning horizon in years (1-10)'}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.corporate_strategy',
	 'class': 'CorporateStrategyAnalyst',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
