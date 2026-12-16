# tests/ci/test_untested_caps_batch3.py
"""Tests for the last formerly-untested caps: cybersecurity_guardian,
legal_compliance_officer, knowledge_reviewer, human_approval,
news_radar, sec_edgar_tool and subscription_radar (all transports faked).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


class _FakeAI:
	def __init__(self, response=''):
		self.response = response
		self.prompts = []

	def generate_text(self, prompt, generation_parameters=None):
		self.prompts.append(prompt)
		return self.response


class _ScriptedAI:
	def __init__(self, *responses):
		self.responses = list(responses)
		self.calls = 0

	def generate_text(self, prompt, generation_parameters=None):
		response = self.responses[min(self.calls, len(self.responses) - 1)]
		self.calls += 1
		return response


class _FakeSearch:
	def search(self, query, num_results=4):
		return [{'title': 'Ref', 'body': 'reference body'}]


class TestCybersecurityGuardian:
	def test_scan_normalises_vulns(self, monkeypatch):
		import core.data_sources.nvd as nvd

		def _boom(**kw):
			raise RuntimeError('nvd down')

		monkeypatch.setattr(nvd, 'search_cves', _boom)
		from capabilities.CybersecurityGuardian import CybersecurityGuardian

		payload = {'scan_summary': 's', 'risk_score': 7,
				   'vulnerabilities': [
					   {'cve_id': 'CVE-2026-0001', 'name': 'Bug',
						'severity': 'critical', 'description': 'd'},
					   {'cve_id': 'CVE-2026-0001', 'name': 'Dup',
						'severity': 'weird', 'description': 'd2'},
					   {'cve_id': 'bad', 'name': 'Malformed',
						'severity': 'low', 'description': 'd3'}]}
		cap = CybersecurityGuardian(_FakeAI(json.dumps(payload)), _FakeSearch())
		out = cap.perform_vulnerability_scan('my app', scan_type='quick')
		assert out['status'] == 'success'
		assert out['risk_score'] == 7
		assert len(out['vulnerabilities']) == 2  # duplicate CVE dropped
		assert out['vulnerabilities'][0]['severity'] == 'critical'
		assert any('NVD lookup unavailable' in w for w in out['warnings'])


class TestLegalComplianceOfficer:
	def test_review_contract_merges_chunks(self):
		from capabilities.LegalComplianceOfficer import LegalComplianceOfficer

		chunk = json.dumps({'gaps': [{'clause': 's.1', 'issue': 'missing DPA',
									  'severity': 'high',
									  'recommendation': 'add DPA'}],
							'problematic_clauses': []})
		final = json.dumps({'overall_compliance_score': 55,
							'standards_analysis': {'GDPR': {'compliant': False}},
							'legal_risk_rating': 'high',
							'summary': 'needs work'})
		cap = LegalComplianceOfficer(_ScriptedAI(chunk, final), _FakeSearch())
		out = cap.review_contract_for_compliance('Short contract text.',
												 compliance_standards=['GDPR'])
		assert out['overall_compliance_score'] == 55
		assert out['legal_risk_rating'] == 'high'
		assert out['chunks_analyzed'] >= 1
		assert out['summary'] == 'needs work'


class TestKnowledgeReviewer:
	def _cap(self, tmp_path, monkeypatch, ai):
		import capabilities.knowledge_reviewer as kr
		from capabilities.knowledge_reviewer import KnowledgeReviewer

		monkeypatch.setattr(kr, 'writable_data_dir', lambda: tmp_path)

		class FakeProfile:
			def get_file(self, name):
				return ''

			def reload(self):
				return None

		monkeypatch.setattr(kr, 'get_company_profile', lambda: FakeProfile())
		return KnowledgeReviewer(ai)

	def test_review_and_apply_flow(self, tmp_path, monkeypatch):
		approved = json.dumps({'approved': True, 'consistency_score': 90,
							   'issues': [], 'suggestions': [],
							   'review_summary': 'looks good',
							   'reviewer_notes': ''})
		cap = self._cap(tmp_path, monkeypatch, _FakeAI(approved))
		rev = cap.review_contribution('guide.md', '# Guide\ncontent')
		assert rev['approved'] is True and rev['consistency_score'] == 90
		applied = cap.apply_contribution('guide.md', '# Guide\ncontent',
										 'tester', rev)
		assert applied['applied'] is True
		assert (tmp_path / 'company' / 'guide.md').exists()

	def test_high_severity_blocks_and_bad_json(self, tmp_path, monkeypatch):
		bad = json.dumps({'approved': True, 'consistency_score': 10,
						  'issues': [{'type': 'accuracy',
									  'description': 'wrong',
									  'severity': 'high'}],
						  'suggestions': [], 'review_summary': 'no',
						  'reviewer_notes': ''})
		cap = self._cap(tmp_path, monkeypatch, _FakeAI(bad))
		rev = cap.review_contribution('guide.md', 'x')
		assert rev['approved'] is False  # high severity forces rejection
		out = cap.apply_contribution('guide.md', 'x', 'tester', rev)
		assert out['applied'] is False
		cap2 = self._cap(tmp_path, monkeypatch, _FakeAI('not json'))
		rev2 = cap2.review_contribution('guide.md', 'x')
		assert rev2['approved'] is False and rev2['consistency_score'] == 0

	def test_submit_and_list_pending(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch, _FakeAI('{}'))
		cid = cap.submit_contribution('note.md', 'body', 'tester')
		pending = cap.list_pending()
		assert pending and pending[0]['id'] == cid


class TestHumanApproval:
	def test_timeout_outcomes(self, monkeypatch):
		import capabilities.flow_control as fc

		class FakeStore:
			def request(self, message, timeout_s=0, on_timeout='reject'):
				return {'approval_id': 'a1', 'approved': False,
						'timed_out': True, 'message': message}

		monkeypatch.setattr(fc, 'get_approval_store', lambda: FakeStore())
		cap = fc.HumanApprovalCap()
		rej = cap.request(message='Deploy?', timeout_s=0.1, on_timeout='reject')
		assert rej['timed_out'] is True and rej['approved'] is False
		app = cap.request(message='Deploy?', timeout_s=0.1, on_timeout='approve')
		assert app['approved'] is True


_RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Story One</title><link>https://news.example/1</link>
<pubDate>Mon, 15 Dec 2026 10:00:00 GMT</pubDate><description>First</description></item>
<item><title>Story One dup</title><link>https://news.example/1</link>
<pubDate>Mon, 15 Dec 2026 11:00:00 GMT</pubDate><description>Dup</description></item>
<item><title>Story Two</title><link>https://news.example/2</link>
<pubDate>Mon, 15 Dec 2026 12:00:00 GMT</pubDate><description>Second</description></item>
</channel></rss>"""


