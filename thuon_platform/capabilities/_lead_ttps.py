# capabilities/_lead_ttps.py
"""
The 55 TTPs of Lipa opc-lead-gen4 (revision 2), as data + pure mechanisms.

Categories:
  A Discovery (TTP-01..19)     — signal families with query templates
  B Qualification (TTP-20..28, 48, 53)
  C Elicitation (TTP-29..36, 49, 50, 51, 55)
  D Learning (TTP-37..40, 54)
  E Governance (TTP-41..47)
  F Presentation (TTP-52)

Everything here is deterministic and side-effect free (randomness only where
the mechanism requires it, e.g. Thompson sampling, and always seeded by the
caller) so the whole mechanism can be unit-tested without network or LLM.
"""
from __future__ import annotations

import math
import random
import re
from collections import Counter, defaultdict

# ── A. Discovery families (TTP-01..19) ──────────────────────────────────────
# force: push | pull | friction_reduction | inertia
# half_life_days: None for modifiers (TTP-05, TTP-10) — they adjust, not discover.

DISCOVERY_FAMILIES: list[dict] = [
	{'ttp': 'TTP-01', 'family': 'finance_hire', 'name': 'Role-agnostic finance-function hire detection', 'force': 'push', 'half_life_days': 30, 'decay': 'exp', 'queries': ['{segment} {loc} hiring {role}', '{segment} {loc} bookkeeper OR accounts assistant jobs']},
	{'ttp': 'TTP-02', 'family': 'incumbent_failure', 'name': 'Incumbent failure monitoring', 'force': 'push', 'half_life_days': 7, 'decay': 'exp', 'queries': ['{segment} {loc} provider outage OR price increase OR shutdown']},
	{'ttp': 'TTP-03', 'family': 'procurement_award', 'name': 'Procurement award ingestion', 'force': 'push', 'half_life_days': 30, 'decay': 'exp', 'queries': ['{segment} {loc} contract award winner']},
	{'ttp': 'TTP-04', 'family': 'eoi', 'name': 'Pre-award EOI and pre-qualification tracking', 'force': 'pull', 'half_life_days': 60, 'decay': 'exp', 'queries': ['{segment} {loc} expression of interest OR prequalification']},
	{'ttp': 'TTP-05', 'family': 'regulatory_deadline', 'name': 'Regulatory deadline mapping', 'force': 'push', 'half_life_days': 14, 'decay': 'phase', 'modifier': True, 'queries': ['{segment} {loc} tax filing deadline compliance']},
	{'ttp': 'TTP-06', 'family': 'licence_grant', 'name': 'Licence grant tracking', 'force': 'push', 'half_life_days': 60, 'decay': 'exp', 'queries': ['{segment} {loc} licence granted regulator']},
	{'ttp': 'TTP-07', 'family': 'paybill_first_seen', 'name': 'Paybill and till first-seen detection', 'force': 'pull', 'half_life_days': 45, 'decay': 'exp', 'queries': ['{segment} {loc} paybill OR till number']},
	{'ttp': 'TTP-08', 'family': 'dns_mx_transition', 'name': 'DNS and MX transition detection', 'force': 'friction_reduction', 'half_life_days': 30, 'decay': 'exp', 'queries': ['{segment} {loc} migration OR rebranding OR new website']},
	{'ttp': 'TTP-09', 'family': 'status_incident', 'name': 'Public status-page incident mapping', 'force': 'push', 'half_life_days': 7, 'decay': 'exp', 'queries': ['{segment} {loc} service outage incident status']},
	{'ttp': 'TTP-10', 'family': 'review_complaint', 'name': 'Competitor review complaint extraction', 'force': 'friction_reduction', 'half_life_days': 30, 'decay': 'exp', 'modifier': True, 'queries': ['{segment} {loc} reviews complaints invoicing OR billing problems']},
	{'ttp': 'TTP-11', 'family': 'incorporation', 'name': 'Incorporation cohort scanning', 'force': 'pull', 'half_life_days': 180, 'decay': 'exp', 'queries': ['{segment} {loc} new company registered launched']},
	{'ttp': 'TTP-12', 'family': 'trade', 'name': 'Import/export manifest signals', 'force': 'push', 'half_life_days': 60, 'decay': 'exp', 'queries': ['{segment} {loc} import OR export expansion']},
	{'ttp': 'TTP-13', 'family': 'website_change', 'name': 'Website and checkout change detection', 'force': 'push', 'half_life_days': 30, 'decay': 'exp', 'queries': ['{segment} {loc} new website OR checkout OR pricing page']},
	{'ttp': 'TTP-14', 'family': 'app_release', 'name': 'App-store release-note mining', 'force': 'pull', 'half_life_days': 45, 'decay': 'exp', 'queries': ['{segment} {loc} app update release notes']},
	{'ttp': 'TTP-15', 'family': 'trade_fair', 'name': 'Trade-fair exhibitor lists', 'force': 'pull', 'half_life_days': 14, 'decay': 'exp', 'queries': ['{segment} {loc} exhibitor trade fair expo']},
	{'ttp': 'TTP-16', 'family': 'accelerator', 'name': 'Accelerator cohort pages', 'force': 'pull', 'half_life_days': 90, 'decay': 'exp', 'queries': ['{segment} accelerator cohort startup {loc}']},
	{'ttp': 'TTP-17', 'family': 'association', 'name': 'Industry association member lists', 'force': 'pull', 'half_life_days': 180, 'decay': 'exp', 'queries': ['{segment} {loc} association members directory']},
	{'ttp': 'TTP-18', 'family': 'locale_expansion', 'name': 'Language and locale expansion detection', 'force': 'push', 'half_life_days': 90, 'decay': 'exp', 'queries': ['{segment} {loc} expanding into OR launching in']},
	{'ttp': 'TTP-19', 'family': 'contract_pattern', 'name': 'Public contract and invoice numbering pattern analysis', 'force': 'pull', 'half_life_days': 180, 'decay': 'exp', 'queries': ['{segment} {loc} tender invoice contract notice']},
]

