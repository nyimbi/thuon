# capabilities/market_sales_research.py

import re

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call
from core.search_engine import SearchEngine


def _number(value) -> float | None:
	if isinstance(value, (int, float)):
		return float(value)
	if not isinstance(value, str):
		return None
	match = re.search(r'-?\d+(?:\.\d+)?', value.replace(',', ''))
	return float(match.group()) if match else None


def _market_size(value) -> dict:
	if isinstance(value, dict):
		return {
			'value': _number(value.get('value')),
			'unit': str(value.get('unit') or ''),
			'year': str(value.get('year') or ''),
		}
	if value:
		return {'value': None, 'unit': '', 'year': '', 'reported': str(value)}
	return {'value': None, 'unit': '', 'year': ''}


def _segments(value, warnings: list[str]) -> list[dict]:
	out: list[dict] = []
	for item in value if isinstance(value, list) else []:
		if isinstance(item, str):
			item = {'segment_name': item}
		if not isinstance(item, dict):
			continue
		name = str(item.get('segment_name') or '').strip()
		if not name:
			warnings.append('dropped customer segment without a name')
			continue
		out.append({
			'segment_name': name,
			'size_percentage': max(0.0, min(100.0, _number(item.get('size_percentage')) or 0.0)),
			'key_needs': string_list(item.get('key_needs')),
			'buying_behavior': str(item.get('buying_behavior') or ''),
		})
	return out


def _players(value, warnings: list[str]) -> list[dict]:
	out: list[dict] = []
	for item in value if isinstance(value, list) else []:
		if isinstance(item, str):
			item = {'name': item}
		if not isinstance(item, dict):
			continue
		name = str(item.get('name') or item.get('player') or '').strip()
		if not name:
			warnings.append('dropped competitor without a name')
			continue
		share = item.get('market_share')
		number = _number(share) if share not in (None, '') else None
		out.append({
			'name': name,
			'market_share': None if number is None else max(0.0, min(100.0, number)),
		})
	return out


class MarketSalesResearch:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def analyze_market_trends(self, product_category: str, region: str, metrics: list = ['market_size', 'growth_rate', 'customer_segments']) -> dict:
		require_text(product_category=product_category, region=region)
		metric_list = string_list(metrics) or ['market_size']
		warnings: list[str] = []

		context = ''
		try:
			results = self.search_engine.search(
				f"{product_category} market trends {region} market size growth", num_results=5,
			)
			context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:300]}" for r in results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		metrics_str = ', '.join(metric_list)
		prompt = (
			f"You are a market research analyst. Analyze market trends for the following.\n\n"
			f"Product Category: {product_category}\nRegion: {region}\nMetrics: {metrics_str}\n\n"
			f"Research context:\n{context}\n\n"
			f"Return JSON with keys: market_overview, market_size (with unit and year), "
			f"growth_rate (CAGR percentage), market_size_forecast_5yr, customer_segments (list with: "
			f"segment_name, size_percentage, key_needs (list), buying_behavior), "
			f"competitive_landscape (list of top players with market_share), key_trends (list), "
			f"opportunities (list), threats (list), entry_barriers (list), sales_channels (list), "
			f"pricing_insights, recommendations (list)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['market_overview'],
			optional_keys=['customer_segments', 'competitive_landscape', 'key_trends',
			               'opportunities', 'threats', 'entry_barriers', 'sales_channels',
			               'pricing_insights', 'recommendations'],
		)
		warnings += list(result.get('warnings') or [])

		growth = None
		raw_growth = result.get('growth_rate')
		if raw_growth not in (None, ''):
			growth = _number(raw_growth)
			if growth is None:
				warnings.append(f'non-numeric growth_rate {raw_growth!r} dropped')
			else:
				growth = max(-100.0, min(1000.0, growth))

		out: dict = {
			'product_category': product_category,
			'region': region,
			'metrics': metric_list,
			'market_overview': str(result.get('market_overview') or ''),
			'market_size': _market_size(result.get('market_size')),
			'growth_rate': growth,
			'market_size_forecast_5yr': result.get('market_size_forecast_5yr') or '',
			'customer_segments': _segments(result.get('customer_segments'), warnings),
			'competitive_landscape': _players(result.get('competitive_landscape'), warnings),
			'key_trends': string_list(result.get('key_trends')),
			'opportunities': string_list(result.get('opportunities')),
			'threats': string_list(result.get('threats')),
			'entry_barriers': string_list(result.get('entry_barriers')),
			'sales_channels': string_list(result.get('sales_channels')),
			'pricing_insights': result.get('pricing_insights') or '',
			'recommendations': string_list(result.get('recommendations')),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'market_sales_research': {'description': 'Analyzes market trends, segments, and sales channel opportunities.',
	 'method': 'analyze_market_trends',
	 'params': [{'name': 'product_category', 'type': 'str', 'required': True},
	            {'name': 'region', 'type': 'str', 'required': True},
	            {'name': 'metrics',
	             'type': 'list',
	             'required': False,
	             'default': ['market_size', 'growth_rate', 'customer_segments']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.market_sales_research',
	 'class': 'MarketSalesResearch',
	 'category': 'research',
	 'builder': False,
	 'effects': 'read'},
}
