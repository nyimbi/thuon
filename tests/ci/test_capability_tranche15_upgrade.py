# tests/ci/test_capability_tranche15_upgrade.py
"""Tranche-15 upgrades: sql/python executors, charts, calculator."""

import base64
import os

from tools.sql_executor import SQLExecutor, _is_readonly
from tools.python_executor import PythonExecutor
from tools.chart_generator import ChartGenerator
from tools.calculator import Calculator, _irr


# ── sql_executor ────────────────────────────────────────────────────────

class TestSQLExecutor:
	def test_readonly_check(self):
		assert _is_readonly('SELECT 1') is True
		assert _is_readonly('  select * from t') is True
		assert _is_readonly('(SELECT 1)') is True
		assert _is_readonly('WITH x AS (SELECT 1) SELECT * FROM x') is True
		assert _is_readonly('DELETE FROM t') is False
		assert _is_readonly('') is False

	def test_empty_sql_rejected_without_crash(self):
		assert SQLExecutor().query('   ')['status'] == 'error'

	def test_non_select_blocked_in_readonly(self):
		out = SQLExecutor().query('DROP TABLE t')
		assert out['status'] == 'error'
		assert 'Only SELECT' in out['error']

	def test_write_allowed_outside_readonly(self):
		out = SQLExecutor().query('DELETE FROM t', readonly=False)
		# No DB configured here, but the readonly gate must not block it.
		assert 'Only SELECT' not in out['error']


# ── python_executor ─────────────────────────────────────────────────────

class TestPythonExecutor:
	def test_success(self):
		out = PythonExecutor().execute("print('hi')")
		assert out['status'] == 'success'
		assert 'hi' in out['stdout']
		assert out['returncode'] == 0

	def test_failure_status_is_error(self):
		out = PythonExecutor().execute("raise SystemExit(3)")
		assert out['status'] == 'error'
		assert out['returncode'] == 3

	def test_empty_code_rejected(self):
		out = PythonExecutor().execute('')
		assert out['status'] == 'error'
		assert 'code' in out['error']

	def test_oversized_code_rejected(self):
		out = PythonExecutor().execute('x = 1\n' * 20000)
		assert out['status'] == 'error'
		assert 'characters' in out['error']

	def test_timeout_clamped_and_reported(self):
		out = PythonExecutor().execute("import time; time.sleep(5)", timeout=1)
		assert out['status'] == 'error'
		assert 'timed out after 1s' in out['error']


# ── chart_generator ─────────────────────────────────────────────────────

class TestChartGenerator:
	def test_line_chart_renders(self, tmp_path):
		out = ChartGenerator().generate(
			'line', {'labels': ['a', 'b'], 'datasets': [{'label': 'L', 'data': [1, 2]}]},
			output_path=str(tmp_path / 'c.png'),
		)
		assert out['status'] == 'success', out
		assert base64.b64decode(out['image_base64'])[:8] == b'\x89PNG\r\n\x1a\n'

	def test_unknown_chart_rejected(self):
		out = ChartGenerator().generate('radarchart', {})
		assert out['status'] == 'error'
		assert 'Unknown chart_type' in out['error']

	def test_non_dict_data_rejected(self):
		out = ChartGenerator().generate('line', ['x'])
		assert out['status'] == 'error'

	def test_negative_pie_values_rejected(self):
		out = ChartGenerator().generate('pie', {'values': [-1, 2]})
		assert out['status'] == 'error'
		assert 'non-negative' in out['error']

	def test_scatter_length_mismatch_rejected(self):
		out = ChartGenerator().generate('scatter', {'x': [1, 2], 'y': [1]})
		assert out['status'] == 'error'
		assert 'equal lengths' in out['error']

	def test_histogram_needs_values(self):
		out = ChartGenerator().generate('histogram', {})
		assert out['status'] == 'error'


# ── calculator ──────────────────────────────────────────────────────────

class TestCalculator:
	def test_basic(self):
		out = Calculator().calculate('sqrt(16) + pi')
		assert out['status'] == 'success'
		assert abs(out['result'] - (4 + 3.141592653589793)) < 1e-9

	def test_empty_expression(self):
		assert Calculator().calculate('')['status'] == 'error'

	def test_unsafe_attribute_rejected(self):
		out = Calculator().calculate('(1).__class__')
		assert out['status'] == 'error'

	def test_irr_zero_flows_rejected(self):
		out = Calculator().calculate('irr([0, 0, 0])')
		assert out['status'] == 'error'

	def test_irr_direct(self):
		rate = _irr([-100, 110])
		assert abs(rate - 0.1) < 1e-3
