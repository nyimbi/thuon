import os
import tempfile
import uuid
import base64
from typing import Any

_SUPPORTED = ('line', 'bar', 'pie', 'scatter', 'histogram')
_MAX_DATASETS = 20


def _series(data: dict) -> tuple[list[str], list[dict]]:
	labels = [str(x) for x in (data.get('labels') or [])]
	datasets = []
	for ds in (data.get('datasets') or [])[:_MAX_DATASETS]:
		if not isinstance(ds, dict):
			continue
		values = []
		for v in (ds.get('data') or []):
			try:
				values.append(float(v))
			except (TypeError, ValueError):
				values.append(0.0)
		datasets.append({'label': str(ds.get('label') or ''), 'data': values})
	return labels, datasets


def _numbers(values) -> list[float]:
	out = []
	for v in values or []:
		try:
			out.append(float(v))
		except (TypeError, ValueError):
			continue
	return out


class ChartGenerator:

	def generate(self, chart_type: str, data: dict, title: str = '', xlabel: str = '', ylabel: str = '', output_path: str = '') -> dict[str, Any]:
		chart_type = str(chart_type or '').strip().lower()
		if chart_type not in _SUPPORTED:
			return {
				'status': 'error',
				'error': f'Unknown chart_type: {chart_type!r}. Supported: {list(_SUPPORTED)}',
			}
		if not isinstance(data, dict):
			return {'status': 'error', 'error': 'data must be an object'}

		fig = None
		try:
			try:
				import matplotlib
				matplotlib.use('Agg')
				import matplotlib.pyplot as plt
			except ImportError:
				return {'status': 'error', 'error': 'Package matplotlib not installed. Run: uv add matplotlib'}

			plt.style.use('dark_background')
			fig, ax = plt.subplots(figsize=(10, 6), dpi=100)

			if chart_type == 'line':
				labels, datasets = _series(data)
				for ds in datasets:
					ax.plot(labels, ds['data'], label=ds['label'])
				if any(ds['label'] for ds in datasets):
					ax.legend()

			elif chart_type == 'bar':
				labels, datasets = _series(data)
				import numpy as np
				x = np.arange(len(labels))
				width = 0.8 / max(len(datasets), 1)
				for i, ds in enumerate(datasets):
					offset = (i - len(datasets) / 2 + 0.5) * width
					ax.bar(x + offset, ds['data'], width, label=ds['label'])
				ax.set_xticks(x)
				ax.set_xticklabels(labels)
				if any(ds['label'] for ds in datasets):
					ax.legend()

			elif chart_type == 'pie':
				labels = [str(x) for x in (data.get('labels') or [])]
				values = _numbers(data.get('values'))
				if not values or any(v < 0 for v in values):
					return {'status': 'error', 'error': 'pie values must be non-negative numbers'}
				ax.pie(values, labels=labels, autopct='%1.1f%%')

			elif chart_type == 'scatter':
				if 'points' in data:
					xs, ys = [], []
					for p in (data.get('points') or []):
						if isinstance(p, dict):
							try:
								xs.append(float(p['x']))
								ys.append(float(p['y']))
							except (KeyError, TypeError, ValueError):
								continue
				else:
					xs, ys = _numbers(data.get('x')), _numbers(data.get('y'))
				if len(xs) != len(ys):
					return {'status': 'error', 'error': 'scatter x and y must have equal lengths'}
				ax.scatter(xs, ys)

			elif chart_type == 'histogram':
				values = _numbers(data.get('values'))
				if not values:
					return {'status': 'error', 'error': 'histogram requires numeric values'}
				try:
					bins = max(1, int(data.get('bins', 20)))
				except (TypeError, ValueError):
					bins = 20
				ax.hist(values, bins=min(bins, 100))

			if title:
				ax.set_title(str(title))
			if xlabel:
				ax.set_xlabel(str(xlabel))
			if ylabel:
				ax.set_ylabel(str(ylabel))

			if output_path:
				path = str(output_path)
				parent = os.path.dirname(os.path.abspath(path))
				os.makedirs(parent, exist_ok=True)
			else:
				fd, path = tempfile.mkstemp(suffix='.png', prefix='thuon_chart_')
				os.close(fd)
			plt.savefig(path, bbox_inches='tight', facecolor='#1c1917')
			plt.close(fig)
			fig = None

			with open(path, 'rb') as f:
				b64 = base64.b64encode(f.read()).decode()

			return {
				'status': 'success',
				'chart_type': chart_type,
				'title': title,
				'image_path': path,
				'image_base64': b64,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}
		finally:
			if fig is not None:
				try:
					import matplotlib
					matplotlib.pyplot.close(fig)
				except Exception:
					pass


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'chart_generator': {'description': 'Generate charts (line, bar, pie, scatter, histogram) from data using matplotlib. '
	                'Returns the image as a file path and base64-encoded PNG.',
	 'method': 'generate',
	 'params': [{'name': 'chart_type',
	             'type': 'str',
	             'required': True,
	             'description': "Chart type: 'line', 'bar', 'pie', 'scatter', or 'histogram'"},
	            {'name': 'data',
	             'type': 'dict',
	             'required': True,
	             'description': "Data dict. line/bar: {'labels': list, 'datasets': [{'label': str, "
	                            "'data': list}]}. pie: {'labels': list, 'values': list}. scatter: "
	                            "{'points': [{'x': float, 'y': float}]} or {'x': list, 'y': list}. "
	                            "histogram: {'values': list, 'bins': int}"},
	            {'name': 'title',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Chart title'},
	            {'name': 'xlabel',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'X-axis label'},
	            {'name': 'ylabel',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Y-axis label'},
	            {'name': 'output_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Output file path. Defaults to /tmp/thuon_chart_{uuid}.png'}],
	 'deps': [],
	 'module': 'tools.chart_generator',
	 'class': 'ChartGenerator',
	 'category': 'analytics',
	 'builder': False,
	 'effects': 'write'},
}
