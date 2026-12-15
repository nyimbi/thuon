# capabilities/DataIntegrator.py

import json
import re

from core.ai_engine import AIModel
from core.capability_support import (
	CapabilityInputError,
	redact_secrets,
	require_mapping,
	require_text,
	stable_id,
	structured_call,
)

_CONTRACT_MODES = ('evolve', 'freeze', 'discard_row', 'discard_value')
_WRITE_DISPOSITIONS = ('append', 'replace', 'merge')
_CHECK_TYPES = ('not_null', 'unique', 'accepted_values', 'range', 'row_count', 'freshness')
_SEVERITIES = ('critical', 'high', 'medium', 'low')
_MONITOR_DIMENSIONS = ('freshness', 'volume', 'schema', 'distribution', 'lineage')


def _normalise_schema(raw) -> list[dict]:
	out: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		name = str(item.get('name') or '').strip()
		if not name:
			continue
		fields = item.get('fields') or []
		try:
			count = item.get('record_count_estimate')
			count = max(0, int(count)) if count is not None else None
		except (TypeError, ValueError):
			count = None
		out.append({
			'name': name,
			'fields': [str(f) for f in fields] if isinstance(fields, list) else [],
			'record_count_estimate': count,
		})
	return out


def _normalise_contract(raw) -> dict:
	raw = raw if isinstance(raw, dict) else {}
	out = {}
	for entity in ('tables', 'columns', 'data_type'):
		mode = str(raw.get(entity) or 'evolve').lower()
		out[entity] = mode if mode in _CONTRACT_MODES else 'evolve'
	return out


def _normalise_streams(raw, schema: list[dict]) -> list[dict]:
	out: list[dict] = []
	seen: set[str] = set()
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		name = str(item.get('name') or '').strip()
		if not name or name in seen:
			continue
		seen.add(name)
		fields = []
		for f in item.get('fields') or []:
			if isinstance(f, dict) and f.get('name'):
				fields.append({
					'name': str(f['name']),
					'type': str(f.get('type') or 'any'),
					'nullable': bool(f.get('nullable', True)),
				})
			elif isinstance(f, str):
				fields.append({'name': f, 'type': 'any', 'nullable': True})
		pk = item.get('primary_key')
		if isinstance(pk, list):
			primary_key = [str(k) for k in pk if str(k)]
		else:
			primary_key = [str(pk)] if pk else []
		write_mode = str(item.get('write_disposition') or 'append').lower()
		out.append({
			'name': name,
			'fields': fields,
			'cursor_field': str(item.get('cursor_field') or ''),
			'primary_key': primary_key,
			'write_disposition': write_mode if write_mode in _WRITE_DISPOSITIONS else 'append',
		})

	if not out:
		# Derive a minimal contract from discovered schema rather than none.
		for table in schema:
			out.append({
				'name': table['name'],
				'fields': [{'name': f, 'type': 'any', 'nullable': True} for f in table['fields']],
				'cursor_field': '',
				'primary_key': [],
				'write_disposition': 'append',
			})
	return out


def _normalise_checks(raw) -> tuple[list[dict], list[str]]:
	checks: list[dict] = []
	warnings: list[str] = []
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		check_type = str(item.get('type') or '').lower()
		if check_type not in _CHECK_TYPES:
			warnings.append(f'dropped unknown quality check type {check_type!r}')
			continue
		severity = str(item.get('severity') or 'medium').lower()
		checks.append({
			'type': check_type,
			'column': str(item.get('column') or ''),
			'rule': str(item.get('rule') or ''),
			'severity': severity if severity in _SEVERITIES else 'medium',
		})
	return checks, warnings


def _monitoring_by_dimension(raw) -> dict[str, list[str]]:
	out: dict[str, list[str]] = {d: [] for d in _MONITOR_DIMENSIONS}
	for item in raw if isinstance(raw, list) else []:
		text = str((item.get('metric') if isinstance(item, dict) else item) or '').strip()
		if not text:
			continue
		low = text.lower()
		if any(w in low for w in ('fresh', 'lag', 'delay', 'stale')):
			dim = 'freshness'
		elif any(w in low for w in ('volume', 'row', 'count', 'throughput', 'size')):
			dim = 'volume'
		elif any(w in low for w in ('schema', 'drift', 'column', 'type')):
			dim = 'schema'
		elif any(w in low for w in ('distribution', 'null', 'outlier', 'anomaly', 'mean', 'p95')):
			dim = 'distribution'
		elif any(w in low for w in ('lineage', 'source', 'upstream', 'dependency')):
			dim = 'lineage'
		else:
			dim = 'volume'
		out[dim].append(text)
	return out


