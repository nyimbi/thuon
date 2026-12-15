# capabilities/financial_forecasting_analyst.py

import json
import statistics

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from core.data_handler import DatabaseHandler


def _compute_stats(rows: list[dict]) -> dict:
	"""
	Compute descriptive statistics on numeric columns from a list of row dicts.
	Returns a dict of {column: {mean, median, stdev, min, max, count, cagr}}.
	"""
	if not rows:
		return {}
	numeric: dict[str, list[float]] = {}
	for row in rows:
		if not isinstance(row, dict):
			continue
		for k, v in row.items():
			try:
				numeric.setdefault(k, []).append(float(v))
			except (TypeError, ValueError):
				pass

	stats: dict = {}
	for col, values in numeric.items():
		if len(values) < 2:
			continue
		col_stats: dict = {
			'count':  len(values),
			'mean':   round(statistics.mean(values), 4),
			'median': round(statistics.median(values), 4),
			'min':    min(values),
			'max':    max(values),
			'stdev':  round(statistics.stdev(values), 4),
		}
		if values[0] > 0 and values[-1] > 0:
			n = len(values) - 1
			cagr = (values[-1] / values[0]) ** (1 / n) - 1
			col_stats['cagr'] = round(cagr, 4)
		stats[col] = col_stats
	return stats


def _trend_forecast(rows: list[dict], stats: dict, years: int) -> dict:
	"""Least-squares linear trend projected forward, used as a cross-check."""
	out: dict = {}
	for col, values in stats.items():
		column = [float(row[col]) for row in rows if isinstance(row, dict) and col in row]
		if len(column) < 2:
			continue
		n = len(column)
		x_mean = (n - 1) / 2
		y_mean = statistics.mean(column)
		denom = sum((i - x_mean) ** 2 for i in range(n))
		if denom == 0:
			continue
		slope = sum((i - x_mean) * (y - y_mean) for i, y in enumerate(column)) / denom
		slope = max(-abs(y_mean), min(abs(y_mean), slope)) if y_mean else slope
		intercept = y_mean - slope * x_mean
		out[col] = {
			'slope_per_period': round(slope, 4),
			'projections': {
				f'year_{i + 1}': round(intercept + slope * (n + i), 2)
				for i in range(years)
			},
			'basis': f'linear trend over {n} observations',
		}
	return out


class FinancialForecastingAnalyst:
	def __init__(self, ai_engine: AIModel, data_handler: DatabaseHandler | None = None):
		self.ai_engine = ai_engine
		self.data_handler = data_handler

	def forecast_financial_performance(
		self,
		financial_data_table: str,
		forecast_metrics: list = ['revenue_forecast', 'profit_margin_forecast', 'cash_flow_forecast'],
		forecast_period_years: int = 5,
	) -> dict:
		require_text(financial_data_table=financial_data_table)
		metrics = string_list(forecast_metrics) or ['revenue_forecast']
		years = int(clamp(forecast_period_years, 1, 10, default=5))
		warnings: list[str] = []

		historical_data: list = []
		if self.data_handler is None:
			warnings.append('no database handler configured; statistics computed from nothing')
		else:
			try:
				historical_data = self.data_handler.fetch_data(financial_data_table) or []
			except Exception as exc:
				warnings.append(f'failed to load historical data: {exc}')

		computed_stats = _compute_stats(historical_data)
		trend = _trend_forecast(historical_data, computed_stats, years)
		data_summary = json.dumps(historical_data[:20], indent=2, default=str) if historical_data else f"No historical data from {financial_data_table}"
		stats_summary = json.dumps(computed_stats, indent=2) if computed_stats else 'No computable statistics.'
		trend_summary = json.dumps(trend, indent=2) if trend else 'No trend could be computed.'
		metrics_str = ', '.join(metrics)

		prompt = (
			f"You are a financial analyst. Forecast financial performance based on historical data and computed statistics.\n\n"
			f"Forecast Period: {years} years\nMetrics: {metrics_str}\n\n"
			f"Historical data sample:\n{data_summary}\n\n"
			f"Computed statistics (mean, median, stdev, CAGR per column):\n{stats_summary}\n\n"
			f"Computed linear-trend projections (for cross-checking, not copying):\n{trend_summary}\n\n"
			f"Return JSON with keys: forecast_summary, assumptions (list), "
			f"forecasts (object per metric with: year_1 ... year_{years}, growth_rate, confidence_interval), "
			f"scenario_analysis (object with: optimistic, base, pessimistic), "
			f"key_drivers (list), risks_to_forecast (list), recommended_actions (list), "
			f"break_even_analysis, cash_runway_months."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['forecast_summary'],
			optional_keys=['forecasts', 'scenario_analysis', 'key_drivers',
			               'risks_to_forecast', 'recommended_actions'],
		)
		warnings += list(result.get('warnings') or [])

		out: dict = {
			'forecast_summary': str(result.get('forecast_summary') or ''),
			'assumptions': string_list(result.get('assumptions')),
			'forecasts': result.get('forecasts') or {},
			'scenario_analysis': result.get('scenario_analysis') or {},
			'key_drivers': string_list(result.get('key_drivers')),
			'risks_to_forecast': string_list(result.get('risks_to_forecast')),
			'recommended_actions': string_list(result.get('recommended_actions')),
			'break_even_analysis': result.get('break_even_analysis') or '',
			'cash_runway_months': None,
			'computed_statistics': computed_stats,
			'trend_projection': trend,
			'rows_analysed': len(historical_data),
			'forecast_period_years': years,
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		runway = result.get('cash_runway_months')
		if runway not in (None, ''):
			out['cash_runway_months'] = clamp(runway, 0, 1200, default=None)
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'financial_forecasting_analyst': {'description': 'Forecasts financial performance with scenario analysis from historical data.',
	 'method': 'forecast_financial_performance',
	 'params': [{'name': 'financial_data_table', 'type': 'str', 'required': True},
	            {'name': 'forecast_metrics',
	             'type': 'list',
	             'required': False,
	             'default': ['revenue_forecast', 'profit_margin_forecast', 'cash_flow_forecast']},
	            {'name': 'forecast_period_years', 'type': 'int', 'required': False, 'default': 5}],
	 'deps': ['ai_engine', 'db_handler'],
	 'module': 'capabilities.financial_forecasting_analyst',
	 'class': 'FinancialForecastingAnalyst',
	 'category': 'analytics',
	 'builder': False,
	 'effects': 'write'},
}
