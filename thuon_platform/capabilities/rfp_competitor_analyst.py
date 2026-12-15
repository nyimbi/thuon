# capabilities/rfp_competitor_analyst.py
"""
Atomic capability: competitive landscape analysis for an RFP.
"""

import re
import threading

from core.ai_engine import AIModel
from core.capability_support import require_text, structured_call
from core.search_engine import SearchEngine

_graph = None
_graph_lock = threading.Lock()


def _get_graph():
	global _graph
	if _graph is None:
		with _graph_lock:
			if _graph is None:
				try:
					from core.competitor_graph import CompetitorGraph
					_graph = CompetitorGraph()
				except Exception:
					_graph = None
	return _graph


def _names(value) -> list[str]:
	"""Unique non-empty strings, preserving order."""
	out: list[str] = []
	seen: set[str] = set()
	for item in value if isinstance(value, list) else []:
		name = str(item).strip()
		if name and name.lower() not in seen:
			seen.add(name.lower())
			out.append(name)
	return out


def _dict_of_lists(value) -> dict:
	if not isinstance(value, dict):
		return {}
	out: dict[str, list[str]] = {}
	for key, items in value.items():
		key = str(key).strip()
		if not key:
			continue
		if isinstance(items, list):
			out[key] = [str(i) for i in items if str(i).strip()]
		elif items:
			out[key] = [str(items)]
	return out


class RFPCompetitorAnalyst:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine     = ai_engine
		self.search_engine = search_engine

	def analyze(
		self,
		rfp_title: str,
		scope_summary: str = '',
		issuer: str = '',
	) -> dict:
		"""
		Research likely competitors and build a competitive landscape brief.

		Returns:
			{known_incumbents, likely_bidders, competitor_strengths,
			 competitor_weaknesses, differentiation_angles,
			 ghosting_opportunities, graph_updates, status, warnings}
		"""
		require_text(rfp_title=rfp_title)
		warnings: list[str] = []

		context_lines: list[str] = []
		for query, num in (
			(f'{issuer} {rfp_title} contract award incumbent vendor', 5),
			(f'{issuer} {scope_summary[:80]} contractor awarded', 4),
		):
			try:
				for r in self.search_engine.search(query, num_results=num):
					context_lines.append(
						f"- {r.get('title', '')}: {r.get('body', '')[:250]}"
					)
			except Exception as exc:
				warnings.append(f'search failed for {query[:60]!r}: {exc}')
		context = '\n'.join(context_lines)

		prompt = (
			'You are a competitive intelligence analyst preparing for an RFP response.\n\n'
			f'RFP: {rfp_title}\n'
			f'Issuer: {issuer}\n'
			f'Scope: {scope_summary}\n\n'
			f'Research context:\n{context}\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- known_incumbents (list of str): companies currently holding related contracts\n'
			'- likely_bidders (list of str): companies likely to bid on this\n'
			'- competitor_strengths (object): key -> list of strengths for top 2-3 competitors\n'
			'- competitor_weaknesses (object): key -> list of weaknesses for the same competitors\n'
			'- differentiation_angles (list of str): how our offering stands apart\n'
			'- ghosting_opportunities (list of str): weaknesses we can address implicitly '
			'without naming competitors'
		)

		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['known_incumbents', 'likely_bidders'],
			optional_keys=['competitor_strengths', 'competitor_weaknesses',
			               'differentiation_angles', 'ghosting_opportunities'],
		)
		warnings += list(result.get('warnings') or [])

		landscape: dict = {
			'known_incumbents':      _names(result.get('known_incumbents')),
			'likely_bidders':        _names(result.get('likely_bidders')),
			'competitor_strengths':  _dict_of_lists(result.get('competitor_strengths')),
			'competitor_weaknesses': _dict_of_lists(result.get('competitor_weaknesses')),
			'differentiation_angles': _names(result.get('differentiation_angles')),
			'ghosting_opportunities': _names(result.get('ghosting_opportunities')),
			'search_sources':        len(context_lines),
			'status':                'success' if result.get('status') == 'success' else 'degraded',
			'warnings':              warnings,
		}
		if result.get('status') == 'degraded':
			landscape['raw_response'] = result.get('raw_response', '')

		# Upsert all identified competitors into the living graph, reporting failures.
		graph = _get_graph()
		graph_updates: dict = {'competitors': 0, 'appearances': 0, 'errors': []}
		if graph is None:
			graph_updates['errors'].append('competitor graph unavailable')
		else:
			rfp_id = re.sub(r'\W+', '_', rfp_title[:40].lower())
			for role, key in (
				('incumbent', 'known_incumbents'),
				('likely_bidder', 'likely_bidders'),
			):
				for name in landscape[key]:
					try:
						cid = graph.upsert_competitor(name)
						graph.record_rfp_appearance(cid, rfp_id, rfp_title, issuer, role=role)
						graph_updates['competitors'] += 1
						graph_updates['appearances'] += 1
					except Exception as exc:
						graph_updates['errors'].append(f'{name}: {exc}')
		landscape['graph_updates'] = graph_updates
		return landscape


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'rfp_competitor_analyst': {'description': 'Identify incumbents, likely bidders, and competitive differentiation angles.',
	 'method': 'analyze',
	 'params': [{'name': 'rfp_title', 'type': 'str', 'required': True},
	            {'name': 'scope_summary', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'issuer', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.rfp_competitor_analyst',
	 'class': 'RFPCompetitorAnalyst',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