_FAMILY_INDEX = {f['family']: f for f in DISCOVERY_FAMILIES}

# ── B. Qualification ────────────────────────────────────────────────────────

# Likelihood ratios by force (theory-informed priors, TTP-34/35; recalibrated
# by TTP-40 when feedback exists).
_DEFAULT_LR = {'push': 4.0, 'friction_reduction': 2.5, 'pull': 1.8, 'inertia': 1.2}
_LOSS_RELEVANT_FAMILIES = {'regulatory_deadline', 'incumbent_failure', 'status_incident', 'licence_grant'}
_LOSS_LAMBDA = 1.5  # TTP-22 prospect-theory loss aversion
_THETA_LINEAGE = 0.6  # TTP-21/48 lineage similarity threshold
_COPULA_DELTA = 0.5  # TTP-48 discount for dependent secondary signals


def independence_key(signal: dict) -> tuple[str, str, str]:
	"""TTP-21: (source_family, evidence_type, lineage_bucket)."""
	family = str(signal.get('family') or signal.get('force') or 'pull')
	evidence = str(signal.get('evidence_type') or 'quote')
	bucket = str(signal.get('lineage_bucket') or signal.get('source_url') or '')
	return (family, evidence, bucket)


def lineage_similarity(quote_a: str, quote_b: str) -> float:
	"""TTP-48: Jaccard similarity over quote token sets."""
	def tokens(text: str) -> set[str]:
		return set(re.findall(r'[a-z0-9]{4,}', str(text or '').lower()))
	a, b = tokens(quote_a), tokens(quote_b)
	if not a or not b:
		return 0.0
	return len(a & b) / len(a | b)


def decay_factor(signal: dict, age_days: float) -> float:
	"""TTP-23/53: exponential, or phase-transition for deadline families."""
	family = _FAMILY_INDEX.get(str(signal.get('family') or ''))
	if family is None:
		half_life, form = 30.0, 'exp'
	else:
		half_life = float(family.get('half_life_days') or 30)
		form = family.get('decay', 'exp')
	age = max(0.0, float(age_days or 0))
	if form == 'phase':
		# Full value until the deadline passes, then a grace tail, then zero.
		return 1.0 if age <= half_life + 7 else 0.0
	return 0.5 ** (age / half_life)


def posterior_odds(
	signals: list[dict],
	base_rate: float = 0.05,
	lr_table: dict[str, float] | None = None,
) -> float:
	"""
	TTP-21/24: product over DISTINCT independence keys only, with the
	TTP-48 copula discount applied to dependent secondary signals.
	"""
	lr = lr_table or _DEFAULT_LR
	odds = base_rate / max(1e-9, 1.0 - base_rate)
	seen_keys: set[tuple] = set()
	kept_quotes: list[str] = []
	for signal in signals:
		key = independence_key(signal)
		if key in seen_keys:
			continue
		seen_keys.add(key)
		factor = float(lr.get(str(signal.get('force') or 'pull'), 1.8))
		if str(signal.get('family') or '') in _LOSS_RELEVANT_FAMILIES:
			factor *= _LOSS_LAMBDA  # TTP-22
		quote = str(signal.get('evidence_quote') or '')
		if signal.get('quarantined'):
			factor = 1.0  # TTP-47: quarantined signals carry LR=1.0 pending review
		# TTP-48: discount when lineage overlaps an already-counted signal.
		elif any(lineage_similarity(quote, kept) > _THETA_LINEAGE for kept in kept_quotes):
			factor = 1.0 + (factor - 1.0) * _COPULA_DELTA
		kept_quotes.append(quote)
		odds *= factor
	return odds


