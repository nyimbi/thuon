# core/effects_policy.py
"""Effects policy: the generalized auto-review at the dispatch seam.

Every manifest declares an effects class for its default method
(read | write | irreversible) plus optional per-method overrides.
Policy (architecture principle 6):

- always-you action classes (credential/password/secret/payment
  mechanics in the cap or method name) are BLOCKED at dispatch —
  no approval can override; the user performs these directly.
- irreversible effects require a standing approval rule scoped to
  (capability, method) or a fresh per-action approval; otherwise
  dispatch returns pending_approval instead of executing.
- read/write effects execute immediately.

Enforcement point is the HTTP dispatch (run_capability): pipelines
are user-authored trusted graphs, so pipeline execution is not
gated here (standing rules still apply if a pipeline step is later
routed through HTTP). Kill switch: THUON_EFFECTS_ENFORCEMENT=off
restores pre-policy behaviour (used by tests that stub engines).
"""

import os

ALWAYS_YOU_TOKENS = ('password', 'credential', 'secret', 'transfer_money',
					 'pay_now', 'charge_card', 'delete_account')


def enforcement_enabled() -> bool:
	return str(os.environ.get('THUON_EFFECTS_ENFORCEMENT') or 'on').strip().lower() != 'off'


def effect_for(entry: dict, method_name: str) -> str:
	overrides = entry.get('method_effects') or {}
	if isinstance(overrides, dict) and method_name in overrides:
		return str(overrides[method_name])
	return str(entry.get('effects') or 'write')


def evaluate(capability_name: str, method_name: str, entry: dict, store=None) -> tuple[str, str]:
	"""Return (decision, reason): decision in allow|approve|block."""
	if not enforcement_enabled():
		return 'allow', 'enforcement disabled (THUON_EFFECTS_ENFORCEMENT=off)'
	key = f'{capability_name}:{method_name}'.lower()
	if any(tok in key for tok in ALWAYS_YOU_TOKENS):
		return 'block', 'always-you action class (credentials/payments) — perform directly, never via dispatch'
	effect = effect_for(entry, method_name)
	# LLM budget guardrail (all effect classes): a capability whose
	# estimated daily token usage exceeds its configured budget is
	# blocked until tomorrow. usage_stats itself is exempt — it is
	# the admin surface for raising budgets (lockout otherwise).
	# Fail-open on budget-infra errors.
	if capability_name != 'usage_stats':
		try:
			from core.llm_budgets import is_exceeded

			if is_exceeded(capability_name):
				return 'block', f'llm budget exceeded for {capability_name} today'
		except Exception:
			pass
	if effect != 'irreversible':
		return 'allow', effect
	if store is not None:
		try:
			if store.find_rule(str(capability_name), str(method_name)):
				return 'allow', 'standing approval rule'
		except Exception:
			pass  # a broken rule store must fail closed to approval, not crash
	return 'approve', f'irreversible effect ({capability_name}.{method_name}) requires approval'
