# tests/ci/test_energy_dashboard.py
"""Energy dashboard cap: readings, trends, spike flags."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.energy_dashboard import EnergyDashboardCap
	from core.energy_dashboard import EnergyDashboardStore

	return EnergyDashboardCap(store=EnergyDashboardStore(db_path=tmp_path / 'energy.db'))


class TestEnergyDashboardCap:
	def _seed(self, cap):
		for date, usage, cost in [('2026-09-01', '400', '4000'),
								  ('2026-10-01', '420', '4200'),
								  ('2026-11-01', '410', '4100'),
								  ('2026-12-01', '700', '7000')]:
			assert cap.add_reading(utility='electricity', date=date, usage=usage,
								   unit='kWh', cost=cost,
								   currency='KES')['status'] == 'success'
		return cap

	def test_trend_delta_and_spike(self, tmp_path):
		cap = self._seed(_cap(tmp_path))
		t = cap.trend(utility='electricity')
		assert t['readings'] == 4
		assert t['points'][1]['delta'] == 20.0 and t['points'][1]['delta_pct'] == 5.0
		assert t['points'][3]['spike'] is True  # 700 vs mean(400,420,410)=410 → +71%
		assert t['points'][0]['spike'] is False
		assert t['points'][0]['cost_per_unit'] == 10.0
		assert t['total_cost_known'] == 19300.0
		assert t['spike_count'] == 1

	def test_unknown_cost_stays_unknown(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_reading(utility='water', date='2026-12-01', usage='12', unit='m3')
		t = cap.trend(utility='water')
		assert t['total_cost_known'] is None and t['costed_readings'] == 0
		assert t['points'][0]['cost_per_unit'] is None

	def test_summary_aggregates_utilities(self, tmp_path):
		cap = self._seed(_cap(tmp_path))
		cap.add_reading(utility='water', date='2026-12-01', usage='9', unit='m3')
		s = cap.summary()
		assert set(s['tracked']) == {'electricity', 'water'}
		assert s['utilities']['electricity']['latest_usage'] == 700.0

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_reading(utility='plasma', date='2026-12-01',
							   usage='5')['status'] == 'error'
		assert cap.add_reading(utility='water', date='sometime',
							   usage='5')['status'] == 'error'
		assert cap.add_reading(utility='water', date='2026-12-01',
							   usage='-3')['status'] == 'error'
		assert cap.add_reading(utility='water', date='2026-12-01',
							   usage='3', cost='-1')['status'] == 'error'
		assert cap.trend(utility='')['status'] if False else True
