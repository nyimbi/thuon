# interfaces/route_modules/strategy_routes.py
"""Strategy domain routes: framework catalog browser, run-a-framework,
decisions board (docs/plans/strategic-thinking-core.md step 4)."""

from flask import Blueprint, jsonify, render_template, request

strategy_bp = Blueprint('strategy', __name__)


def _board_data() -> dict:
	from capabilities.decision_log import DecisionStore
	from core.obligations import ObligationStore

	obl = ObligationStore()
	obl.sweep_lapsed(__import__('datetime').date.today().isoformat())
	decisions = DecisionStore().list(status='open', limit=50)
	compliance = obl.compliance()
	lapsed = [o for o in obl.open_obligations()
			  if o.get('due_date') and str(o['due_date']) < __import__('datetime').date.today().isoformat()]
	return {
		'decisions': decisions,
		'obligations_open': obl.open_obligations(),
		'obligations_overdue': lapsed,
		'compliance': compliance,
	}


@strategy_bp.route('/strategy')
def strategy_page():
	from capabilities._strategy_catalog import load_catalog

	catalog = load_catalog()
	frameworks = sorted(catalog.values(), key=lambda e: (e.get('category', ''),
														 e.get('name', '')))
	return render_template('strategy.html', frameworks=frameworks,
						   board=_board_data())


@strategy_bp.route('/api/strategy/board')
def strategy_board():
	return jsonify({'status': 'success', **_board_data()})


@strategy_bp.route('/api/strategy/recommend', methods=['POST'])
def strategy_recommend():
	from core.strategy_engine import recommend_frameworks

	payload = request.get_json(silent=True) or {}
	results = recommend_frameworks(
		context_text=str(payload.get('context') or ''),
		decision_type=str(payload.get('decision_type') or ''),
		reversibility=str(payload.get('reversibility') or 'reversible'),
		limit=int(payload.get('limit') or 5))
	return jsonify({'status': 'success', 'frameworks': results, 'count': len(results)})


@strategy_bp.route('/api/strategy/run', methods=['POST'])
def strategy_run():
	from core.strategy_engine import run_framework

	payload = request.get_json(silent=True) or {}
	inputs = payload.get('inputs') or {}
	if not isinstance(inputs, dict):
		return jsonify({'status': 'error', 'error': 'inputs must be an object'}), 400
	engine = None
	try:
		from .context import ctx

		svc = ctx.get_services() or {}
		engine = svc.get('ai_engine')
	except Exception:
		engine = None
	out = run_framework(str(payload.get('framework') or ''),
						subject=str(payload.get('subject') or ''),
						inputs=inputs, ai_engine=engine)
	return jsonify(out)
