# capabilities/finance_intelligence.py
"""Personal financial intelligence over user-supplied data (deterministic).

portfolio: holdings JSON -> positions, weights, total.
budget: transactions JSON -> monthly category burn, median-burn runway
		against an optional balance, anomaly months.
networth: assets/liabilities JSON -> totals.

Informational only — every result carries a not-financial-advice
disclaimer. Malformed rows are skipped and counted, never fatal.
"""

from collections import defaultdict

from core.capability_support import parse_items_value

DISCLAIMER = 'Informational only — not financial advice. Verify figures against your own records.'


def _num(value) -> float:
	try:
		return float(value)
	except (TypeError, ValueError):
		return 0.0


def _rows(items) -> tuple[list[dict], int]:
	parsed = parse_items_value(items)
	if not isinstance(parsed, list):
		return [], 0
	rows = [r for r in parsed if isinstance(r, dict)]
	return rows, len(parsed) - len(rows)


class FinanceIntelligenceCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def portfolio(self, holdings: str = '') -> dict:
		rows, skipped = _rows(holdings)
		positions: list[dict] = []
		total = 0.0
		by_kind: dict[str, float] = defaultdict(float)
		for r in rows:
			qty = _num(r.get('quantity') or r.get('qty') or 0)
			price = _num(r.get('price') or r.get('unit_price') or 0)
			value = _num(r.get('value')) if r.get('value') is not None else qty * price
			kind = str(r.get('kind') or r.get('asset_class') or 'other')
			symbol = str(r.get('symbol') or r.get('name') or 'unknown')
			positions.append({'symbol': symbol, 'kind': kind, 'quantity': qty, 'price': price, 'value': round(value, 2)})
			total += value
			by_kind[kind] += value
		for p in positions:
			p['weight_pct'] = round(100.0 * p['value'] / total, 1) if total else 0.0
		return {'status': 'success', 'disclaimer': DISCLAIMER,
				'total_value': round(total, 2), 'positions': positions,
				'by_kind': {k: round(v, 2) for k, v in by_kind.items()},
				'skipped_rows': skipped}

	def budget(self, transactions: str = '', balance: str = '') -> dict:
		rows, skipped = _rows(transactions)
		monthly: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
		merchants: dict[str, float] = defaultdict(float)
		for r in rows:
			amount = _num(r.get('amount') or 0)
			month = str(r.get('date') or r.get('month') or '')[:7]
			category = str(r.get('category') or 'uncategorized')
			merchant = str(r.get('merchant') or r.get('name') or '')
			if month:
				monthly[month][category] += amount
			if merchant:
				merchants[merchant] += amount
		months = sorted(monthly)
		burn_by_month = {m: round(sum(monthly[m].values()), 2) for m in months}
		burns = sorted(burn_by_month.values())
		bal = _num(balance) if str(balance or '').strip() else None
		out_spend = [v for v in burns if v > 0]
		spend_burn = sorted(out_spend)
		median_spend = spend_burn[len(spend_burn) // 2] if spend_burn else 0.0
		anomalies = [{'month': m, 'burn': burn_by_month[m]} for m in months
					 if burn_by_month[m] > 0 and median_spend and burn_by_month[m] > 1.5 * median_spend]
		runway = None
		if bal is not None and median_spend:
			runway = round(bal / median_spend, 1)
		return {'status': 'success', 'disclaimer': DISCLAIMER,
				'months': months, 'burn_by_month': burn_by_month,
				'by_category_by_month': {m: {k: round(v, 2) for k, v in sorted(monthly[m].items())} for m in months},
				'median_monthly_spend': median_spend,
				'balance': bal, 'runway_months': runway,
				'top_merchants': [{'merchant': k, 'total': round(v, 2)}
								  for k, v in sorted(merchants.items(), key=lambda kv: -abs(kv[1]))[:10]],
				'anomaly_months': anomalies, 'skipped_rows': skipped}

	def networth(self, assets: str = '', liabilities: str = '') -> dict:
		def _total(items: str) -> tuple[float, list[dict], int]:
			rows, skipped = _rows(items)
			detail = [{'name': str(r.get('name') or 'item'), 'value': round(_num(r.get('value') or r.get('amount') or 0), 2)}
					  for r in rows]
			return round(sum(d['value'] for d in detail), 2), detail, skipped

		asset_total, asset_detail, skipped_a = _total(assets)
		liab_total, liab_detail, skipped_l = _total(liabilities)
		return {'status': 'success', 'disclaimer': DISCLAIMER,
				'assets_total': asset_total, 'liabilities_total': liab_total,
				'net_worth': round(asset_total - liab_total, 2),
				'assets': asset_detail, 'liabilities': liab_detail,
				'skipped_rows': skipped_a + skipped_l}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'finance_intelligence': {'description': 'Deterministic personal-finance intelligence over user-supplied JSON: budget '
	                'burn/runway/anomalies (default), portfolio weights, net worth. Informational '
	                'only, never advice.',
	 'method': 'budget',
	 'params': [{'name': 'transactions',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'JSON list of {date, amount, category, merchant}'},
	            {'name': 'balance',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional current balance for runway calculation'}],
	 'deps': [],
	 'module': 'capabilities.finance_intelligence',
	 'class': 'FinanceIntelligenceCap',
	 'category': 'analytics',
	 'builder': True,
	 'effects': 'write'},
}