def winnability(signals: list[dict], proxies: dict | None = None) -> float:
	"""
	TTP-26: W(c) = sigmoid(b0 + b1*IV + b2*BGM + b3*ACC - b4*CD).
	Proxies are computed from signals when not supplied; coefficients are
	expert-set until calibration data exists (flagged in the return via
	`calibrated` in the caller).
	"""
	proxies = proxies or {}
	families = {str(s.get('family') or '') for s in signals}

	iv = proxies.get('incumbent_vulnerability')
	if iv is None:
		iv = 1.0 if ({'incumbent_failure', 'status_incident', 'review_complaint'} & families) else 0.0
	bgm = proxies.get('buying_group_motion')
	if bgm is None:
		roles = {str(s.get('job_bucket') or '') for s in signals if s.get('job_bucket')}
		bgm = min(1.0, len(roles) / 2) if roles else 0.0
	acc = proxies.get('access', 0.5)
	cd = proxies.get('competitive_density', 0.3)
	z = -1.2 + 1.1 * float(iv) + 0.8 * float(bgm) + 0.7 * float(acc) - 0.6 * float(cd)
	return 1.0 / (1.0 + math.exp(-z))


def tier_of(signals: list[dict], w: float, w_floor: float = 0.45, conformal_width: float | None = None, epsilon_conf: float = 0.4) -> str:
	"""
	TTP-20/25/54: Tier 3 needs a push signal, W >= floor, and (when a
	conformal width is supplied) width <= epsilon; Tier 2 is contextual;
	Tier 1 is fit-only.
	"""
	forces = {str(s.get('force') or '') for s in signals}
	has_push = 'push' in forces
	has_pull = 'pull' in forces
	if has_push and w >= w_floor and (conformal_width is None or conformal_width <= epsilon_conf):
		return 'tier_3'
	if has_pull or has_push:
		return 'tier_2'
	return 'tier_1'


def urgency_cap(signals: list[dict]) -> float:
	"""TTP-28: one independent signal caps urgency at 80% (8000 bp)."""
	keys = {independence_key(s) for s in signals}
	return 1.0 if len(keys) >= 2 else 0.8


def rank_score(tier: str, w: float, signals: list[dict], age_days: float = 0.0) -> float:
	"""TTP-11-ish composite: tier weight × W × decayed evidence sum (capped)."""
	tier_weight = {'tier_1': 1.0, 'tier_2': 2.0, 'tier_3': 3.0}.get(tier, 1.0)
	evidence = sum(
		decay_factor(s, age_days) * (1.0 if s.get('evidence_quote') else 0.0)
		for s in signals
	)
	return round(tier_weight * w * min(evidence, 4.0) * urgency_cap(signals), 4)


# ── C. Elicitation ────────────────────────────────────────────────────────

SCREENING_MENU: list[dict] = [
	{'entry': 'I just started taking payments', 'reveals': 'early_stage'},
	{'entry': 'I just won a contract', 'reveals': 'procurement_award'},
	{'entry': 'My accountant is asking for records I cannot produce', 'reveals': 'reconciliation_failure'},
	{'entry': 'My current tool just failed', 'reveals': 'incumbent_failure'},
	{'entry': 'I am hiring someone to do the books', 'reveals': 'finance_hire_buy'},
	{'entry': 'I am deciding whether to build or buy finance tooling', 'reveals': 'build_buy_evaluation'},
]


def menu_counterfactual_regret(choices: list[dict], max_exploration_rate: float = 0.2) -> dict:
	"""TTP-49 (lite): empirical regret of the chosen menu entry per revealed type."""
	regrets: list[float] = []
	for choice in choices or []:
		best = float(choice.get('best_utility') or 0)
		chosen = float(choice.get('chosen_utility') or 0)
		regrets.append(max(0.0, best - chosen))
	mean_regret = sum(regrets) / len(regrets) if regrets else 0.0
	return {
		'mean_regret': round(mean_regret, 4),
		'n': len(regrets),
		'exploration_rate': max_exploration_rate,
		'note': 'CFR-lite: regret tracked from recorded choices; exploration capped.',
	}


