# tests/ci/test_crm_sota.py
"""CRM identity, pipeline probability, forecast and activity history."""

import datetime as _dt
import json

from capabilities.CustomerRelationshipManager import CustomerRelationshipManager


class _FakeAI:
	def __init__(self, payload: dict):
		self.payload = json.dumps(payload)

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


class _CRMStore:
	def __init__(self, contacts=None, fail: bool = False):
		self.contacts = contacts or []
		self.fail = fail

	def search_contacts(self, organization: str = ''):
		if self.fail:
			raise RuntimeError('crm down')
		return self.contacts


class TestCRMIdentity:
	def test_dedupe_key_includes_email_domain(self, monkeypatch):
		from core import crm_store as crm_module
		monkeypatch.setattr(crm_module, 'get_crm_store', lambda: _CRMStore())

		profile = CustomerRelationshipManager(_FakeAI({'key_pain_points': []})).create_customer_profile(
			'Acme Corp', {'email': 'Ops@Acme.com'}, 'Manufacturing',
		)
		assert profile['customer_id'] == 'acme-corp'
		assert profile['identity'] == {
			'normalized_name': 'acme corp',
			'email_domain': 'acme.com',
			'dedupe_key': 'acme-corp:acme.com',
		}

	def test_no_domain_falls_back_to_name_key(self, monkeypatch):
		from core import crm_store as crm_module
		monkeypatch.setattr(crm_module, 'get_crm_store', lambda: _CRMStore())

		profile = CustomerRelationshipManager(_FakeAI({'key_pain_points': []})).create_customer_profile(
			'Acme Corp', {'phone': '+254700000000'}, 'Manufacturing',
		)
		assert profile['identity']['dedupe_key'] == 'acme-corp'
		assert profile['identity']['email_domain'] == ''

	def test_possible_duplicates_are_looked_up(self, monkeypatch):
		from core import crm_store as crm_module
		monkeypatch.setattr(
			crm_module, 'get_crm_store',
			lambda: _CRMStore([{'name': 'Acme', 'email': 'a@acme.com', 'organization': 'Acme Corp'}]),
		)
		profile = CustomerRelationshipManager(_FakeAI({'key_pain_points': []})).create_customer_profile(
			'Acme Corp', {}, 'Manufacturing',
		)
		assert [d['name'] for d in profile['possible_duplicates']] == ['Acme']

	def test_duplicate_lookup_failure_is_reported(self, monkeypatch):
		from core import crm_store as crm_module
		monkeypatch.setattr(crm_module, 'get_crm_store', lambda: _CRMStore(fail=True))

		profile = CustomerRelationshipManager(_FakeAI({'key_pain_points': []})).create_customer_profile(
			'Acme Corp', {}, 'Manufacturing',
		)
		assert profile['possible_duplicates'] == []
		assert any('duplicate lookup unavailable' in w for w in profile['warnings'])


class TestCRMPipeline:
	def _run(self, monkeypatch, **payload):
		from core import crm_store as crm_module
		monkeypatch.setattr(crm_module, 'get_crm_store', lambda: _CRMStore())
		return CustomerRelationshipManager(_FakeAI(payload)).create_customer_profile(
			'Acme Corp', {}, 'Manufacturing',
		)

	def test_stage_probability_and_forecast(self, monkeypatch):
		profile = self._run(
			monkeypatch, key_pain_points=[], relationship_stage='proposal', opportunity_value=1000,
		)
		assert profile['stage_probability'] == 0.5
		assert profile['forecast_weighted_value'] == 500.0

	def test_unknown_stage_falls_back(self, monkeypatch):
		profile = self._run(monkeypatch, key_pain_points=[], relationship_stage='bogus')
		assert profile['relationship_stage'] == 'prospect'
		assert profile['stage_probability'] == 0.1
		assert any('unknown relationship_stage' in w for w in profile['warnings'])

	def test_non_numeric_opportunity_value_reset(self, monkeypatch):
		profile = self._run(monkeypatch, key_pain_points=[], opportunity_value='lots')
		assert profile['opportunity_value'] == 0.0
		assert any('opportunity_value' in w for w in profile['warnings'])

	def test_activity_timeline_has_iso_timestamp(self, monkeypatch):
		profile = self._run(monkeypatch, key_pain_points=[])
		entry = profile['activity_timeline'][0]
		assert entry['type'] == 'profile_created'
		assert 'Acme Corp' in entry['summary']
		parsed = _dt.datetime.fromisoformat(entry['at'])
		assert parsed.tzinfo is not None
