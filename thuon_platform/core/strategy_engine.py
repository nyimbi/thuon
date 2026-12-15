# core/strategy_engine.py
"""Strategy engine: framework recommendation + deterministic runners.

Layer 2 of docs/plans/strategic-thinking-core.md. Two surfaces:

- recommend_frameworks(): deterministic scoring over the v2 catalog
  (when_to_recommend triggers, questions, tags, archetype, category)
  answering "which lens does this decision need, and why".
- run_framework(): execute a named framework. Arithmetic frameworks
  score deterministically from typed inputs (BCG, Porter, Ansoff,
  VRIO, SWOT assembly, weighted-factor matrices for EFE/IFE/GE);
  judgemental frameworks delegate narrative to a caller-supplied
  ai_engine callable, constrained by the framework's application
  context. Missing required inputs are reported structured — never
  hallucinated.
"""

from __future__ import annotations

import re

from capabilities._strategy_catalog import (
	application_context,
	framework_context,
	framework_requirements,
	load_catalog,
	resolve_framework,
	when_to_recommend,
)

_WORD = re.compile(r'[a-z0-9][a-z0-9\-]{2,}')
_STOP = {
	'the', 'and', 'for', 'with', 'our', 'your', 'are', 'how', 'what', 'when',
	'why', 'should', 'would', 'have', 'has', 'this', 'that', 'from', 'into',
	'how do we', 'we',
}

# Decision-type hints → catalog categories/archetypes that fit.
_TYPE_HINTS: dict[str, tuple[set[str], set[str]]] = {
	'market_entry': ({'growth-portfolio', 'positioning-competitive'}, {'portfolio-growth'}),
	'portfolio': ({'growth-portfolio', 'project-portfolio'}, {'portfolio-growth'}),
	'competitive': ({'positioning-competitive'}, {'market-positioning'}),
	'execution': ({'execution-management', 'execution-discipline'}, {'execution-alignment'}),
	'innovation': ({'innovation-technology', 'emergent-adaptive'}, {'innovation-business-models'}),
	'people': ({'behavioral-cultural', 'stakeholder-institutional'}, {'people-culture-agility'}),
	'foresight': ({'strategic-foresight', 'risk-management', 'monitoring-adaptation'},
				  {'foresight-adaptation'}),
	'resources': ({'resource-capability', 'value-architecture'}, {'resources-capabilities'}),
	'governance': ({'governance', 'stakeholder-institutional'}, {'stakeholders-governance'}),
	'goals': ({'goal-performance', 'alignment-cascading'}, {'execution-alignment'}),
}
_IRREVERSIBLE_BOOST_CATEGORIES = {'strategic-foresight', 'risk-management', 'game-theoretic'}


def _tokens(text: str) -> set[str]:
	return {w for w in _WORD.findall(str(text or '').lower()) if w not in _STOP and len(w) > 2}


def recommend_frameworks(context_text: str = '', decision_type: str = '',
						 reversibility: str = 'reversible', limit: int = 5) -> list[dict]:
	"""Rank catalog frameworks for a decision context (deterministic)."""
	catalog = load_catalog()
	ctx_tokens = _tokens(context_text)
	hint_cats, hint_arch = _TYPE_HINTS.get(str(decision_type or '').strip().lower(),
										   (set(), set()))
	irreversible = str(reversibility or '').strip().lower() in (
		'irreversible', 'one-way', 'oneway', 'high')
	scored: list[dict] = []
	for entry in catalog.values():
		reasons: list[str] = []
		score = 0.0
		triggers = when_to_recommend(entry)
		trigger_tokens = _tokens(' '.join(triggers['when'] + triggers['questions']))
		overlap = ctx_tokens & trigger_tokens
		if overlap:
			score += 2.0 * len(overlap)
			reasons.append(f"matches triggers: {', '.join(sorted(overlap)[:4])}")
		tag_tokens = _tokens(' '.join(entry.get('tags') or []))
		tag_overlap = ctx_tokens & tag_tokens
		if tag_overlap:
			score += 1.0 * len(tag_overlap)
			reasons.append(f"tags: {', '.join(sorted(tag_overlap)[:4])}")
		desc_tokens = _tokens(str(entry.get('description') or '')
							  + ' ' + ' '.join(entry.get('best_used_for') or []))
		desc_overlap = ctx_tokens & desc_tokens
		if desc_overlap:
			score += 0.5 * len(desc_overlap)
		if entry.get('category') in hint_cats:
			score += 3.0
			reasons.append(f"fits {decision_type} decisions ({entry.get('category')})")
		if entry.get('archetype') and entry.get('archetype') in hint_arch:
			score += 2.0
			reasons.append(f"archetype {entry['archetype']}")
		if irreversible and entry.get('category') in _IRREVERSIBLE_BOOST_CATEGORIES:
			score += 2.0
			reasons.append('irreversible decision: foresight/risk lens favoured')
		if entry.get('is_core'):
			score += 0.5
		if score > 0:
			scored.append({
				'framework_id': entry.get('id', ''),
				'name': entry.get('name', ''),
				'category': entry.get('category', ''),
				'archetype': entry.get('archetype', ''),
				'score': round(score, 2),
				'reasons': reasons[:4],
			})
	scored.sort(key=lambda r: (-r['score'], r['name']))
	return scored[:max(1, int(limit or 5))]