def referral_reward(confirmed: bool, converted: bool, reputation: float, rho_micro: float = 1.0, rho_deferred: float = 10.0) -> float:
	"""TTP-31/51: hybrid reward; micro component only on confirmation."""
	if not confirmed:
		return 0.0
	return rho_micro + (rho_deferred * max(0.0, min(1.0, reputation)) if converted else 0.0)


def update_reputation(current: float, confirmed: bool, converted: bool, gamma: float = 0.3) -> float:
	"""TTP-31: exponential reputation update; denials drag it down."""
	outcome = 1.0 if (confirmed and converted) else (0.5 if confirmed else 0.0)
	return round((1 - gamma) * current + gamma * outcome, 4)


def shannon_entropy(probabilities: list[float]) -> float:
	"""TTP-32: H(P) = -sum(p log p); threshold gates peer-prediction use."""
	return -sum(p * math.log(p) for p in probabilities if p > 0)


def peer_prediction(reports: list[float], outcomes: list[bool], h_min: float = 0.5) -> dict:
	"""
	TTP-32: Brier-scored peer prediction, applied only when the cohort's
	report entropy exceeds H_min (else flagged unreliable, not applied).
	"""
	if not reports or len(reports) != len(outcomes):
		return {'applied': False, 'reason': 'empty or mismatched cohort', 'brier': None, 'entropy': 0.0}
	mean_report = sum(reports) / len(reports)
	entropy = shannon_entropy([mean_report, 1.0 - mean_report]) if 0 < mean_report < 1 else 0.0
	brier = sum((r - (1.0 if o else 0.0)) ** 2 for r, o in zip(reports, outcomes)) / len(reports)
	applied = entropy > h_min
	return {
		'applied': applied,
		'entropy': round(entropy, 4),
		'brier': round(brier, 4),
		'reason': 'entropy above threshold' if applied else 'entropy below H_min: cohort too concentrated, scoring rule not applied',
	}


def graph_regularised_score(base_score: float, neighbours: list[float], own_report: float, eta: float = 0.1) -> float:
	"""TTP-50: Laplacian penalty, eta bounded to preserve strict properness."""
	eta = max(0.0, min(0.5, float(eta)))
	penalty = eta * sum((own_report - n) ** 2 for n in neighbours)
	return round(base_score - penalty, 4)


_THOMPSON_PRIORS = {
	'push_family': (8.0, 2.0),
	'pull_family': (4.0, 4.0),
	'friction_family': (5.0, 3.0),
	'modifier': (3.0, 5.0),
}


def thompson_allocate(capacity: int, rng: random.Random, priors: dict[str, tuple[float, float]] | None = None) -> dict[str, int]:
	"""TTP-34: allocate discovery capacity by Beta posterior sampling."""
	priors = priors or _THOMPSON_PRIORS
	draws = {name: rng.betavariate(a, b) for name, (a, b) in priors.items()}
	total = sum(draws.values()) or 1.0
	return {
		name: int(round(capacity * value / total))
		for name, value in draws.items()
	}


_DISMISS_TAXONOMY = {
	'factual_error': 'triggers source audit',
	'irrelevant': 'triggers term suppression',
	'already_customer': 'suppress organisation',
	'bad_timing': 'reduces urgency weight',
	'other': 'recorded for review',
}


def dismiss_effect(reason: str) -> dict:
	"""TTP-33: fixed taxonomy with the system effect each reason triggers."""
	reason = str(reason or 'other').strip().lower()
	return {'reason': reason if reason in _DISMISS_TAXONOMY else 'other',
	        'effect': _DISMISS_TAXONOMY.get(reason, _DISMISS_TAXONOMY['other'])}


# ── D. Learning ───────────────────────────────────────────────────────────

def source_health(outcomes: list[dict]) -> dict:
	"""
	TTP-38/39: kill at >=20 accepts and 0 conversions in-window; throttle at
	>60% dismissals over the last 50.
	"""
	recent = outcomes[-50:] if outcomes else []
	dismissals = sum(1 for o in recent if o.get('event') == 'dismissed')
	accepts = sum(1 for o in recent if o.get('event') == 'accepted')
	conversions = sum(1 for o in recent if o.get('event') == 'converted')
	throttled = len(recent) >= 10 and dismissals / max(1, len(recent)) > 0.6
	killed = accepts >= 20 and conversions == 0
	return {
		'candidates_seen': len(recent),
		'accepts': accepts,
		'dismissals': dismissals,
		'conversions': conversions,
		'throttled': throttled,
		'killed': killed,
		'capacity_factor': 0.0 if killed else (0.5 if throttled else 1.0),
	}


