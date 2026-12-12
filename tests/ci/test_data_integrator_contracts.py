# tests/ci/test_data_integrator_contracts.py
"""DataIntegrator: schema/stream contracts, quality checks, monitoring taxonomy."""

import json

from capabilities.DataIntegrator import DataIntegrator


class _FakeAI:
	def __init__(self, response: str):
		self.response = response
		self.prompts: list[str] = []

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.prompts.append(prompt)
		return self.response


_PAYLOAD = {
	'schema_discovery': [
		{'name': 'orders', 'fields': ['id', 'total'], 'record_count_estimate': 10},
	],
	'schema_contract': {'tables': 'freeze', 'columns': 'bogus', 'data_type': None},
	'stream_contracts': [
		{'name': 'orders', 'fields': ['id', {'name': 'total', 'type': 'number', 'nullable': False}],
		 'primary_key': 'id', 'write_disposition': 'REPLACE', 'cursor_field': 'updated_at'},
		{'name': 'orders', 'fields': ['duplicate']},
		{'name': '', 'fields': ['ignored']},
	],
	'quality_checks': [
		{'type': 'not_null', 'column': 'id', 'severity': 'CRITICAL'},
		{'type': 'not-a-check', 'column': 'x'},
	],
	'monitoring_metrics': [
		'query freshness lag', 'row count', 'schema drift',
		'null rate anomaly', 'upstream source availability',
	],
}


def _plan(payload: dict | None = None):
	ai = _FakeAI(json.dumps(payload if payload is not None else _PAYLOAD))
	return DataIntegrator(ai).connect_to_data_source(
		'Warehouse V2', 'postgres',
		{'host': 'db', 'password': 'hunter2', 'auth': {'api_key': 'k-1'}},
	)


class TestDataIntegratorContracts:
	def test_schema_contract_modes_normalised(self):
		plan = _plan()
		assert plan['schema_contract'] == {
			'tables': 'freeze', 'columns': 'evolve', 'data_type': 'evolve',
		}

	def test_stream_contracts_deduped_and_normalised(self):
		streams = _plan()['stream_contracts']
		assert len(streams) == 1
		stream = streams[0]
		assert stream['name'] == 'orders'
		assert stream['fields'] == [
			{'name': 'id', 'type': 'any', 'nullable': True},
			{'name': 'total', 'type': 'number', 'nullable': False},
		]
		assert stream['primary_key'] == ['id']
		assert stream['write_disposition'] == 'replace'
		assert stream['cursor_field'] == 'updated_at'

	def test_stream_contracts_derived_from_schema_when_absent(self):
		plan = _plan({'schema_discovery': [{'name': 'orders', 'fields': ['id']}]})
		assert plan['stream_contracts'] == [{
			'name': 'orders',
			'fields': [{'name': 'id', 'type': 'any', 'nullable': True}],
			'cursor_field': '',
			'primary_key': [],
			'write_disposition': 'append',
		}]

	def test_quality_checks_filtered_and_severity_whitelisted(self):
		plan = _plan()
		assert plan['quality_checks'] == [
			{'type': 'not_null', 'column': 'id', 'rule': '', 'severity': 'critical'},
		]
		assert any('unknown quality check' in w for w in plan['warnings'])

	def test_monitoring_metrics_mapped_to_taxonomy(self):
		metrics = _plan()['monitoring_metrics']
		assert set(metrics) == {'freshness', 'volume', 'schema', 'distribution', 'lineage'}
		assert metrics['freshness'] == ['query freshness lag']
		assert metrics['schema'] == ['schema drift']
		assert metrics['distribution'] == ['null rate anomaly']
		assert metrics['lineage'] == ['upstream source availability']

	def test_secret_env_vars_derived_from_redacted_paths(self):
		plan = _plan()
		assert plan['required_secret_env_vars'] == [
			'THUON_WAREHOUSE_V2_PASSWORD',
			'THUON_WAREHOUSE_V2_API_KEY',
		]
		assert 'hunter2' not in plan['required_secret_env_vars']

	def test_degraded_result_keeps_the_contract_keys(self):
		ai = _FakeAI('not json')
		out = DataIntegrator(ai).connect_to_data_source('W', 'pg', {'host': 'h'})
		assert out['status'] == 'degraded'
		assert out['schema_contract'] == {'tables': 'evolve', 'columns': 'evolve', 'data_type': 'evolve'}
		assert out['stream_contracts'] == []
		assert out['quality_checks'] == []
		assert out['monitoring_metrics'] == {
			'freshness': [], 'volume': [], 'schema': [], 'distribution': [], 'lineage': [],
		}
