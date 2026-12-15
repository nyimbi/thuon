# capabilities/rfp_customer_researcher.py
"""
Atomic capability: research the RFP issuer's strategic priorities and pain points.
"""

from __future__ import annotations

from typing import Any

from core.ai_engine import AIModel
from core.capability_support import require_text, structured_call
from core.search_engine import SearchEngine


def _strings(value) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	items = value if isinstance(value, list) else ([value] if value else [])
	for item in items:
		text = str(item).strip()
		if text and text.lower() not in seen:
			seen.add(text.lower())
			out.append(text)
	return out


class RFPCustomerResearcher:
	def __init__(
		self,
		ai_engine: AIModel,
		search_engine: SearchEngine,
		market_signal_provider: Any = None,
	):
		self.ai_engine              = ai_engine
		self.search_engine          = search_engine
		self.market_signal_provider = market_signal_provider

	def research(
		self,
		issuer: str,
		scope_summary: str = '',
		naics: str = '',
	) -> dict:
		"""
		Research the issuing organization to inform win strategy.

		Returns:
			{strategic_priorities, pain_points, recent_news, leadership_focus,
			 budget_environment, implied_intent, ghost_worthy_intel,
			 market_signals, status, warnings}
		"""
		require_text(issuer=issuer)
		warnings: list[str] = []

		web_lines: list[str] = []
		for query, num in (
			(f'{issuer} strategic plan priorities initiatives', 5),
			(f'{issuer} recent news announcements procurement', 3),
		):
			try:
				for r in self.search_engine.search(query, num_results=num):
					web_lines.append(f"- {r.get('title', '')}: {r.get('body', '')[:300]}")
			except Exception as exc:
				warnings.append(f'search failed: {exc}')
		web_context = '\n'.join(web_lines)

		# Live market signals when available
		market_block = ''
		raw_signals: dict = {}
		if self.market_signal_provider is not None:
			try:
				raw_signals = self.market_signal_provider.inject_into_context(
					'rfp', issuer=issuer, topic=scope_summary, naics=naics,
				)
				market_block = self.market_signal_provider.format_for_prompt(raw_signals)
			except Exception as exc:
				warnings.append(f'market signals unavailable: {exc}')

		market_section = f'\nLive market signals:\n{market_block}\n' if market_block else ''

		# Known contacts at the issuer, from the CRM.
		contacts_block = ''
		known_contacts: list[dict] = []
		try:
			from core.crm_store import get_crm_store
			known_contacts = get_crm_store().search_contacts(organization=issuer)
			if known_contacts:
				lines = []
				for c in known_contacts[:8]:
					desc = ', '.join(filter(None, [c.get('name', ''), c.get('role', '')]))
					notes = (c.get('notes') or '').strip()
					lines.append(f'- {desc}' + (f' — {notes[:200]}' if notes else ''))
				contacts_block = '\nKnown contacts at this organization:\n' + '\n'.join(lines) + '\n'
		except Exception as exc:
			warnings.append(f'CRM lookup unavailable: {exc}')

		prompt = (
			'You are a business development strategist. Research this buyer for an RFP response.\n\n'
			f'Issuing Organization: {issuer}\n'
			f'RFP Scope: {scope_summary}\n'
			f'{f"NAICS: {naics}" if naics else ""}\n'
			f'\nWeb research context:\n{web_context}\n'
			f'{market_section}'
			f'{contacts_block}'
			'\nReturn ONLY a valid JSON object with:\n'
			'- strategic_priorities (list of str): top 3-5 documented organizational priorities\n'
			'- pain_points (list of str): inferred problems they are trying to solve\n'
			'- recent_news (list of str): relevant recent announcements or initiatives\n'
			'- leadership_focus (str): current leadership themes and messaging\n'
			'- budget_environment (str): budget climate - growing/flat/constrained\n'
			'- implied_intent (str): what they really want beyond what the RFP states\n'
			'- ghost_worthy_intel (str): anything useful for ghosting incumbents or competitors'
		)

		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['strategic_priorities', 'pain_points'],
			optional_keys=['recent_news', 'leadership_focus', 'budget_environment',
			               'implied_intent', 'ghost_worthy_intel'],
		)
		warnings += list(result.get('warnings') or [])

		research: dict = {
			'strategic_priorities': _strings(result.get('strategic_priorities')),
			'pain_points':          _strings(result.get('pain_points')),
			'recent_news':          _strings(result.get('recent_news')),
			'leadership_focus':     str(result.get('leadership_focus') or ''),
			'budget_environment':   str(result.get('budget_environment') or 'Unknown'),
			'implied_intent':       str(result.get('implied_intent') or ''),
			'ghost_worthy_intel':   str(result.get('ghost_worthy_intel') or ''),
			'status':               'success' if result.get('status') == 'success' else 'degraded',
			'warnings':             warnings,
		}
		if raw_signals:
			research['market_signals'] = raw_signals
		if known_contacts:
			research['known_contacts'] = [
				{'name': c.get('name', ''), 'role': c.get('role', ''), 'email': c.get('email', '')}
				for c in known_contacts[:8]
			]
		if result.get('status') == 'degraded':
			research['raw_response'] = result.get('raw_response', '')
		return research


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'rfp_customer_researcher': {'description': "Research the RFP issuer's strategic priorities, pain points, and budget "
	                'environment.',
	 'method': 'research',
	 'params': [{'name': 'issuer', 'type': 'str', 'required': True},
	            {'name': 'scope_summary', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'naics', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine', 'search_engine', 'market_signal_provider'],
	 'module': 'capabilities.rfp_customer_researcher',
	 'class': 'RFPCustomerResearcher',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
