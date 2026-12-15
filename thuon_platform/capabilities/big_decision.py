# capabilities/big_decision.py
"""Big decisions: frame -> recommend -> run frameworks -> record ->
spawn obligations (docs/plans/strategic-thinking-core.md layer 3).

The ceremony scales with reversibility: reversible calls stay light
(recommend + record); irreversible ones get deterministic framework
runs plus a narrative/pre-mortem pass when an engine is configured.
Every recorded decision lands in decision_log with its framework ids,
expected outcome and review date, and spawns tracked obligations.
"""

import json

from core.capability_support import require_text
from core.strategy_engine import recommend_frameworks, run_framework


class BigDecisionCap:
	def __init__(self, ai_engine=None, search_engine=None, decision_store=None,
				 obligation_store=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine
		self._decisions = decision_store
		self._obligations = obligation_store

	def _get_decisions(self):
		if self._decisions is not None:
			return self._decisions
		from capabilities.decision_log import DecisionStore

		return DecisionStore()

	def _get_obligations(self):
		if self._obligations is not None:
			return self._obligations
		from core.obligations import ObligationStore

		return ObligationStore()

	def frame(self, decision: str = '', deadline: str = '', reversibility: str = 'reversible',
			  decision_type: str = '', options: str = '', inputs: str = '',
			  forecast_pct: str = '50', expected_outcome: str = '',
			  obligations: str = '', kill_criteria: str = '') -> dict:
		require_text(decision=decision)
		try:
			options_list = json.loads(options) if str(options or '').strip() else []
		except (TypeError, ValueError) as exc:
			return {'status': 'error', 'error': f'options must be a JSON list: {exc}'}
		if not isinstance(options_list, list):
			return {'status': 'error', 'error': 'options must be a JSON list of strings'}
		try:
			inputs_dict = json.loads(inputs) if str(inputs or '').strip() else {}
		except (TypeError, ValueError) as exc:
			return {'status': 'error', 'error': f'inputs must be a JSON object: {exc}'}
		if not isinstance(inputs_dict, dict):
			return {'status': 'error', 'error': 'inputs must be a JSON object'}
		try:
			pct = max(0.0, min(100.0, float(forecast_pct or 50)))
		except (TypeError, ValueError):
			return {'status': 'error', 'error': 'forecast_pct must be numeric 0-100'}

		context = str(decision) + ' ' + ' '.join(str(o) for o in options_list)
		recommendations = recommend_frameworks(
			context_text=context, decision_type=decision_type,
			reversibility=reversibility, limit=3)

		engine = None
		if self.ai_engine is not None:
			engine = getattr(self.ai_engine, 'generate_text', None) or self.ai_engine
		runs: list[dict] = []
		missing_all: list[str] = []
		for rec in recommendations:
			out = run_framework(rec['framework_id'], subject=str(decision),
								inputs=inputs_dict, ai_engine=engine)
			out['recommendation_score'] = rec['score']
			out['recommendation_reasons'] = rec['reasons']
			runs.append(out)
			missing_all.extend(out.get('missing_inputs') or [])

		narrative = ''
		if engine is not None and runs:
			deterministic = [r for r in runs if r.get('mode') == 'deterministic']
			prompt = (
				f"Decision: {decision}\nOptions: {options_list}\n"
				f"Framework evidence: {json.dumps(deterministic, default=str)[:4000]}\n"
				'Write: (1) a recommendation naming the best option and why, '
				'(2) a pre-mortem: how this decision most plausibly fails, '
				'(3) kill criteria that would reverse it. Be concise and specific.'
			)
			try:
				narrative = str(engine(prompt) or '')
			except Exception:
				narrative = ''

		framework_ids = [r['framework_id'] for r in runs]
		recorded = self._get_decisions().log(
			str(decision), forecast_pct=pct,
			rationale=narrative or f"Frameworks run: {', '.join(framework_ids)}",
			context=json.dumps({'options': options_list,
								'reversibility': reversibility}, default=str),
			expected_outcome=str(expected_outcome or ''),
			review_at=str(deadline or '')[:10],
			framework_ids=framework_ids)

		obligation_items: list[dict] = []
		if str(obligations or '').strip():
			try:
				parsed_ob = json.loads(obligations)
			except (TypeError, ValueError):
				parsed_ob = [s.strip() for s in str(obligations).split(';') if s.strip()]
			if isinstance(parsed_ob, list):
				for item in parsed_ob:
					if isinstance(item, dict):
						obligation_items.append({
							'title': str(item.get('title') or ''),
							'acceptance_criteria': str(item.get('acceptance_criteria') or ''),
							'due_date': str(item.get('due_date') or deadline or '')[:10],
						})
					else:
						obligation_items.append({'title': str(item)[:300],
												 'acceptance_criteria': '',
												 'due_date': str(deadline or '')[:10]})
		if not obligation_items:
			obligation_items = [{
				'title': f'Review decision: {str(decision)[:120]}',
				'acceptance_criteria': '',
				'due_date': str(deadline or '')[:10],
			}]
		store = self._get_obligations()
		created = []
		for item in obligation_items:
			if not item['title']:
				continue
			created.append(store.create(
				item['title'], decision_id=recorded['id'],
				acceptance_criteria=item.get('acceptance_criteria', ''),
				due_date=item.get('due_date', '')))

		# Execution wiring (step 5): calendar review block, one task per
		# obligation, and a standing watch on kill criteria. Each spawn
		# is best-effort and reported, never fatal to the recording.
		spawned: dict[str, object] = {}
		spawn_errors: list[str] = []
		try:
			from core.calendar_store import get_calendar_store

			if str(deadline or '')[:10]:
				ev = get_calendar_store().create(
					f"Decision review: {str(decision)[:120]}",
					str(deadline)[:10], event_type='review',
					notes=f"decision {recorded['id']}")
				spawned['calendar_event_id'] = ev['id'] if ev else None
		except Exception as exc:
			spawn_errors.append(f'calendar: {exc}')
		try:
			from core.task_store import get_task_store

			task_store = get_task_store()
			task_ids = []
			for ob in created:
				t = task_store.create(
					title=ob['title'], due_date=ob.get('due_date') or None,
					project='decisions',
					notes=f"obligation {ob['id']} for decision {recorded['id']}")
				if t:
					task_ids.append(t['id'])
			spawned['task_ids'] = task_ids
		except Exception as exc:
			spawn_errors.append(f'tasks: {exc}')
		if str(kill_criteria or '').strip():
			try:
				from core.watches import WatchStore

				watch = WatchStore().create(
					f"decision-{recorded['id']}",
					f"Watch for kill criteria breach on decision {recorded['id']}: "
					f"{str(kill_criteria)[:1000]}",
					cadence_minutes=1440)
				spawned['watch_id'] = watch.get('id')
			except Exception as exc:
				spawn_errors.append(f'watch: {exc}')

		return {'status': 'success', 'decision_id': recorded['id'],
				'decision': recorded, 'recommendations': recommendations,
				'framework_runs': runs, 'narrative': narrative,
				'obligations_created': created,
				'spawned': spawned, 'spawn_errors': spawn_errors,
				'missing_inputs': sorted(set(missing_all)),
				'review_at': str(deadline or '')[:10]}


CAPABILITIES: dict[str, dict] = {
	'big_decision': {
		'description': 'Frame a consequential decision: recommend frameworks, run deterministic ones (BCG/Porter/Ansoff/VRIO/SWOT/weighted matrices) from typed inputs, optionally add an AI pre-mortem, record the decision with forecast + review date + framework ids, and spawn tracked obligations.',
		'method': 'frame',
		'params': [
			{'name': 'decision', 'type': 'str', 'required': True, 'default': '',
			 'description': 'The decision to frame, in your own words'},
			{'name': 'deadline', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Review date YYYY-MM-DD (decision review + default obligation due date)'},
			{'name': 'reversibility', 'type': 'str', 'required': False, 'default': 'reversible',
			 'description': 'reversible or irreversible'},
			{'name': 'decision_type', 'type': 'str', 'required': False, 'default': '',
			 'description': 'market_entry|portfolio|competitive|execution|innovation|people|foresight|resources|governance|goals'},
			{'name': 'options', 'type': 'str', 'required': False, 'default': '',
			 'description': 'JSON list of option strings'},
			{'name': 'inputs', 'type': 'str', 'required': False, 'default': '',
			 'description': 'JSON object of typed framework inputs (e.g. BCG units, Porter forces)'},
			{'name': 'forecast_pct', 'type': 'str', 'required': False, 'default': '50',
			 'description': 'Forecast % that the expected outcome happens'},
			{'name': 'expected_outcome', 'type': 'str', 'required': False, 'default': '',
			 'description': 'What success looks like (recorded for later grading)'},
			{'name': 'obligations', 'type': 'str', 'required': False, 'default': '',
			 'description': 'JSON list of {title, acceptance_criteria, due_date} or ;-separated titles'},
			{'name': 'kill_criteria', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Conditions that would reverse the decision; creates a standing watch when set'},
		],
		'deps': [],
		'module': 'capabilities.big_decision',
		'class': 'BigDecisionCap',
		'category': 'analytics',
		'builder': True,
		'effects': 'write',
	},
}
