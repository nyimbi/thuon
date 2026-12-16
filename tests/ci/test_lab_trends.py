# tests/ci/test_lab_trends.py
"""Lab trends cap: series, trend stats, range flags."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.lab_trends import LabTrendsCap
	from core.lab_trends import LabTrendsStore

	return LabTrendsCap(store=LabTrendsStore(db_path=tmp_path / 'labs.db'))


class TestLabTrendsCap:
	def _seed(self, cap):
		for date, val in [('2026-03-01', '5.9'), ('2026-06-01', '6.1'),
						  ('2026-12-01', '6.4')]:
			assert cap.add_result(person='Ama', test_name='HbA1c', value=val,
								  date=date, unit='%', ref_low='4.0',
								  ref_high='5.6')['status'] == 'success'
		return cap

	def test_trend_stats_and_flag(self, tmp_path):
		cap = self._seed(_cap(tmp_path))
		t = cap.trend(person='Ama', test_name='hba1c')
		assert t['readings'] == 3
		assert t['first'] == 5.9 and t['latest'] == 6.4
		assert t['delta_first_to_latest'] == 0.5
		assert t['latest_flag'] == 'high'  # 6.4 > ref_high 5.6
		assert t['min'] == 5.9 and t['max'] == 6.4

	def test_out_of_range_and_unknown(self, tmp_path):
		cap = self._seed(_cap(tmp_path))
		cap.add_result(person='Ama', test_name='Vitamin D', value='30',
					   date='2026-12-01', unit='ng/mL')  # no range recorded
		out = cap.out_of_range(person='Ama')
		assert [t['test_name'] for t in out['tests']] == ['HbA1c']
		tests = {t['test_name']: t for t in cap.list_tests(person='ama')['tests']}
		assert tests['Vitamin D']['latest_flag'] == 'unknown'

	def test_in_range(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_result(person='Kofi', test_name='Cholesterol', value='180',
					   date='2026-12-01', ref_low='125', ref_high='200')
		assert cap.trend(person='Kofi', test_name='Cholesterol')[
			'latest_flag'] == 'in_range'
		assert cap.out_of_range(person='Kofi')['count'] == 0

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_result(person='A', test_name='X', value='positive',
							  date='2026-12-01')['status'] == 'error'
		assert cap.add_result(person='A', test_name='X', value='5',
							  date='Dec 2026')['status'] == 'error'
		assert cap.add_result(person='A', test_name='X', value='5',
							  date='2026-12-01', ref_low='10',
							  ref_high='2')['status'] == 'error'