def _secret_env_vars(redacted: list[str], source_name: str) -> list[str]:
	prefix = re.sub(r'[^A-Z0-9]+', '_', source_name.upper()).strip('_') or 'DATASOURCE'
	names: list[str] = []
	for path in redacted:
		leaf = re.sub(r'\[\d+\]', '', path.split('.')[-1])
		name = f'THUON_{prefix}_{re.sub(r"[^A-Z0-9]+", "_", leaf.upper()).strip("_")}'
		if name not in names:
			names.append(name)
	return names


class DataIntegrator:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def connect_to_data_source(self, source_name: str, source_type: str, connection_parameters: dict) -> dict:
		require_text(source_name=source_name, source_type=source_type)
		require_mapping('connection_parameters', connection_parameters)
		if not connection_parameters:
			raise CapabilityInputError('connection_parameters must not be empty')

		safe_params, redacted = redact_secrets(connection_parameters)
		prompt = (
			f'You are a data integration architect. Design an integration plan for a data source.\n\n'
			f'Source Name: {source_name}\nSource Type: {source_type}\n'
			f'Connection Parameters (secrets already redacted): {json.dumps(safe_params)[:3000]}\n\n'
			f'This is a design exercise: do not claim a real connection was made, and do not '
			f'invent credentials. Return JSON with keys: connection_status (simulated: '
			f'connected/failed), schema_discovery (list of tables/endpoints with: name, fields '
			f'(list), record_count_estimate), schema_contract (object with tables, columns, '
			f'data_type; each one of evolve/freeze/discard_row/discard_value), stream_contracts '
			f'(list with: name, fields (list with name, type, nullable), cursor_field, '
			f'primary_key (list), write_disposition (append/replace/merge)), data_quality_assessment '
			f'(list with: field, quality_score, issues (list)), quality_checks (list with: type '
			f'(not_null/unique/accepted_values/range/row_count/freshness), column, rule, severity), '
			f'recommended_transformations (list), sync_strategy (full/incremental/streaming), '
			f'estimated_data_volume_gb, integration_pipeline_steps (list), monitoring_metrics '
			f'(list), error_handling_strategy.'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['schema_discovery'],
			optional_keys=[
				'data_quality_assessment', 'recommended_transformations',
				'integration_pipeline_steps', 'monitoring_metrics',
				'error_handling_strategy', 'stream_contracts', 'quality_checks',
			],
		)

		schema = _normalise_schema(result.get('schema_discovery'))
		checks, check_warnings = _normalise_checks(result.get('quality_checks'))

		plan: dict = {
			'connection_id': stable_id(source_name, source_type),
			'source_name': source_name,
			'source_type': source_type,
			'connection_status': result.get('connection_status') or 'simulated',
			'schema_discovery': schema,
			'schema_contract': _normalise_contract(result.get('schema_contract')),
			'stream_contracts': _normalise_streams(result.get('stream_contracts'), schema),
			'data_quality_assessment': result.get('data_quality_assessment') or [],
			'quality_checks': checks,
			'recommended_transformations': result.get('recommended_transformations') or [],
			'sync_strategy': result.get('sync_strategy') or 'incremental',
			'estimated_data_volume_gb': result.get('estimated_data_volume_gb'),
			'integration_pipeline_steps': result.get('integration_pipeline_steps') or [],
			'monitoring_metrics': _monitoring_by_dimension(result.get('monitoring_metrics')),
			'error_handling_strategy': result.get('error_handling_strategy') or '',
			'required_secret_env_vars': _secret_env_vars(redacted, source_name),
			'simulated': True,
			'redacted_fields': redacted,
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': list(result.get('warnings') or []) + check_warnings,
		}
		if redacted:
			plan['warnings'].append(f'redacted {len(redacted)} credential field(s) before prompting')
		if result.get('status') == 'degraded':
			plan['raw_response'] = result.get('raw_response', '')
		return plan


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'data_integrator': {'description': 'Connects to data sources and generates integration pipeline designs.',
	 'method': 'connect_to_data_source',
	 'params': [{'name': 'source_name', 'type': 'str', 'required': True},
	            {'name': 'source_type', 'type': 'str', 'required': True},
	            {'name': 'connection_parameters', 'type': 'dict', 'required': True}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.DataIntegrator',
	 'class': 'DataIntegrator',
	 'category': 'data',
	 'builder': False,
	 'effects': 'write'},
}