def brier_score(predictions: list[float], outcomes: list[bool]) -> float | None:
	"""TTP-40: mean squared error of probabilistic predictions."""
	if not predictions or len(predictions) != len(outcomes):
		return None
	return round(sum((p - (1.0 if o else 0.0)) ** 2 for p, o in zip(predictions, outcomes)) / len(predictions), 4)


def conformal_width(calibration_errors: list[float], alpha: float = 0.1) -> float:
	"""
	TTP-54: split-conformal width from held-out absolute errors.
	Returns the (1-alpha) quantile (with the finite-sample correction),
	or inf when there is no calibration data.
	"""
	if not calibration_errors:
		return float('inf')
	errors = sorted(calibration_errors)
	n = len(errors)
	k = min(n, math.ceil((n + 1) * (1 - alpha)) - 1)
	return float(errors[max(0, k - 1)])


# ── E. Governance ─────────────────────────────────────────────────────────

_ROLE_MAILBOX = re.compile(r'^(info|sales|support|hello|contact|enquiries|inquiries|admin)@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')


def role_mailbox_only(addresses: list[str]) -> list[str]:
	"""TTP-43: keep role mailboxes only; named-person addresses are dropped."""
	return [a for a in (addresses or []) if _ROLE_MAILBOX.match(str(a).strip().lower())]


def token_entropy(text: str) -> float:
	"""TTP-47: Shannon entropy of the token distribution (synthetic-data check)."""
	tokens = re.findall(r'[a-z0-9]+', str(text or '').lower())
	if not tokens:
		return 0.0
	counts = Counter(tokens)
	total = len(tokens)
	return shannon_entropy([c / total for c in counts.values()])


def arrival_variance(times: list[float]) -> float:
	"""TTP-47: variance of inter-arrival gaps; near-zero suggests automation."""
	if len(times) < 3:
		return 0.0
	gaps = [b - a for a, b in zip(times, times[1:])]
	mean = sum(gaps) / len(gaps)
	return sum((g - mean) ** 2 for g in gaps) / len(gaps)


def synthetic_quarantine(text: str, times: list[float], entropy_floor: float = 2.0, variance_floor: float = 0.01) -> bool:
	"""TTP-47: sub-threshold entropy AND near-zero arrival variance → quarantine."""
	return token_entropy(text) < entropy_floor and arrival_variance(times) < variance_floor


class KAnonymityViolation(ValueError):
	"""Raised when an aggregate would fall below the k-anonymity floor (TTP-36/45)."""


def k_anonymised_count(n: int, k_min: int = 10) -> int:
	"""TTP-45: aggregates below k are refused, never returned."""
	if int(n) < k_min:
		raise KAnonymityViolation(f'cohort size {n} below k={k_min} floor')
	return int(n)


# ── F. Presentation ───────────────────────────────────────────────────────

def batch_candidates(candidates: list[dict], batch_size: int = 5) -> list[dict]:
	"""
	TTP-52: cluster by primary push-signal family within tier boundaries.
	Tier 3 always surfaces before Tier 2 batches.
	"""
	def primary_family(candidate: dict) -> str:
		for signal in candidate.get('signals') or []:
			if str(signal.get('force') or '') == 'push':
				return str(signal.get('family') or 'push')
		for signal in candidate.get('signals') or []:
			return str(signal.get('family') or signal.get('force') or 'other')
		return 'other'

	batches: list[dict] = []
	groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
	for candidate in candidates:
		groups[(str(candidate.get('tier') or 'tier_1'), primary_family(candidate))].append(candidate)

	for (tier, family), members in sorted(groups.items(), key=lambda kv: (kv[0][0] != 'tier_3', kv[0][0], kv[0][1])):
		for i in range(0, len(members), max(1, batch_size)):
			batches.append({'tier': tier, 'family': family, 'candidates': members[i:i + batch_size]})
	return batches


# ── TTP-55 buy-or-build aid ───────────────────────────────────────────────

