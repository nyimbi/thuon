# capabilities/lead_discovery.py
"""
Lead discovery grounded in Lipa's opc-lead-gen4 plan (55 TTPs; see
capabilities/_lead_ttps.py for the registry and mechanisms).

Model:
- A winnable lead needs a buying window open (push), incumbent weakness
  (inertia falling) and a reachable claim; pure "pull" signals are context,
  never sufficient alone.
- Scoring is Bayesian with lineage-aware independence (TTP-21) and a
  copula discount for dependent signals (TTP-48), inside a prior-free
  ordinal tier fallback (TTP-25). Tier 3 requires a push signal,
  W(c) >= W_floor and a conformal width within epsilon (TTP-20/54).
- Every score point needs a verbatim quote (Lipa decision; TTP-27 audits
  reproducibility).
- Governance (TTP-41..47): external-public data only, no automated
  contact (this module has no send path by construction), role mailboxes
  only, robots/SSRF-safe fetching, k-anonymity floor, synthetic-signal
  quarantine.

The elicitation mechanisms (screening menu TTP-29, referral verification
TTP-30/31/51, peer prediction TTP-32/50, CFR menu optimisation TTP-49,
Thompson allocation TTP-34, source kill/throttle TTP-38/39, buy-or-build
aid TTP-55) are implemented as pure functions in _lead_ttps and exposed
through the methods below.
"""

import hashlib
import random
import re
import time

from core.ai_engine import AIModel
from core.capability_support import clamp, require_list, require_text, string_list, structured_call
from core.search_engine import SearchEngine
from capabilities import _lead_ttps as ttps

_FORCE_WEIGHTS = {'push': 3.0, 'friction_reduction': 2.0, 'pull': 1.0, 'inertia': 0.5}
_JOB_BUCKETS = ('build', 'buy', 'mixed')


def _candidate_id(org: str, url: str) -> str:
	digest = hashlib.sha1(f'{org}|{url}'.encode()).hexdigest()[:8]
	slug = re.sub(r'[^a-z0-9]+', '-', org.lower()).strip('-')[:40] or 'org'
	return f'{slug}-{digest}'


def _normalise_signals(raw, warnings: list[str]) -> list[dict]:
	signals: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'signal': item}
		if not isinstance(item, dict):
			continue
		text = str(item.get('signal') or item.get('finding') or '').strip()
		quote = str(item.get('evidence_quote') or item.get('quote') or '').strip()
		if not text:
			warnings.append('signal dropped: no text')
			continue
		if not quote:
			warnings.append(f'signal dropped (unquoted): {text[:60]}')
			continue
		force = str(item.get('force') or 'pull').lower().replace(' ', '_').replace('-', '_')
		if force == 'friction':
			force = 'friction_reduction'
		if force not in _FORCE_WEIGHTS:
			warnings.append(f'unknown force {force!r} for {text[:40]!r}; treated as pull')
			force = 'pull'
		bucket = str(item.get('job_bucket') or '').lower()
		source_url = str(item.get('source_url') or '')
		family = str(item.get('family') or force)
		signals.append({
			'signal': text,
			'force': force,
			'family': family,
			'evidence_type': str(item.get('evidence_type') or 'quote'),
			'evidence_quote': quote[:400],
			'source_url': source_url,
			'lineage_bucket': re.sub(r'^https?://', '', source_url).split('/')[0],
			'job_bucket': bucket if bucket in _JOB_BUCKETS else '',
			'data_class': ttps.tag_data_class(str(item.get('source_type') or 'external')),
			'arrival_times': [float(t) for t in item.get('arrival_times') or [] if isinstance(t, (int, float))],
		})
	return signals


def _score(signals: list[dict]) -> tuple[float, str]:
	"""Backward-compatible helper: tier from the TTP-20/25/54 rules."""
	w = ttps.winnability(signals)
	tier = ttps.tier_of(signals, w)
	score = clamp(ttps.rank_score(tier, w, signals), 0, 20, default=0)
	return round(score, 2), tier


def _dismissed_orgs(warnings: list[str]) -> set[str]:
	try:
		from core.crm_store import get_crm_store
		contacts = get_crm_store().search_contacts()
	except Exception as exc:
		warnings.append(f'dismissal lookup unavailable: {exc}')
		return set()
	out: set[str] = set()
	for c in contacts or []:
		if str(c.get('status') or '').lower() in ('dismissed', 'rejected', 'no'):
			org = str(c.get('organization') or '').strip().lower()
			if org:
				out.add(org)
	return out


