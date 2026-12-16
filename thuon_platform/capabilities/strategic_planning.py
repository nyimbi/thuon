# capabilities/strategic_planning.py
"""
Strategic planning grounded in a named framework from the strategy catalog
(Hoshin Kanri, Balanced Scorecard, 4DX, EOS/Traction, ...). Turns a strategy
into cascaded objectives with measurable KPIs, initiatives and a review
cadence — the bridge from analysis to execution.
"""

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from capabilities._strategy_catalog import framework_context, resolve_framework

_DEFAULT_FRAMEWORK = 'hoshin-kanri'
_CADENCES = ('weekly', 'monthly', 'quarterly', 'annual')


def _normalise_objectives(raw, warnings: list[str]) -> list[dict]:
	out: list[dict] = []
	seen: set[str] = set()
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'objective': item}
		if not isinstance(item, dict):
			continue
		name = str(item.get('objective') or item.get('name') or '').strip()
		if not name:
			warnings.append('objective dropped: no name')
			continue
		if name.lower() in seen:
			warnings.append(f'duplicate objective {name!r} dropped')
			continue
		seen.add(name.lower())

		kpis = []
		for kpi in item.get('kpis') or []:
			if isinstance(kpi, dict) and str(kpi.get('name') or '').strip():
				kpis.append({
					'name': str(kpi['name']),
					'target': clamp(kpi.get('target'), 0, 1e12, default=0),
					'unit': str(kpi.get('unit') or ''),
					'baseline': clamp(kpi.get('baseline'), 0, 1e12, default=0),
				})
		out.append({
			'objective': name,
			'level': str(item.get('level') or 'company'),
			'parent_objective': str(item.get('parent_objective') or ''),
			'owner': str(item.get('owner') or ''),
			'kpis': kpis,
			'initiatives': string_list(item.get('initiatives')),
		})
	return out


class StrategicPlanner:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def plan(
		self,
		strategy_context: str,
		framework: str = _DEFAULT_FRAMEWORK,
		horizon_months: int = 12,
		objectives: list | None = None,
	) -> dict:
		require_text(strategy_context=strategy_context)
		warnings: list[str] = []
		entry = resolve_framework(framework, _DEFAULT_FRAMEWORK, warnings)
		horizon_months = int(clamp(horizon_months, 1, 60, default=12))
		given = string_list(objectives)

		prompt = (
			f'You are a strategic planning consultant applying the '
			f'{entry.get("name", "Hoshin Kanri")} framework rigorously.\n\n'
			f'{framework_context(entry)}\n\n'
			f'Strategy context:\n{strategy_context[:3000]}\n'
			f'Planning horizon: {horizon_months} months\n'
			+ (f'Pre-agreed objectives to cascade: {given}\n' if given else '')
			+ '\nReturn JSON with keys: vision, objectives (list with: objective, level '
			'(company/team/individual), parent_objective, owner, kpis (list with: name, '
			'target, unit, baseline), initiatives (list)), review_cadence '
			'(weekly/monthly/quarterly/annual), catchball_notes (list), risks (list).'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['objectives'],
			optional_keys=['vision', 'review_cadence', 'catchball_notes', 'risks'],
		)
		warnings += list(result.get('warnings') or [])
		objectives_out = _normalise_objectives(result.get('objectives'), warnings)

		cadence = str(result.get('review_cadence') or 'monthly').lower()
		if cadence not in _CADENCES:
			warnings.append(f'unknown review_cadence {cadence!r} replaced with monthly')
			cadence = 'monthly'

		out: dict = {
			'framework': entry.get('id', _DEFAULT_FRAMEWORK),
			'framework_name': entry.get('name', ''),
			'vision': str(result.get('vision') or ''),
			'horizon_months': horizon_months,
			'objectives': objectives_out,
			'objective_count': len(objectives_out),
			'review_cadence': cadence,
			'catchball_notes': string_list(result.get('catchball_notes')),
			'risks': string_list(result.get('risks')),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out

	def forecast_objectives(self, objectives_spec: str = '', today: str = '') -> dict:
		"""Deterministic pace forecast per objective/KPI (no LLM).

		Spec: 'Name|start|current|target|start_date|due_date;…' —
		decreasing targets (e.g. churn) are handled by span sign.
		Param named objectives_spec: 'objectives' is the default
		method's list param and would be coerced by dispatch.
		"""
		require_text(objectives_spec=objectives_spec)
		import datetime as _dt

		from core.okr_forecast import forecast_items, parse_objectives

		try:
			day = _dt.date.fromisoformat(str(today)[:10]) if str(today or '').strip() \
				else _dt.date.today()
			items = parse_objectives(str(objectives_spec))
			if not items:
				return {'status': 'error', 'error': 'no objectives parsed from spec'}
			out = forecast_items(items, today=day)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'strategic_planning': {'description': 'Strategic planning grounded in a named framework from the strategy catalog '
	                '(Hoshin Kanri, Balanced Scorecard, 4DX, EOS/Traction). Cascaded objectives with '
	                'measurable KPIs and a review cadence.',
	 'method': 'plan',
	 'params': [{'name': 'strategy_context',
	             'type': 'str',
	             'required': True,
	             'description': 'Agreed strategy and situation to plan from'},
	            {'name': 'framework',
	             'type': 'str',
	             'required': False,
	             'default': 'hoshin-kanri',
	             'description': 'Catalog framework id or short name'},
	            {'name': 'horizon_months',
	             'type': 'int',
	             'required': False,
	             'default': 12,
	             'description': 'Planning horizon in months (1-60)'},
	            {'name': 'objectives',
	             'type': 'list',
	             'required': False,
	             'default': [],
	             'description': 'Pre-agreed objectives to cascade'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.strategic_planning',
	 'class': 'StrategicPlanner',
	 'category': 'strategy',
	 'builder': True,
	 'effects': 'write',
	 'method_effects': {'forecast_objectives': 'read'}},
}