def buy_or_build_aid(role_scope: dict, public_salary: float | None, subscription_price: float | None, currency: str = 'KES') -> dict:
	"""TTP-55: decision-framework document (not a savings claim). Returns markdown + a cost comparison when both inputs are public numbers."""
	lines = [
		'# Build or Buy? A decision framework',
		'',
		'This aid compares the public scope of the roles being advertised against',
		'the public pricing of buying. It makes no savings claim: the factors',
		'below (volume, jurisdiction, transaction complexity, retention risk)',
		'determine which side is right for a firm of your size.',
		'',
	]
	if role_scope:
		lines.append('## The role as advertised')
		for key, value in role_scope.items():
			lines.append(f'- {key}: {value}')
		lines.append('')
	if public_salary is not None and subscription_price is not None:
		annual_hire = float(public_salary) * 12
		lines += [
			'## Public numbers',
			'- Advertised role, public salary survey: '
			f'{currency} {float(public_salary):,.0f}/month ({currency} {annual_hire:,.0f}/year, salary only)',
			f'- Subscription, public pricing: {currency} {float(subscription_price):,.0f}/month',
			'- Excluded from both: benefits, equipment, taxes, recruitment and training (the hire); '
			'implementation and migration time (the subscription).',
			'',
		]
	lines += [
		'## Factors to weigh',
		'- Transaction volume and growth trajectory',
		'- Regulatory deadlines that make timing non-negotiable',
		'- How much of the work is judgement vs. processing',
		'- What happens if the hire or the vendor fails',
		'',
		'Engagement with this aid is recorded anonymously (session-level only).',
		'Identification is voluntary.',
	]
	return {
		'markdown': '\n'.join(lines),
		'public_numbers_used': public_salary is not None and subscription_price is not None,
		'identification': 'voluntary_only',
	}


# ── C2. Cold start, liquidity, CFR, recalibration (TTP-35/36/40/49/51) ────

def cold_start_priors(accepts: int, dismissals: int) -> dict:
	"""TTP-35: global k-anonymised priors until >=10 accepts AND >=10 dismissals."""
	active = accepts >= 10 and dismissals >= 10
	return {
		'mode': 'merchant_specific' if active else 'global',
		'bayesian_active': active,
		'lr_table': dict(_DEFAULT_LR),
		'accepts': int(accepts),
		'dismissals': int(dismissals),
	}


def cross_tenant_nudge(cohort_size: int, aggregate_value: float, k_min: int = 10) -> dict:
	"""TTP-36: aggregate-only nudge; suppressed below the k-anonymity floor."""
	try:
		n = k_anonymised_count(cohort_size, k_min)
	except KAnonymityViolation as exc:
		return {'applied': False, 'reason': str(exc), 'value': None, 'cohort_size': int(cohort_size)}
	return {'applied': True, 'value': aggregate_value, 'cohort_size': n}


def liquidity_adjusted_reward(
	confirmed: bool,
	converted: bool,
	reputation: float,
	liquidity_constrained: bool = False,
	rho_micro: float = 1.0,
	rho_deferred: float = 10.0,
) -> dict:
	"""
	TTP-51: liquidity-constrained referrers get a doubled immediate micro
	component (individual rationality now), while the deferred
	reputation-weighted component stays conversion-contingent (moral hazard).
	"""
	if not confirmed:
		return {'total': 0.0, 'immediate': 0.0, 'deferred': 0.0}
	immediate = rho_micro * (2.0 if liquidity_constrained else 1.0)
	deferred = rho_deferred * max(0.0, min(1.0, reputation)) if converted else 0.0
	return {'total': round(immediate + deferred, 4), 'immediate': immediate, 'deferred': round(deferred, 4)}


def cfr_menu_weights(entry_utilities: dict[str, list[float]], exploration_rate: float = 0.2) -> dict[str, float]:
	"""
	TTP-49: regret-matching over menu entries. entry_utilities[entry][t] is
	the utility of that entry in round t (aligned across entries); regret is
	the counterfactual gap to the best entry that round. An epsilon-uniform
	exploration floor (capped) keeps weights from collapsing.
	"""
	entries = [e for e, utils in (entry_utilities or {}).items() if utils]
	if not entries:
		return {}
	exploration_rate = max(0.0, min(0.5, float(exploration_rate)))
	rounds = min(len(entry_utilities[e]) for e in entries)
	regrets = {e: 0.0 for e in entries}
	for t in range(rounds):
		best = max(float(entry_utilities[e][t]) for e in entries)
		for e in entries:
			regrets[e] += max(0.0, best - float(entry_utilities[e][t]))
	total = sum(regrets.values())
	if total > 0:
		weights = {e: regrets[e] / total for e in entries}
	else:
		weights = {e: 1.0 / len(entries) for e in entries}
	uniform = 1.0 / len(entries)
	return {e: round((1 - exploration_rate) * w + exploration_rate * uniform, 6) for e, w in weights.items()}


