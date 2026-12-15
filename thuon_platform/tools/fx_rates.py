import re
import xml.etree.ElementTree as ET
from typing import Any

try:
	import requests
except ImportError:
	requests = None

from core.capability_support import clamp, string_list
from core.settings_manager import get_settings


_ECB_URL = 'https://www.ecb.europa.eu/stats/eurofsd/eurofxref-daily.xml'
_FALLBACK_URL = 'https://api.exchangerate-api.com/v4/latest/{base}'
_ECB_NS = 'http://www.ecb.int/vocabulary/2002-08-01/eurofxref'
_CURRENCY = re.compile(r'^[A-Z]{3}$')


def _cross_rates(eur_rates: dict[str, float], base: str) -> dict[str, float]:
	"""Convert an EUR-based table to a table based on *base* (base excluded)."""
	base_rate = eur_rates[base]
	return {
		ccy: round(rate / base_rate, 6)
		for ccy, rate in eur_rates.items()
		if ccy != base and rate > 0
	}


def _filter_rates(rates: dict[str, float], currencies: list[str]) -> tuple[dict[str, float], list[str]]:
	"""Keep the requested currencies; report the ones the feed does not have."""
	if not currencies:
		return dict(sorted(rates.items())), []
	wanted = {c.upper() for c in currencies}
	filtered = {k: v for k, v in rates.items() if k in wanted}
	return dict(sorted(filtered.items())), sorted(wanted - set(rates))


class FXRatesTool:

	def get_rates(self, base: str = 'USD', currencies: list = [], include_metals: bool = False) -> dict[str, Any]:
		try:
			if requests is None:
				return {'status': 'error', 'error': 'Package requests not installed. Run: uv add requests'}

			base = str(base or '').strip().upper()
			if not _CURRENCY.match(base):
				return {
					'status': 'error',
					'error': f'invalid base currency {base!r}; expected a 3-letter code like USD',
				}
			requested: list[str] = []
			invalid: list[str] = []
			for code in string_list(currencies):
				code = code.upper()
				(requested if _CURRENCY.match(code) else invalid).append(code)

			settings = get_settings()
			timeout = int(clamp(settings.get_setting('tools.fx_rates.timeout', 15), 1, 60, default=15))
			warnings: list[str] = []
			if invalid:
				warnings.append(f'ignored invalid currency codes: {invalid}')

			try:
				resp = requests.get(_ECB_URL, timeout=timeout)
				resp.raise_for_status()
				root = ET.fromstring(resp.content)

				time_cube = root.find(f'.//{{{_ECB_NS}}}Cube[@time]')
				timestamp = time_cube.attrib.get('time', '') if time_cube is not None else ''

				eur_rates: dict[str, float] = {'EUR': 1.0}
				for cube in root.findall(f'.//{{{_ECB_NS}}}Cube[@currency]'):
					eur_rates[cube.attrib['currency']] = float(cube.attrib['rate'])

				if base not in eur_rates:
					raise ValueError(f'base currency {base} not present in the ECB feed')
				rates = _cross_rates(eur_rates, base)
				source = 'ECB'

			except Exception as ecb_error:
				try:
					resp = requests.get(_FALLBACK_URL.format(base=base), timeout=timeout)
					resp.raise_for_status()
					data = resp.json()
					rates = {
						str(k).upper(): float(v) for k, v in (data.get('rates') or {}).items()
						if isinstance(v, (int, float)) and v > 0
					}
					rates.pop(base, None)
					timestamp = data.get('date', '')
					source = 'exchangerate-api'
				except Exception as fallback_error:
					return {
						'status': 'error',
						'error': f'both FX sources failed: ECB={ecb_error}; fallback={fallback_error}',
					}

			rates, unknown = _filter_rates(rates, requested)
			if unknown:
				warnings.append(f'currencies not available from {source}: {unknown}')

			result: dict[str, Any] = {
				'status': 'success',
				'base': base,
				'rates': rates,
				'timestamp': timestamp,
				'source': source,
				'count': len(rates),
				'warnings': warnings,
			}
			if include_metals:
				result['metals_note'] = (
					'ECB feed does not include precious metals; use a commodities API '
					'(e.g. metals-api.com) for XAU/XAG/XPT rates'
				)
			return result

		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'fx_rates_tool': {'description': 'Fetch live foreign exchange rates from the ECB XML feed (free, no key) with '
	                'automatic fallback to exchangerate-api. Supports arbitrary base currency via '
	                'cross-rate calculation and optional currency filtering.',
	 'method': 'get_rates',
	 'params': [{'name': 'base',
	             'type': 'str',
	             'required': False,
	             'default': 'USD',
	             'description': 'Base currency code (e.g. USD, EUR, GBP). Cross-rates are computed '
	                            'from the EUR-denominated ECB feed.'},
	            {'name': 'currencies',
	             'type': 'list',
	             'required': False,
	             'default': [],
	             'description': 'Optional list of currency codes to return. Empty list returns all '
	                            'available currencies.'},
	            {'name': 'include_metals',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'If True, adds a note that ECB does not provide metals and points to '
	                            'an alternative source.'}],
	 'deps': [],
	 'module': 'tools.fx_rates',
	 'class': 'FXRatesTool',
	 'category': 'analytics',
	 'builder': False,
	 'effects': 'read'},
}
