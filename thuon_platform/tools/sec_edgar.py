import urllib.parse
from typing import Any

try:
	import requests
except ImportError:
	requests = None

from core.capability_support import clamp, string_list
from core.settings_manager import get_settings


_HEADERS = {'User-Agent': 'Thuon research@thuon.ai'}
_FORM_TYPES = ('10-K', '10-Q', '8-K', '20-F', '40-F', 'S-1', 'DEF 14A', 'N-CSR')


def _filing_record(hit, company: str, fallback_form: str) -> dict | None:
	src = hit.get('_source', {}) if isinstance(hit, dict) else {}
	accession_raw = str(hit.get('_id', '') or '')
	cik = str(src.get('entity_id', '') or src.get('cik', '') or '').lstrip('0')
	accession_nodash = accession_raw.replace('-', '')
	if cik and accession_nodash:
		filing_url = (
			f'https://www.sec.gov/Archives/edgar/data/{cik}/'
			f'{accession_nodash}/{accession_raw}-index.htm'
		)
	else:
		form = str(src.get('form_type') or fallback_form)
		filing_url = (
			'https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany'
			f'&company={urllib.parse.quote(company)}&type={form}&dateb=&owner=include&count=40'
		)
	display_names = src.get('display_names') or []
	return {
		'company': str(display_names[0]) if display_names else company,
		'cik': cik,
		'form_type': str(src.get('form_type') or fallback_form),
		'date': str(src.get('file_date') or src.get('period_of_report') or ''),
		'url': filing_url,
		'description': str(src.get('file_num') or accession_raw or ''),
		'accession': accession_raw,
	}


def _recent_annuals(units: dict) -> list[dict]:
	annual = [
		v for v in units.get('USD', [])
		if isinstance(v, dict) and v.get('form') == '10-K' and isinstance(v.get('val'), (int, float))
	]
	annual.sort(key=lambda v: str(v.get('end', '')))
	return annual[-3:]


class SECEdgarTool:

	def search_filings(self, company: str, form_type: str = '10-K', max_results: int = 5) -> dict[str, Any]:
		try:
			if requests is None:
				return {'status': 'error', 'error': 'Package requests not installed. Run: uv add requests'}

			company = str(company or '').strip()
			if not company:
				return {'status': 'error', 'error': 'company is required'}
			form_type = str(form_type or '10-K').strip().upper()
			warnings: list[str] = []
			if form_type not in _FORM_TYPES:
				warnings.append(f'unusual form_type {form_type!r}; SEC search still applies')
			max_results = int(clamp(max_results, 1, 50, default=5))

			settings = get_settings()
			user_agent = settings.get_setting('tools.sec_edgar.user_agent', _HEADERS['User-Agent'])
			headers = {'User-Agent': user_agent}

			encoded = urllib.parse.quote(f'"{company}"')
			url = f'https://efts.sec.gov/LATEST/search-index?q={encoded}&forms={form_type}'
			resp = requests.get(url, headers=headers, timeout=15)
			resp.raise_for_status()
			data = resp.json()

			filtered: list[dict[str, Any]] = []
			seen: set[str] = set()
			for hit in (data.get('hits', {}).get('hits', []) or [])[:max_results]:
				record = _filing_record(hit, company, form_type) if isinstance(hit, dict) else None
				if not record or record['accession'] in seen:
					continue
				seen.add(record['accession'])
				filtered.append(record)

			return {
				'status': 'success',
				'company': company,
				'form_type': form_type,
				'filings': filtered,
				'count': len(filtered),
				'warnings': warnings,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def get_company_facts(self, cik: str) -> dict[str, Any]:
		try:
			if requests is None:
				return {'status': 'error', 'error': 'Package requests not installed. Run: uv add requests'}

			cik = str(cik or '').strip().lstrip('0')
			if not cik.isdigit():
				return {'status': 'error', 'error': f'invalid CIK {cik!r}; expected digits'}

			settings = get_settings()
			user_agent = settings.get_setting('tools.sec_edgar.user_agent', _HEADERS['User-Agent'])
			headers = {'User-Agent': user_agent}

			cik_padded = cik.zfill(10)
			url = f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json'
			resp = requests.get(url, headers=headers, timeout=20)
			resp.raise_for_status()
			data = resp.json()

			us_gaap = data.get('facts', {}).get('us-gaap', {})
			summary: dict[str, Any] = {}
			warnings: list[str] = []
			for concept in [
				'Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax',
				'NetIncomeLoss', 'Assets', 'Liabilities', 'StockholdersEquity',
				'CashAndCashEquivalentsAtCarryingValue', 'EarningsPerShareBasic',
			]:
				if concept not in us_gaap:
					continue
				annual = _recent_annuals(us_gaap[concept].get('units', {}))
				if annual:
					summary[concept] = annual
			if not summary:
				warnings.append('no annual USD facts found for this CIK')

			return {
				'status': 'success',
				'cik': cik,
				'entity_name': data.get('entityName', ''),
				'top_level_keys': list(data.keys()),
				'recent_financials': summary,
				'warnings': warnings,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'sec_edgar_tool': {'description': 'Search SEC EDGAR for company filings (10-K, 10-Q, 8-K, etc.) and retrieve '
	                'structured XBRL company facts including recent financials.',
	 'method': 'search_filings',
	 'params': [{'name': 'company',
	             'type': 'str',
	             'required': True,
	             'description': 'Company name to search for in SEC EDGAR'},
	            {'name': 'form_type',
	             'type': 'str',
	             'required': False,
	             'default': '10-K',
	             'description': 'SEC form type (e.g. 10-K, 10-Q, 8-K)'},
	            {'name': 'max_results',
	             'type': 'int',
	             'required': False,
	             'default': 5,
	             'description': 'Maximum number of filings to return'}],
	 'deps': [],
	 'module': 'tools.sec_edgar',
	 'class': 'SECEdgarTool',
	 'category': 'research',
	 'builder': False,
	 'effects': 'read'},
}
