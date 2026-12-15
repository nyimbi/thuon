# capabilities/process_optimization_analyst.py

import json
import statistics

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from core.data_handler import DatabaseHandler


def _compute_process_stats(rows: list[dict]) -> dict:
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
		mean = statistics.mean(values)
		std  = statistics.stdev(values)
		stats[col] = {
			'count':     len(values),
			'mean':      round(mean, 4),
			'median':    round(statistics.median(values), 4),
			'stdev':     round(std, 4),
			'min':       min(values),
			'max':       max(values),
			'range':     round(max(values) - min(values), 4),
			'cv_percent': round(std / abs(mean) * 100, 2) if mean != 0 else None,
		}
	return stats


def _unstable_columns(stats: dict, threshold: float = 30.0) -> list[str]:
	"""Columns with high variation are the unstable process steps."""
	return sorted(
		col for col, s in stats.items()
		if s.get('cv_percent') is not None and s['cv_percent'] > threshold
	)


class ProcessOptimizationAnalyst:
	def __init__(self, ai_engine: AIModel, data_handler: DatabaseHandler | None = None):
		self.ai_engine    = ai_engine
		self.data_handler = data_handler

	def analyze_process_efficiency(
		self,
		process_description: str,
		process_data_table: str,
		efficiency_metrics: list = ['cycle_time', 'resource_utilization', 'error_rate'],
	) -> dict:
		require_text(process_description=process_description, process_data_table=process_data_table)
		metrics = string_list(efficiency_metrics) or ['cycle_time']
		warnings: list[str] = []

		process_data: list = []
		if self.data_handler is None:
			warnings.append('no database handler configured; computed statistics unavailable')
		else:
			try:
				process_data = self.data_handler.fetch_data(process_data_table) or []
			except Exception as exc:
				warnings.append(f'failed to load process data: {exc}')

		computed_stats = _compute_process_stats(process_data)
		unstable = _unstable_columns(computed_stats)
		data_summary   = json.dumps(process_data[:15], indent=2, default=str) if process_data else f"No data from {process_data_table}"
		stats_summary  = json.dumps(computed_stats, indent=2) if computed_stats else 'No computable statistics.'
		metrics_str    = ', '.join(metrics)

		prompt = (
			f"You are a process improvement expert using Lean and Six Sigma methodologies.\n\n"
			f"Process: {process_description}\nMetrics to analyze: {metrics_str}\n\n"
			f"Process data sample:\n{data_summary}\n\n"
			f"Computed process statistics (mean, stdev, CV%, range per column):\n{stats_summary}\n\n"
			f"High CV% signals unstable process steps - key targets for improvement.\n\n"
			f"Return JSON with keys: process_summary, current_performance (object per metric with: "
			f"current_value, benchmark, gap), bottlenecks (list with: step, issue, impact, cv_percent_if_available), "
			f"waste_identified (list with: waste_type, description, estimated_cost), "
			f"root_causes (list), improvement_opportunities (list with: opportunity, methodology, "
			f"estimated_improvement, implementation_effort, priority), "
			f"quick_wins (list), implementation_roadmap (phases list), "
			f"estimated_efficiency_gain_percent, roi_estimate."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['current_performance'],
			optional_keys=['bottlenecks', 'waste_identified', 'root_causes',
			               'improvement_opportunities', 'quick_wins', 'implementation_roadmap'],
		)
		warnings += list(result.get('warnings') or [])

		bottlenecks = []
		for item in result.get('bottlenecks') if isinstance(result.get('bottlenecks'), list) else []:
			if not isinstance(item, dict):
				continue
			step = str(item.get('step') or '').strip()
			if not step:
				warnings.append('bottleneck dropped: no step')
				continue
			cv = item.get('cv_percent_if_available')
			bottlenecks.append({
				'step': step,
				'issue': str(item.get('issue') or ''),
				'impact': str(item.get('impact') or ''),
				'cv_percent_if_available': computed_stats.get(step, {}).get('cv_percent', cv),
			})

		opportunities = []
		for item in result.get('improvement_opportunities') if isinstance(result.get('improvement_opportunities'), list) else []:
			if not isinstance(item, dict):
				continue
			text = str(item.get('opportunity') or '').strip()
			if not text:
				continue
			opportunities.append({
				'oppportunity': text,
				'opportunity': text,
				'methodology': str(item.get('methodology') or ''),
				'estimated_improvement': str(item.get('estimated_improvement') or ''),
				'implementation_effort': str(item.get('implementation_effort') or ''),
				'priority': str(item.get('priority') or 'medium'),
			})

		out: dict = {
			'process_summary': str(result.get('process_summary') or ''),
			'current_performance': result.get('current_performance') or {},
			'bottlenecks': bottlenecks,
			'waste_identified': result.get('waste_identified') or [],
			'root_causes': string_list(result.get('root_causes')),
			'improvement_opportunities': opportunities,
			'quick_wins': result.get('quick_wins') or [],
			'implementation_roadmap': result.get('implementation_roadmap') or [],
			'estimated_efficiency_gain_percent': clamp(
				result.get('estimated_efficiency_gain_percent'), 0, 100, default=0,
			),
			'roi_estimate': result.get('roi_estimate') or '',
			'computed_statistics': computed_stats,
			'unstable_columns': unstable,
			'rows_analysed': len(process_data),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'process_optimization_analyst': {'description': 'Analyzes process efficiency using Lean/Six Sigma and identifies bottlenecks.',
	 'method': 'analyze_process_efficiency',
	 'params': [{'name': 'process_description', 'type': 'str', 'required': True},
	            {'name': 'process_data_table',
	             'type': 'str',
	             'required': False,
	             'default': 'process_data'},
	            {'name': 'efficiency_metrics',
	             'type': 'list',
	             'required': False,
	             'default': ['cycle_time', 'resource_utilization', 'error_rate']}],
	 'deps': ['ai_engine', 'db_handler'],
	 'module': 'capabilities.process_optimization_analyst',
	 'class': 'ProcessOptimizationAnalyst'},
}