def _missing_inputs(entry: dict, inputs: dict) -> list[str]:
	"""Catalog requirements not covered by supplied input keys (token match)."""
	if not inputs:
		return framework_requirements(entry)
	flat: set[str] = set()
	for k in inputs.keys():
		flat |= _tokens(str(k))
	missing: list[str] = []
	for req in framework_requirements(entry):
		req_tokens = _tokens(req)
		if req_tokens and not (req_tokens & flat):
			missing.append(req)
	return missing


def _weighted_factors(inputs: dict) -> dict:
	factors = inputs.get('factors') or []
	total_w = 0.0
	weighted = 0.0
	rows = []
	for f in factors:
		if not isinstance(f, dict):
			continue
		w = float(f.get('weight') or 0)
		r = float(f.get('rating') or 0)
		total_w += w
		weighted += w * r
		rows.append({'factor': str(f.get('factor') or ''), 'weight': w,
					 'rating': r, 'weighted': round(w * r, 3)})
	score = round(weighted / total_w, 2) if total_w > 0 else 0.0
	return {'factors': rows, 'total_weight': round(total_w, 2),
			'weighted_score': score,
			'verdict': ('strong' if score >= 3.0 else 'average' if score >= 2.0
						else 'weak')}


def _run_bcg(inputs: dict) -> dict:
	units = []
	for u in inputs.get('units') or []:
		if not isinstance(u, dict):
			continue
		growth = float(u.get('market_growth_pct') or 0)
		share = float(u.get('relative_share') or 0)
		quadrant = ('stars' if growth >= 10 and share >= 1.0 else
					'cash_cows' if growth < 10 and share >= 1.0 else
					'question_marks' if growth >= 10 else 'dogs')
		units.append({'name': str(u.get('name') or ''), 'market_growth_pct': growth,
					  'relative_share': share, 'quadrant': quadrant})
	return {'units': units,
			'counts': {q: sum(1 for u in units if u['quadrant'] == q)
					   for q in ('stars', 'cash_cows', 'question_marks', 'dogs')}}


def _run_porter(inputs: dict) -> dict:
	forces = inputs.get('forces') or {}
	rated = {}
	for name in ('competitive_rivalry', 'supplier_power', 'buyer_power',
				 'threat_of_substitutes', 'threat_of_new_entrants'):
		v = forces.get(name)
		if v is None:
			continue
		rated[name] = max(1, min(5, int(round(float(v)))))
	if not rated:
		return {'forces': {}, 'intensity': None,
				'verdict': 'no force ratings supplied'}
	intensity = round(sum(rated.values()) / len(rated), 2)
	return {'forces': rated, 'intensity': intensity,
			'verdict': ('attractive' if intensity < 2.5 else
						'moderately attractive' if intensity < 3.5 else 'unattractive')}


def _run_ansoff(inputs: dict) -> dict:
	strategy = str(inputs.get('strategy') or '').strip().lower()
	meta = {
		'market_penetration': ('existing', 'existing', 'lowest risk: grow share in known markets'),
		'product_development': ('existing', 'new', 'moderate risk: extend the offer to known buyers'),
		'market_development': ('new', 'existing', 'moderate risk: take the current offer to new markets'),
		'diversification': ('new', 'new', 'highest risk: new offer, new markets'),
	}
	if strategy not in meta:
		return {'error': f'unknown ansoff strategy {strategy!r}; '
						 'use market_penetration|product_development|market_development|diversification'}
	mkt, prod, risk = meta[strategy]
	return {'strategy': strategy, 'markets': mkt, 'products': prod, 'risk': risk}


