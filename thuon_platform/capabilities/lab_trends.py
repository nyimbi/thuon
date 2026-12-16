# capabilities/lab_trends.py
"""Lab trends: longitudinal lab results with reference-range flags."""

from core.capability_support import require_text
from core.lab_trends import LabTrendsStore


class LabTrendsCap:
	def __init__(self, store: LabTrendsStore | None = None):
		self._store = store or LabTrendsStore()

	def add_result(self, person: str = '', test_name: str = '', value: str = '',
				   date: str = '', unit: str = '', ref_low: str = '',
				   ref_high: str = '', source: str = '', notes: str = '') -> dict:
		require_text(person=person, test_name=test_name, date=date)
		if not str(value or '').strip():
			return {'status': 'error', 'error': 'value is required'}
		try:
			row = self._store.add_result(
				person, test_name, value, date, unit=unit,
				ref_low=ref_low or None, ref_high=ref_high or None,
				source=source, notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'result': row}

	def trend(self, person: str = '', test_name: str = '') -> dict:
		require_text(person=person, test_name=test_name)
		return {'status': 'success',
				**self._store.trend(str(person), str(test_name))}

	def list_tests(self, person: str = '') -> dict:
		items = self._store.list_tests(person)
		return {'status': 'success', 'count': len(items), 'tests': items}

	def out_of_range(self, person: str = '') -> dict:
		items = self._store.out_of_range(person)
		return {'status': 'success', 'count': len(items), 'tests': items}


CAPABILITIES: dict[str, dict] = {
	'lab_trends': {
		'description': 'Lab trends: longitudinal lab results per person/test with first→latest deltas, min/max/average, and reference-range flags (unknown when no range was recorded).',
		'method': 'list_tests',
		'params': [{'name': 'person', 'type': 'str', 'required': False, 'default': ''}],
		'deps': [],
		'module': 'capabilities.lab_trends',
		'class': 'LabTrendsCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_result': 'write'},
	},
}
