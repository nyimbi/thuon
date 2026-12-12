# tests/ci/test_lead_discovery.py
"""Lead discovery from Lipa opc-lead-gen4: forces, quotes, Tier-3 gate."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.lead_discovery import LeadDiscovery, _score


class _AI:
	def __init__(self, payload):
		self.payload = json.dumps(payload) if not isinstance(payload, str) else payload

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


class _Search:
	def __init__(self, fail: bool = False):
		self.fail = fail

	def search(self, query: str, num_results: int = 5):
		if self.fail:
			raise RuntimeError('search down')
		return [{'title': 'T', 'body': 'B', 'url': 'https://example.com'}]


class _CRM:
	def search_contacts(self, organization=None):
		return [{'organization': 'Dismissed Co', 'status': 'dismissed'}]


def _candidate(org, signals):
	return {'organisation': org, 'signals': signals}


class TestLeadDiscovery:
	def test_push_and_pull_ranked_with_quotes(self, monkeypatch):
		monkeypatch.setattr('core.crm_store.get_crm_store', lambda: _CRM())
		out = LeadDiscovery(_AI({'candidates': [
			_cand('Acme Clinics', [
				{'signal': 'hiring billing clerk', 'force': 'push',
				 'evidence_quote': 'We are hiring a billing clerk', 'job_bucket': 'buy'},
				{'signal': 'expanding', 'force': 'pull',
				 'evidence_quote': 'opening a second branch'},
				{'signal': 'incumbent outage', 'force': 'friction_reduction', 'family': 'incumbent_failure',
				 'evidence_quote': 'current provider down since Monday'},
			]),
			_cand('Dismissed Co', [
				{'signal': 'x', 'force': 'push', 'evidence_quote': 'q'},
			]),
			_cand('Soft Signals Ltd', [
				{'signal': 'new office', 'force': 'pull', 'evidence_quote': 'q1'},
				{'signal': 'growing', 'force': 'pull', 'evidence_quote': 'q2'},
			]),
		]}), _Search()).discover('Invoicing software', ['clinics'], ['Kenya'])

		orgs = [c['organisation'] for c in out['candidates']]
		assert orgs == ['Acme Clinics', 'Soft Signals Ltd']
		top = out['candidates'][0]
		assert top['tier'] == 'tier_3' or top['score'] >= 6
		assert top['has_push_signal'] is True
		assert top['signals'][0]['job_bucket'] == 'buy'
		# Pull-only candidate cannot enter Tier 3 (gate) and scores below Acme.
		assert out['candidates'][1]['tier'] != 'tier_3'
		assert any('previously dismissed' in w for w in out['warnings'])

	def test_unquoted_signals_dropped(self, monkeypatch):
		monkeypatch.setattr('core.crm_store.get_crm_store', lambda: _CRM())
		out = LeadDiscovery(_AI({'candidates': [
			_cand('Acme', [{'signal': 'no quote here', 'force': 'push'}]),
		]}), _Search()).discover('Offer', ['clinics'])
		assert out['candidate_count'] == 0
		assert any('unquoted' in w for w in out['warnings'])

	def test_empty_offer_rejected(self):
		with pytest.raises(CapabilityInputError):
			LeadDiscovery(_AI('x'), _Search()).discover('', ['clinics'])

	def test_empty_segments_rejected(self):
		with pytest.raises(CapabilityInputError):
			LeadDiscovery(_AI('x'), _Search()).discover('Offer', [])

	def test_degraded_on_unparseable(self, monkeypatch):
		monkeypatch.setattr('core.crm_store.get_crm_store', lambda: _CRM())
		out = LeadDiscovery(_AI('garbage'), _Search()).discover('Offer', ['clinics'])
		assert out['status'] == 'degraded'
		assert out['candidate_count'] == 0


def _cand(org, signals):
	return _candidate(org, signals)


class TestScoring:
	def test_tier3_needs_push_and_winnability(self):
		signals = [
			{'force': 'push', 'family': 'incumbent_failure', 'evidence_quote': 'provider down'},
			{'force': 'push', 'family': 'finance_hire', 'job_bucket': 'buy', 'evidence_quote': 'hiring billing clerk'},
			{'force': 'pull', 'family': 'finance_hire', 'job_bucket': 'mixed', 'evidence_quote': 'head of revenue ops'},
		]
		score, tier = _score(signals)
		assert score > 0
		assert tier == 'tier_3'

	def test_pull_only_never_tier3(self):
		score, tier = _score([{'force': 'pull', 'evidence_quote': 'q'}] * 6)
		assert tier != 'tier_3'

	def test_posterior_dedupes_independence_keys(self):
		from capabilities._lead_ttps import posterior_odds
		dependent = [
			{'force': 'push', 'family': 'finance_hire', 'evidence_quote': 'hiring a billing clerk today'},
			{'force': 'push', 'family': 'finance_hire', 'evidence_quote': 'hiring a billing clerk today'},
		]
		independent = [
			{'force': 'push', 'family': 'finance_hire', 'evidence_quote': 'hiring a billing clerk today'},
			{'force': 'push', 'family': 'incumbent_failure', 'evidence_quote': 'current provider shut down billing'},
		]
		assert posterior_odds(independent) > posterior_odds(dependent)


class TestTTPMechanisms:
	"""One behavioural check per mechanism family across all 55 TTPs."""

	def test_registry_covers_ttP01_to_55(self):
		from capabilities import _lead_ttps as t
		ids = {entry['id'] for entry in t.TTPS}
		assert ids == {f'TTP-{n:02d}' for n in range(1, 56)}
		assert len(t.TTPS) == 55
		assert len(t.DISCOVERY_FAMILIES) == 19

	def test_decay_and_phase_transition(self):
		from capabilities._lead_ttps import decay_factor
		assert decay_factor({'family': 'finance_hire'}, 30) == 0.5
		assert decay_factor({'family': 'regulatory_deadline'}, 14) == 1.0
		assert decay_factor({'family': 'regulatory_deadline'}, 30) == 0.0

	def test_loss_relevance_and_copula(self):
		from capabilities._lead_ttps import posterior_odds
		plain = [{'force': 'push', 'family': 'finance_hire', 'evidence_quote': 'alpha beta gamma delta'}]
		lossy = [{'force': 'push', 'family': 'incumbent_failure', 'evidence_quote': 'alpha beta gamma delta'}]
		assert posterior_odds(lossy) > posterior_odds(plain)  # lambda_L = 1.5

	def test_winnability_and_conformal_gate(self):
		from capabilities._lead_ttps import conformal_width, tier_of, winnability
		signals = [{'force': 'push', 'family': 'incumbent_failure', 'job_bucket': 'buy', 'evidence_quote': 'q'}]
		assert winnability(signals) >= 0.45
		assert tier_of(signals, winnability(signals), conformal_width=0.9) == 'tier_2'
		assert conformal_width([]) == float('inf')
		assert conformal_width([0.1, 0.2, 0.3]) <= 0.3

	def test_urgency_cap_single_key(self):
		from capabilities._lead_ttps import urgency_cap
		assert urgency_cap([{'force': 'push', 'evidence_quote': 'q'}]) == 0.8

	def test_cold_start_and_k_anonymity(self):
		from capabilities._lead_ttps import KAnonymityViolation, cold_start_priors, cross_tenant_nudge, k_anonymised_count
		assert cold_start_priors(2, 30)['bayesian_active'] is False
		assert cold_start_priors(10, 10)['bayesian_active'] is True
		assert cross_tenant_nudge(5, 0.7)['applied'] is False
		assert cross_tenant_nudge(50, 0.7)['applied'] is True
		with pytest.raises(KAnonymityViolation):
			k_anonymised_count(3)

	def test_referral_liquidity_and_reputation(self):
		from capabilities._lead_ttps import liquidity_adjusted_reward, referral_reward, update_reputation
		assert referral_reward(True, True, 0.5) == 6.0
		assert referral_reward(False, True, 0.5) == 0.0
		assert liquidity_adjusted_reward(True, True, 0.5, liquidity_constrained=True)['immediate'] == 2.0
		assert update_reputation(0.9, False, False) < 0.9

	def test_peer_prediction_entropy_gate_and_graph(self):
		from capabilities._lead_ttps import graph_regularised_score, peer_prediction
		assert peer_prediction([0.9, 0.9, 0.9], [True, True, True])['applied'] is False
		assert peer_prediction([0.1, 0.9, 0.5], [False, True, True])['applied'] is True
		assert graph_regularised_score(1.0, [0.0], 1.0) < 1.0

	def test_thompson_cfr_and_recalibration(self):
		import random
		from capabilities._lead_ttps import (
			calibration_rollback_needed,
			cfr_menu_weights,
			recalibrate_lrs,
			thompson_allocate,
		)
		alloc = thompson_allocate(100, random.Random(7))
		assert sum(alloc.values()) == 100 or abs(sum(alloc.values()) - 100) <= 2
		weights = cfr_menu_weights({'a': [1.0, 1.0], 'b': [0.0, 0.0]}, exploration_rate=0.2)
		# Regret-matching: the high-regret entry (b, utility 0 vs best 1) gets the larger play weight.
		assert weights['b'] > weights['a']
		assert abs(sum(weights.values()) - 1.0) < 1e-5
		outcomes = [{'force': 'push', 'converted': True}] * 8 + [{'force': 'pull', 'converted': False}] * 8
		assert recalibrate_lrs(outcomes)['push'] > recalibrate_lrs([])['push']
		assert calibration_rollback_needed([0.1, 0.2, 0.3]) is True
		assert calibration_rollback_needed([0.3, 0.2, 0.1]) is False

	def test_governance_guards(self):
		import pytest as _pt
		from capabilities._lead_ttps import (
			RateLimiter,
			enforce_no_automated_contact,
			reverse_lookup_allowed,
			robots_allows,
			role_mailbox_only,
			tag_data_class,
		)
		assert tag_data_class('crm') == 'internal_first_party'
		assert tag_data_class('web') == 'external_public'
		with _pt.raises(PermissionError):
			enforce_no_automated_contact('send email to candidate')
		assert reverse_lookup_allowed([], 'x') is False
		assert reverse_lookup_allowed([{'source': 'x', 'consented': True, 'timestamp': '2026-01-01'}], 'x') is True
		assert role_mailbox_only(['info@acme.co.ke', 'jane.doe@acme.co.ke']) == ['info@acme.co.ke']
		limiter = RateLimiter(max_per_minute=2)
		assert limiter.allow(0.0) and limiter.allow(1.0)
		assert limiter.allow(2.0) is False
		assert robots_allows('https://a.co/x', 'User-agent: *\nDisallow: /x\n') is False
		assert robots_allows('https://a.co/y', 'User-agent: *\nDisallow: /x\n') is True

	def test_synthetic_quarantine_neutralises_lr(self):
		from capabilities._lead_ttps import mark_quarantined, posterior_odds
		signals = mark_quarantined([{
			'signal': 'buy buy buy', 'force': 'push', 'family': 'finance_hire',
			'evidence_quote': 'buy buy buy',
			'arrival_times': [0.0, 0.001, 0.002],
		}])
		assert signals[0]['quarantined'] is True
		assert posterior_odds(signals) < posterior_odds([{**signals[0], 'quarantined': False}])

	def test_batching_tier3_first(self):
		from capabilities._lead_ttps import batch_candidates
		cands = [
			{'tier': 'tier_2', 'signals': [{'force': 'pull', 'family': 'eoi'}], 'organisation': 'B'},
			{'tier': 'tier_3', 'signals': [{'force': 'push', 'family': 'incumbent_failure'}], 'organisation': 'A'},
		]
		batches = batch_candidates(cands)
		assert batches[0]['tier'] == 'tier_3'

	def test_menu_and_buy_or_build(self, monkeypatch):
		monkeypatch.setattr('core.crm_store.get_crm_store', lambda: _CRM())
		ld = LeadDiscovery(_AI('x'), _Search())
		assert len(ld.screening_menu()['menu']) == 6
		aid = ld.buy_or_build_aid({'title': 'Finance Assistant'}, 80000, 15000)
		assert aid['public_numbers_used'] is True
		assert 'makes no savings claim' in aid['markdown'].lower()

	def test_wrapped_surfaces(self, monkeypatch):
		monkeypatch.setattr('core.crm_store.get_crm_store', lambda: _CRM())
		ld = LeadDiscovery(_AI('x'), _Search())
		assert ld.guard_outreach('send outreach')['allowed'] is False
		assert ld.reverse_lookup([], 'x')['allowed'] is False
		assert ld.cross_tenant_nudge(3, 0.5)['applied'] is False
		assert ld.cold_start(0, 0)['mode'] == 'global'
		assert sum(v for v in ld.allocate_discovery(40, 'seed').values() if isinstance(v, int)) >= 38
		assert ld.dismiss('irrelevant')['effect'] == 'triggers term suppression'
		assert ld.graph_regularised(1.0, [0.0], 1.0)['score'] < 1.0
		assert ld.conformal([])['finite'] is False
		assert ld.conformal([0.1, 0.2])['tier3_allowed'] is True

	def test_source_health_kill_throttle(self, monkeypatch):
		monkeypatch.setattr('core.crm_store.get_crm_store', lambda: _CRM())
		ld = LeadDiscovery(_AI('x'), _Search())
		killed = ld.source_health([{'event': 'accepted'}] * 20)
		assert killed['killed'] is True
		throttled = ld.source_health([{'event': 'dismissed'}] * 9 + [{'event': 'accepted'}])
		assert throttled['throttled'] is True

	def test_reproducibility_audit(self, monkeypatch):
		monkeypatch.setattr('core.crm_store.get_crm_store', lambda: _CRM())
		ld = LeadDiscovery(_AI('x'), _Search())
		audit = ld.audit_reproducibility(
			[{'organisation': 'A', 'signals': [{'source_url': 'https://x.co', 'evidence_quote': 'hello world'}]}],
			{'https://x.co': 'say hello world loudly'},
		)
		assert audit['reproducibility_rate'] == 1.0
