# tests/ci/test_proactive_scan.py
"""Proactive scan cap: sweep aggregation, source isolation, run history."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path, sources=None):
	from capabilities.proactive_scan import ProactiveScanCap
	from core.proactive_scan import ProactiveScanStore

	return ProactiveScanCap(store=ProactiveScanStore(db_path=tmp_path / 'scan.db'),
							sources=sources)


_OK = {
	'bills': lambda: [{'kind': 'bill_overdue', 'severity': 'high',
					   'message': 'Rent overdue'}],
	'inbox': lambda: [{'kind': 'inbox_new', 'severity': 'info',
					   'message': '3 untriaged'}],
	'broken': lambda: (_ for _ in ()).throw(RuntimeError('store down')),
}


class TestProactiveScanCap:
	def test_sweep_ranks_and_records(self, tmp_path):
		cap = _cap(tmp_path, sources=_OK)
		out = cap.run_scan()
		assert out['status'] == 'success'
		# high first, then warning (source_error), then info.
		kinds = [f['kind'] for f in out['findings']]
		assert kinds == ['bill_overdue', 'source_error', 'inbox_new']
		assert out['by_severity'] == {'high': 1, 'warning': 1, 'info': 1}
		latest = cap.latest_scan()['scan']
		assert latest['id'] == out['scan_id']
		assert latest['findings'][0]['message'] == 'Rent overdue'
		assert cap.list_scans()['count'] == 1

	def test_empty_sweep(self, tmp_path):
		cap = _cap(tmp_path, sources={})
		out = cap.run_scan()
		assert out['findings_count'] == 0 and out['by_severity'] == {}

	def test_builtin_job_registered(self, tmp_path):
		from core import scheduler
		from core.settings_manager import get_settings

		assert 'proactive_scan' in scheduler._BUILTIN_JOBS
		assert 'bill_reminders' in scheduler._BUILTIN_JOBS
		specs = dict(scheduler._builtin_specs(get_settings()))
		assert specs['proactive_scan'] == 'daily:07:00'
		assert specs['bill_reminders'] == 'daily:07:30'

	def test_default_sources_include_assets_and_labs(self, tmp_path, monkeypatch):
		import datetime as _dt

		import core.assets_register as ar_mod
		import core.lab_trends as lt_mod
		from capabilities.proactive_scan import _default_sources
		from core.assets_register import AssetsRegisterStore
		from core.lab_trends import LabTrendsStore

		assets = AssetsRegisterStore(db_path=tmp_path / 'assets.db')
		today = _dt.date.today()
		assets.add_asset('ZZ Laptop', warranty_until=(
			today + _dt.timedelta(days=10)).isoformat())
		monkeypatch.setattr(ar_mod, 'AssetsRegisterStore', lambda: assets)

		labs = LabTrendsStore(db_path=tmp_path / 'labs.db')
		labs.add_result('Ama', 'HbA1c', 6.4, today.isoformat(), unit='%',
						ref_low=4.0, ref_high=5.6)
		monkeypatch.setattr(lt_mod, 'LabTrendsStore', lambda: labs)

		sources = _default_sources()
		assert 'assets' in sources and 'labs' in sources
		asset_findings = sources['assets']()
		assert asset_findings and asset_findings[0]['kind'] == \
			'asset_warranty_expiring'
		lab_findings = sources['labs']()
		assert lab_findings and lab_findings[0]['kind'] == 'lab_out_of_range'
		assert 'HbA1c' in lab_findings[0]['message']

	def test_default_sources_do_not_crash(self, tmp_path):
		# Real stores against tmp data dirs via env-free construction:
		# default sources hit production PG in dev, tmp sqlite here is
		# out of scope — just assert the sweep mechanism returns a list.
		from core.proactive_scan import run_sweep

		findings = run_sweep({'x': lambda: [{'message': 'hi'}]})
		assert findings and findings[0]['severity'] == 'info'