def _feedback_counts() -> tuple[int, int]:
	"""TTP-24/35: Bayesian layer activates only with >=10 accepts and >=10 dismissals."""
	try:
		from core.feedback_store import get_feedback_store
		store = get_feedback_store()
		rows = store.similar_outcomes()
	except Exception:
		return 0, 0
	accepts = sum(1 for r in rows if str(r.get('outcome', '')).lower() == 'won')
	dismissed = sum(1 for r in rows if str(r.get('outcome', '')).lower() == 'lost')
	return accepts, dismissed


class LeadDiscovery:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def discover(
		self,
		offer_description: str,
		target_segments: list,
		locations: list | None = None,
		max_candidates: int = 10,
	) -> dict:
		require_text(offer_description=offer_description)
		require_list('target_segments', target_segments)
		segments = string_list(target_segments)
		if not segments:
			from core.capability_support import CapabilityInputError
			raise CapabilityInputError('target_segments must contain at least one segment')
		locs = string_list(locations) or ['Kenya']
		max_candidates = int(clamp(max_candidates, 1, 25, default=10))
		warnings: list[str] = []

		# TTP-41: every search adapter here is external-public; queries are public search.
		# TTP-34: Thompson allocation orders discovery families by sampled group capacity.
		seed = int(hashlib.sha1(offer_description.encode()).hexdigest()[:8], 16)
		allocation = ttps.thompson_allocate(24, random.Random(seed))

		def _group(family: dict) -> str:
			if family.get('modifier'):
				return 'modifier'
			return {'push': 'push_family', 'pull': 'pull_family'}.get(family.get('force'), 'friction_family')

		ordered_families = sorted(
			enumerate(ttps.DISCOVERY_FAMILIES),
			key=lambda pair: (-allocation.get(_group(pair[1]), 0), pair[0]),
		)
		queries: list[str] = []
		for _, family in ordered_families:
			if family.get('modifier'):
				continue
			for template in family.get('queries', [])[:1]:
				for segment in segments[:2]:
					for loc in locs[:1]:
						queries.append(template.format(segment=segment, loc=loc, role='finance'))

		limiter = ttps.RateLimiter(max_per_minute=120)  # TTP-44
		context_lines: list[str] = []
		for query in queries[:24]:
			if not limiter.allow(time.monotonic()):
				warnings.append('rate limit reached (TTP-44); further searches skipped')
				break
			try:
				for r in self.search_engine.search(query, num_results=3):
					context_lines.append(
						f"- {r.get('title', '')} ({r.get('url', '')}): {r.get('body', '')[:400]}"
					)
			except Exception as exc:
				warnings.append(f'search failed for {query[:60]!r}: {exc}')
		context = '\n'.join(context_lines)

		prompt = (
			f'You are a lead-qualification analyst. Find organisations that are '
			f'in a buying window for this offer, using customer-forces theory.\n\n'
			f'Offer: {offer_description[:1200]}\n'
			f'Target segments: {segments}\nLocations: {locs}\n\n'
			f'Search results:\n{context[:6000]}\n\n'
			'For each candidate organisation, extract signals and classify each '
			'by force: push (status quo becoming untenable), pull (attraction of '
			'a better outcome), inertia (resistance/incumbent strength, i.e. how '
			'weak the incumbent is), friction_reduction (uncertainty falling). '
			'Give each signal a family (finance_hire, incumbent_failure, '
			'procurement_award, regulatory_deadline, licence_grant, '
			'review_complaint, incorporation, status_incident, other) and, for '
			'job postings, job_bucket: build/buy/mixed (TTP-01). Every signal '
			'MUST include evidence_quote: a verbatim quote from the search '
			'result that supports it.\n'
			'Return JSON with keys: candidates (list with: organisation, signals '
			'(list with: signal, force, family, evidence_quote, source_url, job_bucket)), summary.'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['candidates'],
			optional_keys=['summary'],
		)
		warnings += list(result.get('warnings') or [])

		dismissed = _dismissed_orgs(warnings)
		accepts, dismissals = _feedback_counts()
		bayesian_active = accepts >= 10 and dismissals >= 10  # TTP-24/25

		candidates: list[dict] = []
		seen_ids: set[str] = set()
		for item in result.get('candidates') if isinstance(result.get('candidates'), list) else []:
			if not isinstance(item, dict):
				continue
			org = str(item.get('organisation') or item.get('organization') or '').strip()
			if not org:
				warnings.append('candidate dropped: no organisation name')
				continue
			if org.lower() in dismissed:
				warnings.append(f'candidate {org!r} skipped: previously dismissed')
				continue
			signals = ttps.mark_quarantined(_normalise_signals(item.get('signals'), warnings))  # TTP-47
			if not signals:
				continue
			cid = _candidate_id(org, signals[0]['source_url'])
			if cid in seen_ids:
				continue
			seen_ids.add(cid)

			w = ttps.winnability(signals)
			tier = ttps.tier_of(signals, w)
			odds = ttps.posterior_odds(signals)
			score = ttps.rank_score(tier, w, signals)
			if bayesian_active:
				# TTP-24: within-tier ordering by posterior odds.
				score = round(score + min(odds, 100.0) * 0.01, 4)
			candidates.append({
				'id': cid,
				'organisation': org,
				'signals': signals,
				'score': score,
				'posterior_odds': round(odds, 2),
				'winnability': round(w, 4),
				'tier': tier,
				'has_push_signal': any(s['force'] == 'push' for s in signals),
				'quarantined_signal_count': sum(1 for s in signals if s.get('quarantined')),
			})

		candidates.sort(key=lambda c: -c['score'])
		candidates = candidates[:max_candidates]

		out: dict = {
			'offer': offer_description[:300],
			'target_segments': segments,
			'locations': locs,
			'candidates': candidates,
			'candidate_count': len(candidates),
			'tier_3_count': sum(1 for c in candidates if c['tier'] == 'tier_3'),
			'batches': ttps.batch_candidates(candidates),  # TTP-52
			'discovery_allocation': allocation,  # TTP-34
			'ttp_count': len(ttps.TTPS),
			'ranking_mode': 'bayesian' if bayesian_active else 'ordinal',  # TTP-24/25
			'summary': str(result.get('summary') or ''),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out

	# ── Elicitation & learning surfaces (TTP-29..55, 37..40) ─────────────────

	def screening_menu(self) -> dict:
		"""TTP-29: trigger-typed entry points; the choice reveals prospect type."""
		return {
			'menu': ttps.SCREENING_MENU,
			'status': 'success',
			'warnings': [],
		}

	def menu_regret(self, choices: list[dict]) -> dict:
		"""TTP-49: counterfactual regret of recorded menu choices (CFR-lite)."""
		return {**ttps.menu_counterfactual_regret(choices), 'status': 'success'}

	def verify_referral(self, confirmed: bool, converted: bool, reputation: float, liquidity_constrained: bool = False) -> dict:
		"""TTP-30/31/51: hybrid reward + reputation update (pure)."""
		rep_after = ttps.update_reputation(reputation, confirmed, converted)
		return {
			'reward': ttps.referral_reward(confirmed, converted, reputation),
			'liquidity_adjusted': ttps.liquidity_adjusted_reward(confirmed, converted, reputation, liquidity_constrained),
			'new_reputation': rep_after,
			'suspended': rep_after < 0.3,
			'status': 'success',
		}

	def allocate_discovery(self, capacity: int, seed_text: str = '') -> dict:
		"""TTP-34: Thompson-sampled capacity allocation across discovery groups."""
		seed = int(hashlib.sha1(seed_text.encode()).hexdigest()[:8], 16) if seed_text else 42
		return {**ttps.thompson_allocate(capacity, random.Random(seed)), 'status': 'success'}

	def cold_start(self, accepts: int, dismissals: int) -> dict:
		"""TTP-35: global priors until the merchant has >=10 accepts and >=10 dismissals."""
		return {**ttps.cold_start_priors(accepts, dismissals), 'status': 'success'}

	def cross_tenant_nudge(self, cohort_size: int, aggregate_value: float) -> dict:
		"""TTP-36/45: aggregate-only nudge, suppressed below k=10."""
		return {**ttps.cross_tenant_nudge(cohort_size, aggregate_value), 'status': 'success'}

	def recalibration(self, outcomes: list[dict], quarterly_brier: list[float]) -> dict:
		"""TTP-40: smoothed empirical LRs + two-quarter-worsening rollback flag."""
		return {
			'lr_table': ttps.recalibrate_lrs(outcomes),
			'rollback_needed': ttps.calibration_rollback_needed(quarterly_brier),
			'status': 'success',
		}

	def guard_outreach(self, action: str) -> dict:
		"""TTP-42: refuse any automated-contact action through this capability."""
		try:
			ttps.enforce_no_automated_contact(action)
		except PermissionError as exc:
			return {'allowed': False, 'reason': str(exc), 'status': 'refused'}
		return {'allowed': True, 'status': 'success'}

	def reverse_lookup(self, attestations: list[dict], source: str) -> dict:
		"""TTP-46: reverse-lookup stays disabled without a consent attestation."""
		return {'allowed': ttps.reverse_lookup_allowed(attestations, source), 'status': 'success'}

	def cfr_weights(self, entry_utilities: dict) -> dict:
		"""TTP-49: regret-matching menu weights from aligned per-round utilities."""
		return {'weights': ttps.cfr_menu_weights(entry_utilities), 'status': 'success'}

	def graph_regularised(self, base_score: float, neighbours: list[float], own_report: float, eta: float = 0.1) -> dict:
		"""TTP-50: Laplacian-penalised peer score (eta bounded)."""
		return {'score': ttps.graph_regularised_score(base_score, neighbours, own_report, eta), 'status': 'success'}

	def conformal(self, calibration_errors: list[float]) -> dict:
		"""TTP-54: split-conformal interval width; Tier-3 gate demotes on width > epsilon."""
		width = ttps.conformal_width(calibration_errors)
		return {
			'width': None if width == float('inf') else width,
			'finite': width != float('inf'),
			'tier3_allowed': width <= 0.4,
			'status': 'success',
		}

	def peer_prediction(self, reports: list[float], outcomes: list[bool]) -> dict:
		"""TTP-32: entropy-gated peer prediction scoring."""
		return {**ttps.peer_prediction(reports, outcomes), 'status': 'success'}

	def dismiss(self, reason: str) -> dict:
		"""TTP-33: dismiss-reason taxonomy and its system effect."""
		return {**ttps.dismiss_effect(reason), 'status': 'success'}

	def record_feedback(self, event: str, organisation: str, source_family: str = '') -> dict:
		"""TTP-37: accept/dismiss/outcome capture (memory episode)."""
		warnings: list[str] = []
		saved = False
		try:
			from core.memory_store import get_memory_store
			get_memory_store().log_episode(
				session_id='lead-discovery',
				event_type=f'lead_{event}',
				content=f'{event} {organisation} ({source_family})',
				metadata={'organisation': organisation, 'source_family': source_family},
			)
			saved = True
		except Exception as exc:
			warnings.append(f'feedback persistence failed: {exc}')
		return {
			'event': event,
			'organisation': organisation,
			'saved': saved,
			'status': 'success' if saved else 'degraded',
			'warnings': warnings,
		}

	def source_health(self, outcomes: list[dict]) -> dict:
		"""TTP-38/39: kill/throttle criteria over recorded outcomes."""
		return {**ttps.source_health(outcomes), 'status': 'success'}

	def buy_or_build_aid(self, role_scope: dict, public_salary: float | None = None,
	                     subscription_price: float | None = None, currency: str = 'KES') -> dict:
		"""TTP-55: voluntary-revelation decision aid (public numbers only)."""
		return {**ttps.buy_or_build_aid(role_scope or {}, public_salary, subscription_price, currency),
		        'status': 'success'}

	def audit_reproducibility(self, candidates: list[dict], fetched_texts: dict[str, str]) -> dict:
		"""
		TTP-27: sample-check that every quoted evidence string appears in the
		fetched source text. Targets >=95% reproduced.
		"""
		checked = 0
		reproduced = 0
		failures: list[dict] = []
		for candidate in candidates:
			for signal in candidate.get('signals') or []:
				url = str(signal.get('source_url') or '')
				text = fetched_texts.get(url, '')
				if not url or not text:
					continue
				checked += 1
				quote = str(signal.get('evidence_quote') or '')
				if quote and quote[:80] in text:
					reproduced += 1
				else:
					failures.append({
						'organisation': candidate.get('organisation', ''),
						'source_url': url,
						'quote': quote[:120],
					})
		rate = round(reproduced / checked, 4) if checked else None
		return {
			'checked': checked,
			'reproduced': reproduced,
			'reproducibility_rate': rate,
			'below_target': rate is not None and rate < 0.95,
			'failures': failures,
			'status': 'success',
			'warnings': [],
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'lead_discovery': {'description': 'Prospect lead discovery from Lipa opc-lead-gen4 (55 TTPs): search-driven signal '
	                'extraction classified by customer forces (push/pull/inertia/friction), '
	                'quote-grounded evidence, deterministic scoring with the Tier-3 push gate.',
	 'method': 'discover',
	 'params': [{'name': 'offer_description',
	             'type': 'str',
	             'required': True,
	             'description': 'What we sell and to whom'},
	            {'name': 'target_segments',
	             'type': 'list',
	             'required': True,
	             'description': 'Target customer segments'},
	            {'name': 'locations',
	             'type': 'list',
	             'required': False,
	             'default': ['Kenya'],
	             'description': 'Geographies to search'},
	            {'name': 'max_candidates',
	             'type': 'int',
	             'required': False,
	             'default': 10,
	             'description': 'Max ranked candidates (1-25)'}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.lead_discovery',
	 'class': 'LeadDiscovery',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