class TestNewsRadar:
	def test_fetch_and_digest_dedupe(self, monkeypatch):
		from capabilities.radars import NewsRadarCap

		cap = NewsRadarCap()
		monkeypatch.setattr(cap, '_fetch', lambda url, timeout_s: _RSS)
		fetched = cap.fetch(feed_url='https://news.example/rss')
		assert fetched['count'] == 3
		assert fetched['items'][0]['title'] == 'Story One'
		digest = cap.digest(feeds='https://news.example/rss')
		assert digest['count'] == 2  # duplicate link dropped


class TestSubscriptionRadar:
	def test_scan_extracts_and_dedupes(self, monkeypatch):
		import core.connectors as conn_mod
		from capabilities.radars import SubscriptionRadarCap

		class FakeGW:
			def status(self):
				return {'configured': True}

			def gmail_list(self, query='', max_results=10):
				assert 'subscription' in query
				return {'status': 'success', 'message_ids': ['1', '2']}

			def gmail_get(self, mid, fmt='full'):
				return {'status': 'success', 'message': {
					'snippet': 'Your subscription renews at $49.99 on 2027-01-05',
					'payload': {'headers': [
						{'name': 'Subject', 'value': 'Your subscription renews'},
						{'name': 'From', 'value': 'StreamCo <a@stream.example>'}]}}}

		monkeypatch.setattr(conn_mod, 'GoogleWorkspace', FakeGW)
		out = SubscriptionRadarCap().scan(max_messages=5)
		assert out['configured'] is True
		assert out['count'] == 1  # same vendor+amount deduped
		assert out['subscriptions'][0]['vendor'] == 'StreamCo'
		assert '$49.99' in out['subscriptions'][0]['amount']

	def test_unconfigured_short_circuits(self, monkeypatch):
		import core.connectors as conn_mod
		from capabilities.radars import SubscriptionRadarCap

		class FakeGW:
			def status(self):
				return {'configured': False}

		monkeypatch.setattr(conn_mod, 'GoogleWorkspace', FakeGW)
		out = SubscriptionRadarCap().scan()
		assert out['configured'] is False and out['subscriptions'] == []


class _SecResp:
	def __init__(self, payload):
		self._payload = payload

	def raise_for_status(self):
		return None

	def json(self):
		return self._payload


class TestSecEdgarTool:
	def test_search_filings(self, monkeypatch):
		import tools.sec_edgar as se
		from tools.sec_edgar import SECEdgarTool

		hit = {'_id': '0001-26-000001',
			   '_source': {'entity_id': '0001234567', 'form_type': '10-K',
						   'file_date': '2026-02-01',
						   'display_names': ['Acme Corp']}}
		fake = type('R', (), {'get': staticmethod(
			lambda url, headers=None, timeout=None: _SecResp(
				{'hits': {'hits': [hit, hit]}}))})()
		monkeypatch.setattr(se, 'requests', fake)
		out = SECEdgarTool().search_filings('Acme', max_results=5)
		assert out['status'] == 'success' and out['count'] == 1  # dup dropped
		assert out['filings'][0]['cik'] == '1234567'
		assert '1234567' in out['filings'][0]['url']

	def test_company_facts(self, monkeypatch):
		import tools.sec_edgar as se
		from tools.sec_edgar import SECEdgarTool

		payload = {'entityName': 'Acme Corp', 'facts': {'us-gaap': {
			'Revenues': {'units': {'USD': [
				{'form': '10-K', 'end': '2024-12-31', 'val': 100},
				{'form': '10-K', 'end': '2025-12-31', 'val': 120},
				{'form': '10-Q', 'end': '2026-03-31', 'val': 30}]}},
			'Assets': {'units': {'USD': [
				{'form': '10-K', 'end': '2025-12-31', 'val': 900}]}}}}}

		def fake_get(url, headers=None, timeout=None):
			assert 'CIK0001234567' in url
			return _SecResp(payload)

		monkeypatch.setattr(se, 'requests',
							type('R', (), {'get': staticmethod(fake_get)})())
		out = SECEdgarTool().get_company_facts('0001234567')
		assert out['status'] == 'success'
		assert out['entity_name'] == 'Acme Corp'
		assert [r['val'] for r in out['recent_financials']['Revenues']] == [100, 120]
		assert SECEdgarTool().get_company_facts('ABC')['status'] == 'error'
