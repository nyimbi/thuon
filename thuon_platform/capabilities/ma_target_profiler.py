# capabilities/ma_target_profiler.py

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call
from core.search_engine import SearchEngine


def _dict_field(value) -> dict:
	return value if isinstance(value, dict) else {}


class MATargetProfiler:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def profile_ma_target(
		self,
		target_company_name: str,
		areas_of_interest: list = ['financials', 'market_position', 'technology_stack', 'culture_fit'],
	) -> dict:
		require_text(target_company_name=target_company_name)
		areas = string_list(areas_of_interest) or ['financials']
		warnings: list[str] = []

		edgar_context = ''
		edgar_facts: dict = {}
		try:
			from core.data_sources.sec_edgar import (
				search_company_cik, get_company_facts, format_financials_for_context
			)
			cik = search_company_cik(target_company_name)
			if cik:
				edgar_facts = get_company_facts(cik)
				if edgar_facts.get('metrics'):
					edgar_context = (
						f"\nSEC EDGAR Financial Data:\n"
						f"{format_financials_for_context(edgar_facts)}"
					)
		except Exception as exc:
			warnings.append(f'SEC EDGAR unavailable: {exc}')

		web_context = ''
		try:
			web_results = self.search_engine.search(
				f"{target_company_name} company profile financials market strategy", num_results=5,
			)
			web_context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:300]}" for r in web_results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		prompt = (
			f"You are an M&A analyst. Create a detailed acquisition target profile for {target_company_name}.\n\n"
			f"Areas of interest: {areas}\n\n"
			f"Research context:\n{web_context}{edgar_context}\n\n"
			f"Return JSON with keys: company_name, executive_summary, financials (revenue, profitability, "
			f"debt_level, valuation_estimate), market_position (market_share, competitive_advantages, "
			f"customer_base), technology_stack (key_technologies, ip_assets, tech_debt_risk), "
			f"culture_fit (values, management_style, integration_risk), synergy_opportunities (list), "
			f"risk_factors (list), acquisition_recommendation, estimated_deal_value."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['executive_summary'],
			optional_keys=['financials', 'market_position', 'technology_stack', 'culture_fit',
			               'synergy_opportunities', 'risk_factors', 'acquisition_recommendation'],
		)
		warnings += list(result.get('warnings') or [])

		out: dict = {
			'company_name': str(result.get('company_name') or target_company_name),
			'areas_of_interest': areas,
			'executive_summary': str(result.get('executive_summary') or ''),
			'financials': _dict_field(result.get('financials')),
			'market_position': _dict_field(result.get('market_position')),
			'technology_stack': _dict_field(result.get('technology_stack')),
			'culture_fit': _dict_field(result.get('culture_fit')),
			'synergy_opportunities': string_list(result.get('synergy_opportunities')),
			'risk_factors': string_list(result.get('risk_factors')),
			'acquisition_recommendation': result.get('acquisition_recommendation') or '',
			'estimated_deal_value': result.get('estimated_deal_value') or '',
			'edgar_enrichment': 'ok' if edgar_facts.get('metrics') else 'unavailable',
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if edgar_facts.get('metrics'):
			out['edgar_financials'] = edgar_facts['metrics']
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'ma_target_profiler': {'description': 'Profiles M&A acquisition targets with financial and strategic analysis.',
	 'method': 'profile_ma_target',
	 'params': [{'name': 'target_company_name', 'type': 'str', 'required': True},
	            {'name': 'areas_of_interest',
	             'type': 'list',
	             'required': False,
	             'default': ['financials', 'market_position', 'technology_stack', 'culture_fit']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.ma_target_profiler',
	 'class': 'MATargetProfiler',
	 'category': 'research',
	 'builder': False,
	 'effects': 'write'},
}