def _run_vrio(inputs: dict) -> dict:
	resources = []
	for r in inputs.get('resources') or []:
		if not isinstance(r, dict):
			continue
		v = bool(r.get('valuable'))
		rn = bool(r.get('rare'))
		i = bool(r.get('inimitable'))
		o = bool(r.get('organized'))
		if v and rn and i and o:
			cat = 'sustained_advantage'
		elif v and rn and i:
			cat = 'under_exploited'
		elif v and rn:
			cat = 'temporary_advantage'
		elif v:
			cat = 'competitive_parity'
		else:
			cat = 'disadvantage'
		resources.append({'name': str(r.get('name') or ''), 'category': cat})
	return {'resources': resources,
			'sustained': [r['name'] for r in resources if r['category'] == 'sustained_advantage']}


def _run_swot(inputs: dict) -> dict:
	quads = {}
	for key in ('strengths', 'weaknesses', 'opportunities', 'threats'):
		vals = inputs.get(key) or []
		quads[key] = [str(v) for v in vals if str(v).strip()]
	return {**quads,
			'counts': {k: len(v) for k, v in quads.items()},
			'internal': len(quads['strengths']) + len(quads['weaknesses']),
			'external': len(quads['opportunities']) + len(quads['threats'])}


_DETERMINISTIC = {
	'bcg': _run_bcg,
	'porter-five-forces': _run_porter,
	'porters-five-forces': _run_porter,
	'ansoff': _run_ansoff,
	'vrio': _run_vrio,
	'swot': _run_swot,
	'efe-matrix': _weighted_factors,
	'ife-matrix': _weighted_factors,
	'ge-mckinsey': _weighted_factors,
}


def run_framework(framework_id: str, subject: str = '', inputs: dict | None = None,
				  ai_engine=None) -> dict:
	"""Execute one catalogued framework.

	Deterministic scorers run from typed *inputs*; other frameworks
	need *ai_engine* (callable prompt->text) for narrative steps.
	Returns structured missing_inputs instead of inventing data."""
	inputs = inputs or {}
	warnings: list[str] = []
	entry = resolve_framework(framework_id, 'swot', warnings)
	if not entry:
		return {'status': 'error', 'error': f'unknown framework {framework_id!r}',
				'warnings': warnings}
	fid = str(entry.get('id') or framework_id)
	missing = _missing_inputs(entry, inputs)
	scorer = _DETERMINISTIC.get(fid) or _DETERMINISTIC.get(str(entry.get('slug') or ''))
	if scorer is not None:
		try:
			result = scorer(inputs)
		except (TypeError, ValueError) as exc:
			return {'status': 'error', 'framework_id': fid,
					'error': f'inputs do not fit {fid}: {exc}',
					'missing_inputs': missing, 'warnings': warnings}
		if isinstance(result, dict) and result.get('error'):
			return {'status': 'error', 'framework_id': fid, 'name': entry.get('name', ''),
					'error': result['error'], 'missing_inputs': missing,
					'warnings': warnings}
		return {'status': 'success', 'framework_id': fid, 'name': entry.get('name', ''),
				'mode': 'deterministic', 'subject': subject,
				'missing_inputs': missing, 'result': result, 'warnings': warnings}
	if ai_engine is None:
		return {'status': 'error', 'framework_id': fid, 'name': entry.get('name', ''),
				'error': f'framework {fid} has no deterministic scorer; '
						 'supply an ai_engine for narrative execution',
				'missing_inputs': missing, 'warnings': warnings}
	prompt = '\n'.join([
		framework_context(entry),
		application_context(entry),
		f'Subject: {subject}',
		f'Inputs: {inputs}',
		'Produce the analysis by walking the steps in order, answering the key '
		'questions from the inputs. Mark any missing input explicitly.',
	])
	text = ai_engine(prompt)
	return {'status': 'success', 'framework_id': fid, 'name': entry.get('name', ''),
			'mode': 'narrative', 'subject': subject,
			'missing_inputs': missing, 'text': str(text or ''),
			'warnings': warnings}
