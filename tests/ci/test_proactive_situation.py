# tests/ci/test_proactive_situation.py
"""Proactive scan findings surface as situation_picture candidates."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def test_latest_scan_findings_become_candidates(tmp_path, monkeypatch):
	import core.proactive_scan as ps_mod
	from capabilities.situation_picture import _signals
	from core.proactive_scan import ProactiveScanStore

	store = ProactiveScanStore(db_path=tmp_path / 'scan.db')
	store.record_run([
		{'kind': 'bill_overdue', 'severity': 'high',
		 'message': 'Rent overdue', 'source': 'bills'},
		{'kind': 'inbox_new', 'severity': 'info',
		 'message': '3 untriaged', 'source': 'inbox'},
	])
	monkeypatch.setattr(ps_mod, 'ProactiveScanStore', lambda: store)

	candidates, _watermarks = _signals(24)
	kinds = {c['kind'] for c in candidates}
	assert 'proactive_bill_overdue' in kinds
	assert 'proactive_inbox_new' in kinds
	high = next(c for c in candidates if c['kind'] == 'proactive_bill_overdue')
	assert high['priority'] == 85
	assert 'Rent overdue' in high['message']
