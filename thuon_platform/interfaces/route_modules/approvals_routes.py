# interfaces/route_modules/approvals_routes.py
"""Approvals page + API routes (extracted from web_app.py)."""

from flask import Blueprint, jsonify, render_template, request

approvals_bp = Blueprint('approvals', __name__)


@approvals_bp.route('/approvals')
def approvals_page():
	from core.approvals import get_approval_store

	store = get_approval_store()
	return render_template('approvals.html', pending=store.pending(), recent=store.recent(limit=20))

@approvals_bp.route('/api/approvals', methods=['GET'])
def approvals_list():
	from core.approvals import get_approval_store

	store = get_approval_store()
	return jsonify({'pending': store.pending(), 'recent': store.recent(limit=20)})

@approvals_bp.route('/api/approvals/<approval_id>/decision', methods=['POST'])
def approval_decide(approval_id: str):
	from core.approvals import get_approval_store

	body = request.get_json(force=True, silent=True) or {}
	approve = body.get('approve', body.get('approved'))
	if approve is None:
		return jsonify({'error': 'expected {"approve": true|false}'}), 400
	ok = get_approval_store().decide(approval_id, bool(approve))
	if not ok:
		return jsonify({'error': f'unknown or already-decided approval {approval_id!r}'}), 404
	return jsonify({'decided': True, 'approval_id': approval_id, 'approve': bool(approve)})