def recalibrate_lrs(outcomes: list[dict]) -> dict[str, float]:
	"""
	TTP-40: Laplace-smoothed empirical LRs,
	LR_f = P(force f | converted) / P(force f | not converted).
	Returns the theory defaults when there is no outcome data.
	"""
	forces = list(_DEFAULT_LR)
	if not outcomes:
		return dict(_DEFAULT_LR)
	converted = [o for o in outcomes if o.get('converted')]
	not_converted = [o for o in outcomes if not o.get('converted')]
	table: dict[str, float] = {}
	for force in forces:
		a = sum(1 for o in converted if str(o.get('force') or '') == force)
		b = sum(1 for o in not_converted if str(o.get('force') or '') == force)
		p_conv = (a + 1) / (len(converted) + len(forces))
		p_not = (b + 1) / (len(not_converted) + len(forces))
		table[force] = round(max(0.2, min(20.0, p_conv / p_not)), 4)
	return table


def calibration_rollback_needed(quarterly_brier: list[float]) -> bool:
	"""TTP-40: rollback when Brier worsens for two consecutive quarters."""
	if not quarterly_brier or len(quarterly_brier) < 3:
		return False
	q = [float(x) for x in quarterly_brier]
	return q[-1] > q[-2] > q[-3]


# ── E2. Governance enforcement (TTP-41/42/44/46) ───────────────────────────

_INTERNAL_SOURCES = {'first_party', 'internal', 'internal_first_party', 'crm', 'ledger'}


def tag_data_class(source_kind: str) -> str:
	"""TTP-41: every adapter is tagged external_public or internal_first_party."""
	return 'internal_first_party' if str(source_kind or '').strip().lower() in _INTERNAL_SOURCES else 'external_public'


_CONTACT_VERBS = ('send', 'message', 'email', 'e-mail', 'outreach', 'contact', 'whatsapp', 'dm ')


def enforce_no_automated_contact(action: str) -> bool:
	"""
	TTP-42: the messaging layer has no write path to candidates. Any
	contact-shaped action through this capability is refused outright.
	"""
	verb = str(action or '').strip().lower()
	if any(v in verb for v in _CONTACT_VERBS):
		raise PermissionError(f'automated contact refused (TTP-42): {action!r}')
	return True


def reverse_lookup_allowed(attestations: list[dict], source: str) -> bool:
	"""TTP-46: reverse-lookup sources are disabled unless consent is attested."""
	for attestation in attestations or []:
		if not isinstance(attestation, dict):
			continue
		if str(attestation.get('source') or '') != str(source):
			continue
		if attestation.get('consented') is True and attestation.get('timestamp'):
			return True
	return False


class RateLimiter:
	"""TTP-44: sliding-window rate limiter (shared across adapters)."""

	def __init__(self, max_per_minute: int = 30, window_seconds: float = 60.0):
		self.max_per_minute = max(1, int(max_per_minute))
		self.window_seconds = float(window_seconds)
		self._stamps: list[float] = []

	def allow(self, now: float) -> bool:
		cutoff = now - self.window_seconds
		self._stamps = [t for t in self._stamps if t > cutoff]
		if len(self._stamps) >= self.max_per_minute:
			return False
		self._stamps.append(float(now))
		return True


def robots_allows(url: str, robots_txt: str, user_agent: str = 'ThuonLeadDiscovery') -> bool:
	"""TTP-44: robots.txt check against fetched robots content (no network here)."""
	from urllib.robotparser import RobotFileParser

	parser = RobotFileParser()
	try:
		parser.parse(str(robots_txt or '').splitlines())
		return bool(parser.can_fetch(user_agent, url))
	except Exception:
		return False


def mark_quarantined(signals: list[dict]) -> list[dict]:
	"""TTP-47: flag synthetic-looking signals (retained, LR neutralised, not deleted)."""
	out: list[dict] = []
	for signal in signals or []:
		item = dict(signal)
		times = item.get('arrival_times') or []
		text = f"{item.get('signal', '')} {item.get('evidence_quote', '')}"
		if times and synthetic_quarantine(text, [float(t) for t in times]):
			item['quarantined'] = True
			item['quarantine_reason'] = 'low lexical entropy + near-zero arrival variance (TTP-47)'
		out.append(item)
	return out


# ── Registry of all 55 ────────────────────────────────────────────────────

TTPS: list[dict] = [
	*[{'id': f['ttp'], 'name': f['name'], 'category': 'A_discovery',
	   'force': f.get('force', ''), 'family': f['family'],
	   'half_life_days': f.get('half_life_days')} for f in DISCOVERY_FAMILIES],
	{'id': 'TTP-20', 'name': 'Tier-3 push-signal gate', 'category': 'B_qualification'},
	{'id': 'TTP-21', 'name': 'Independence enforcement (lineage-aware)', 'category': 'B_qualification'},
	{'id': 'TTP-22', 'name': 'Loss-relevance weighting', 'category': 'B_qualification'},
	{'id': 'TTP-23', 'name': 'Window-length decay calibration', 'category': 'B_qualification'},
	{'id': 'TTP-24', 'name': 'Bayesian within-tier ranking', 'category': 'B_qualification'},
	{'id': 'TTP-25', 'name': 'Prior-free ordinal fallback', 'category': 'B_qualification'},
	{'id': 'TTP-26', 'name': 'Winnability factor computation', 'category': 'B_qualification'},
	{'id': 'TTP-27', 'name': 'Evidence reproducibility audit', 'category': 'B_qualification'},
	{'id': 'TTP-28', 'name': 'Two-independent-signal conjunction rule', 'category': 'B_qualification'},
	{'id': 'TTP-48', 'name': 'Copula-based lineage deduplication', 'category': 'B_qualification'},
	{'id': 'TTP-53', 'name': 'Phase-transition decay modeling', 'category': 'B_qualification'},
	{'id': 'TTP-29', 'name': 'Screening menu with trigger-typed entry points', 'category': 'C_elicitation'},
	{'id': 'TTP-30', 'name': 'Referral verification mechanism', 'category': 'C_elicitation'},
	{'id': 'TTP-31', 'name': 'Hybrid referral rewards', 'category': 'C_elicitation'},
	{'id': 'TTP-32', 'name': 'Peer-prediction cross-merchant calibration with dynamic entropy threshold', 'category': 'C_elicitation'},
	{'id': 'TTP-33', 'name': 'Dismiss-reason taxonomy with revelation friction', 'category': 'C_elicitation'},
	{'id': 'TTP-34', 'name': 'Thompson sampling with theory-informed priors', 'category': 'C_elicitation'},
	{'id': 'TTP-35', 'name': 'Cold-start global k-anonymised priors', 'category': 'C_elicitation'},
	{'id': 'TTP-36', 'name': 'Cross-tenant aggregate nudge', 'category': 'C_elicitation'},
	{'id': 'TTP-49', 'name': 'CFR-based menu optimization', 'category': 'C_elicitation'},
	{'id': 'TTP-50', 'name': 'Graph-regularized peer prediction', 'category': 'C_elicitation'},
	{'id': 'TTP-51', 'name': 'Liquidity-adjusted hybrid referral rewards', 'category': 'C_elicitation'},
	{'id': 'TTP-55', 'name': 'Buy-or-build aid as voluntary revelation mechanism', 'category': 'C_elicitation'},
	{'id': 'TTP-37', 'name': 'Accept/dismiss/outcome feedback capture', 'category': 'D_learning'},
	{'id': 'TTP-38', 'name': 'Source kill criteria', 'category': 'D_learning'},
	{'id': 'TTP-39', 'name': 'Source throttle criteria', 'category': 'D_learning'},
	{'id': 'TTP-40', 'name': 'Likelihood-ratio recalibration cadence', 'category': 'D_learning'},
	{'id': 'TTP-54', 'name': 'Conformal uncertainty quantification', 'category': 'D_learning'},
	{'id': 'TTP-41', 'name': 'External-public vs internal-first-party tagging', 'category': 'E_governance'},
	{'id': 'TTP-42', 'name': 'No-automated-contact enforcement', 'category': 'E_governance'},
	{'id': 'TTP-43', 'name': 'Personal-data exclusion', 'category': 'E_governance'},
	{'id': 'TTP-44', 'name': 'Rate-limit and robots.txt compliance', 'category': 'E_governance'},
	{'id': 'TTP-45', 'name': 'k-anonymity floor enforcement', 'category': 'E_governance'},
	{'id': 'TTP-46', 'name': 'Consent attestation for reverse-lookup sources', 'category': 'E_governance'},
	{'id': 'TTP-47', 'name': 'Synthetic signal anomaly detection', 'category': 'E_governance'},
	{'id': 'TTP-52', 'name': 'Decision-topology cognitive batching', 'category': 'F_presentation'},
]
