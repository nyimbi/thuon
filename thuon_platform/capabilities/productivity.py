# capabilities/productivity.py
"""Productivity capabilities: vault export, usage stats, hybrid search.

Hybrid search fuses the BM25 knowledge index (knowledge_ingestion) with
vector search (tools.vector_search) via reciprocal rank fusion.
"""

import json
import re
import time
from pathlib import Path


class VaultExportCap:
	"""Export decisions + recent runs into an Obsidian vault as OFM notes."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def export(self, vault_path: str = '', include_decisions: str = 'true', limit: int = 100) -> dict:
		explicit = str(vault_path or '').strip()
		if explicit:
			root = Path(explicit).expanduser()
		elif (Path.home() / 'src/pjs/work_docs').exists():
			root = Path.home() / 'src/pjs/work_docs'
		else:
			from core.chat_store import data_dir

			root = data_dir() / 'vault_export'
		out_dir = root / 'Thuon'
		out_dir.mkdir(parents=True, exist_ok=True)
		written: list[str] = []

		decisions_path = out_dir / 'Decisions.md'
		lines = ['# Thuon decisions', '', 'Related: [[Runs Recent]]', '']
		if str(include_decisions or '').strip().lower() in ('true', '1', 'yes'):
			from capabilities.decision_log import DecisionStore

			for d in DecisionStore().list(status='all', limit=int(limit or 100)):
				lines.append(f"## {d.get('decision')}")
				lines.append(f"- Forecast: {d.get('forecast_pct')}% · Status: {d.get('status')}"
							 + (f" · Brier: {d.get('brier')}" if d.get('brier') is not None else ''))
				if d.get('rationale'):
					lines.append(f"- Rationale: {d.get('rationale')}")
				if d.get('actual'):
					lines.append(f"- Outcome: {d.get('actual')}")
				lines.append('')
		decisions_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
		written.append(str(decisions_path))

		try:
			from core.chat_store import get_chat_store

			runs = get_chat_store().list_capability_runs(limit=20)
		except Exception:
			runs = []
		runs_path = out_dir / 'Runs Recent.md'
		rlines = ['# Recent capability runs', '', 'Related: [[Decisions]]', '']
		for r in runs:
			rlines.append(f"- `{r.get('capability')}` — {r.get('status')} · {r.get('elapsed')}s")
		runs_path.write_text('\n'.join(rlines) + '\n', encoding='utf-8')
		written.append(str(runs_path))
		return {'status': 'success', 'vault': str(root), 'written': written, 'count': len(written)}


class UsageStatsCap:
	"""Per-capability usage rollups over persisted capability runs."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def summary(self, window_days: int = 30) -> dict:
		from core.chat_store import get_chat_store

		days = max(1, int(window_days or 30))
		cutoff = time.time() - days * 86400
		rows = get_chat_store().list_capability_runs(limit=200)
		by_cap: dict[str, dict] = {}
		total = 0
		errors = 0
		for row in rows:
			try:
				created = float(row.get('created_at') or 0)
			except Exception:
				created = 0
			if created and created < cutoff:
				continue
			total += 1
			cap = str(row.get('capability') or '?')
			bucket = by_cap.setdefault(cap, {'capability': cap, 'count': 0, 'errors': 0,
											 'elapsed_total_s': 0.0, 'last_at': 0})
			bucket['count'] += 1
			if str(row.get('status') or '').lower() not in ('success', 'ok', 'completed'):
				bucket['errors'] += 1
				errors += 1
			try:
				bucket['elapsed_total_s'] += float(row.get('elapsed') or 0)
			except Exception:
				pass
			bucket['last_at'] = max(bucket['last_at'], created)
		ranked = sorted(by_cap.values(), key=lambda b: -b['count'])
		for b in ranked:
			b['avg_elapsed_s'] = round(b['elapsed_total_s'] / b['count'], 3) if b['count'] else 0
			b['elapsed_total_s'] = round(b['elapsed_total_s'], 3)
		return {'status': 'success', 'window_days': days, 'sampled_runs': len(rows),
				'total': total, 'errors': errors, 'by_capability': ranked[:20]}

	def set_llm_budget(self, capability: str = '', daily_token_limit: str = '') -> dict:
		"""Set a per-capability daily token budget (estimated from runs)."""
		from core.capability_support import require_text
		from core.llm_budgets import LlmBudgetStore

		require_text(capability=capability, daily_token_limit=daily_token_limit)
		try:
			row = LlmBudgetStore().set_budget(capability, int(float(daily_token_limit)))
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'budget': row}

	def budget_status(self) -> dict:
		"""Today's estimated token usage vs configured budgets."""
		from core.chat_store import get_chat_store
		from core.llm_budgets import LlmBudgetStore, usage_today

		store = LlmBudgetStore()
		chat = get_chat_store()
		out: list[dict] = []
		for b in store.budgets():
			used = usage_today(str(b['capability']), chat_store=chat)
			limit = int(b['daily_token_limit'])
			out.append({**b, 'used_today_est': used, 'exceeded': used > limit})
		return {'status': 'success', 'budgets': out}

	def verify_audit_chain(self) -> dict:
		"""Verify the hash chain over recorded capability runs."""
		from core.chat_store import get_chat_store

		result = get_chat_store().verify_run_chain()
		return {'status': 'success', **result}


class HybridSearchCap:
	"""BM25 + vector search fused with reciprocal rank fusion (RRF)."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def search(self, query: str = '', top_k: int = 10, collection: str = 'default') -> dict:
		"""Delegates to KbQueryCap (single retrieval implementation: source
		filtering, relevance gates, optional rerank). The legacy `collection`
		param maps to a source substring filter ('default' = whole KB)."""
		from capabilities.kb_query import KbQueryCap
		from core.capability_support import clamp, require_text

		require_text(query=query)
		limit = int(clamp(top_k, 1, 50, default=10))
		source_filter = '' if str(collection or 'default') == 'default' else str(collection)
		out = KbQueryCap().search(query=str(query), source=source_filter, mode='hybrid', limit=limit)
		if out.get('status') != 'success':
			return out
		return {'status': 'success', 'results': out.get('results') or [], 'count': out.get('count', 0),
				'bm25_count': out.get('total', 0), 'vector_count': out.get('count', 0),
				'bm25_error': out.get('bm25_error') or '', 'vector_error': out.get('vector_error') or '',
				'reranked': out.get('reranked', False)}


_CURRENCY_SYMBOLS = {'USD': '$', 'EUR': '€', 'GBP': '£', 'KES': 'KSh', 'JPY': '¥',
                   'INR': '₹', 'AED': 'د.إ', 'ZAR': 'R', 'NGN': '₦', 'GHS': '₵',
                   'TZS': 'TSh', 'UGX': 'USh', 'CHF': 'CHF', 'CAD': '$', 'AUD': '$',
                   'CNY': '¥', 'KRW': '₩', 'BRL': 'R$', 'MXN': '$', 'TRY': '₺',
                   'PLN': 'zł', 'SEK': 'kr', 'NOK': 'kr', 'DKK': 'kr', 'NZD': '$',
                   'SGD': '$', 'HKD': '$'}


_PASSPORT_DEMONYMS = {'KEN': 'Kenyan', 'UGA': 'Ugandan', 'TZA': 'Tanzanian', 'GBR': 'British',
                    'USA': 'American', 'CAN': 'Canadian', 'AUS': 'Australian', 'IND': 'Indian',
                    'NGA': 'Nigerian', 'ZAF': 'South African', 'ETH': 'Ethiopian', 'GHA': 'Ghanaian'}


class TravelBriefCap:
	"""Compile a business travel brief (markdown) from calendar-ish events."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def compile(self, title: str = '', events: str = '', notes: str = '') -> dict:
		from core.capability_support import parse_items_value

		items = [e for e in parse_items_value(events) if isinstance(e, dict)]
		def _day(e: dict) -> str:
			return str(e.get('start') or e.get('date') or 'unscheduled')[:10]

		by_day: dict[str, list] = {}
		for e in items:
			by_day.setdefault(_day(e), []).append(e)
		lines = [f'# {title or "Travel brief"}', '']
		for day in sorted(by_day):
			lines.append(f'## {day}')
			for e in sorted(by_day[day], key=lambda x: str(x.get('start') or '')):
				when = str(e.get('start') or '')[11:16]
				until = str(e.get('end') or '')[11:16]
				span = f'{when}-{until}' if when and until else when
				where = f" @ {e.get('location')}" if e.get('location') else ''
				lines.append(f"- {span} {e.get('title') or 'Event'}{where}".rstrip())
			lines.append('')
		if str(notes or '').strip():
			lines += ['## Notes', str(notes).strip(), '']
		lines += ['## Checklist', '- Passport/documents', '- Chargers & adapters', '- Boarding passes / hotel details', '- Offline copies of addresses']
		markdown = chr(10).join(lines) + chr(10)
		return {'status': 'success', 'markdown': markdown, 'days': len(by_day), 'events': len(items)}

	def brief(self, place: str = '', days: int = 3, passport: str = '') -> dict:
		"""Gather a live travel brief: weather, currency/country facts, sights, visa note."""
		from capabilities.core_nodes import _checked_request
		from core.capability_support import require_text

		require_text(place=place)
		try:
			int(days or 3)
		except (TypeError, ValueError):
			return {'status': 'error', 'error': f'days must be an integer: {days!r}', 'sources_errors': []}
		import urllib.parse as _up

		def _get_json(url: str):
			# Disk cache keyed by URL: CountriesNow lists are country-sized, the
			# weather forecast moves hourly, Nominatim expects rate discipline —
			# identical briefs must not re-download the world. Error payloads
			# are never cached.
			import hashlib as _hl
			import json as _json
			import time as _time

			from core.bundle import writable_data_dir as _wdd

			_hosts_ttl = (('api.open-meteo.com', 3600), ('countriesnow', 86400),
						 ('nominatim', 86400), ('geocoding-api', 86400), ('wikipedia', 604800))
			ttl = next((v for k, v in _hosts_ttl if k in url), 3600)
			cache_file = _wdd() / 'cache' / 'travel' / f"{_hl.sha256(url.encode()).hexdigest()[:20]}.json"
			try:
				if cache_file.exists() and _time.time() - cache_file.stat().st_mtime < ttl:
					cached = _json.loads(cache_file.read_text(encoding='utf-8'))
					return cached.get('payload'), []
			except Exception:
				pass
			resp, _final = _checked_request('GET', url, {'User-Agent': 'ThuonTravelBrief/1.0'}, None, 15.0)
			payload = resp.json()
			try:
				if not (isinstance(payload, dict) and payload.get('error')):
					cache_file.parent.mkdir(parents=True, exist_ok=True)
					# Atomic put: parallel legs may cache the same URL
					# (iso list) concurrently — never leave a torn file.
					import threading as _threading

					_tmp = cache_file.with_suffix(f'.tmp{_threading.get_ident()}')
					_tmp.write_text(_json.dumps({'url': url, 'payload': payload}), encoding='utf-8')
					_tmp.replace(cache_file)
			except Exception:
				pass
			return payload, list(resp.headers.items()) if hasattr(resp, 'headers') else []

		errors: list[dict] = []
		place_q = _up.quote(str(place), safe='')

		# 1) Geocode (Open-Meteo, no key)
		geo = None
		try:
			data, _h = _get_json(f'https://geocoding-api.open-meteo.com/v1/search?name={place_q}&count=1&language=en&format=json')
			results = data.get('results') or []
			geo = results[0] if results else None
		except Exception as exc:
			errors.append({'source': 'geocoding', 'error': str(exc)[:200]})
		if not geo:
			return {'status': 'error', 'error': f'place not found: {place}', 'sources_errors': errors}
		lat, lon = geo.get('latitude'), geo.get('longitude')
		country_name = str(geo.get('country') or place)
		country_code = str(geo.get('country_code') or '').upper()  # alpha-2 from Open-Meteo
		tz_name = str(geo.get('timezone') or '')

		def _leg_weather():
			_errs: list[dict] = []
			# 2) Weather forecast (Open-Meteo)
			weather: list[dict] = []
			try:
				forecast_days = max(1, min(7, int(days or 3)))
				lat_q = _up.quote(str(float(lat)))
				lon_q = _up.quote(str(float(lon)))
				wdata, _h = _get_json(f'https://api.open-meteo.com/v1/forecast?latitude={lat_q}&longitude={lon_q}&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&forecast_days={forecast_days}&timezone=auto')
				daily = wdata.get('daily') or {}
				for i, day in enumerate(daily.get('time') or []):
					weather.append({'date': day,
						'max_c': (daily.get('temperature_2m_max') or [None] * 99)[i] if i < len(daily.get('temperature_2m_max') or []) else None,
						'min_c': (daily.get('temperature_2m_min') or [None] * 99)[i] if i < len(daily.get('temperature_2m_min') or []) else None,
						'rain_chance_pct': (daily.get('precipitation_probability_max') or [None] * 99)[i] if i < len(daily.get('precipitation_probability_max') or []) else None})
			except Exception as exc:
				_errs.append({'source': 'weather', 'error': str(exc)[:200]})
			return {'weather': weather}, _errs

		def _leg_country():
			_errs: list[dict] = []
			# 3) Country facts + currency (CountriesNow, no key; REST Countries v3.1 deprecated)
			country: dict = {}
			cca3_alpha3 = ''
			capital = ''
			currency: dict = {}
			population = ''
			try:
				def _cn_rows(ep):
					last_err = ''
					for _attempt in range(2):
						data, _h = _get_json(f'https://countriesnow.space/api/v0.1/countries/{ep}')
						if isinstance(data, dict) and data.get('error'):
							last_err = str(data.get('msg') or data.get('error'))
							if _attempt == 0:
								import time as _time

								_time.sleep(1.5)
								continue
							break
						rows = data.get('data') if isinstance(data, dict) else data
						return rows if isinstance(rows, list) else []
					raise ValueError(f'countriesNow {ep} failed: {last_err}')

				# Geocoding gives alpha-2 (GB); lists variously key alpha-2/alpha-3/name — accept any,
				# and resolve the true alpha-3 for the return contract.
				cca3s = {country_code} if country_code else set()
				cca3_alpha3 = ''
				try:
					for _r in _cn_rows('iso'):
						if isinstance(_r, dict) and str(_r.get('Iso2') or '').upper() == country_code:
							cca3_alpha3 = str(_r.get('Iso3') or '').upper()
							if cca3_alpha3:
								cca3s.add(cca3_alpha3)
							break
				except Exception:
					pass

				def _match(rows, ep):
					for r in rows:
						if not isinstance(r, dict):
							continue
						codes = {str(r.get(k) or '').upper() for k in ('iso3', 'Iso3', 'iso2', 'Iso2', 'code')}
						if codes & cca3s or str(r.get('country') or r.get('name') or '').lower() == country_name.lower():
							return r
					_errs.append({'source': f'country:{ep}', 'error': f'country {country_code} not found in {ep} list'})
					return {}

				try:
					cap_row = _match(_cn_rows('capital'), 'capital')
					capital = str(cap_row.get('capital') or '')
				except Exception as exc:
					_errs.append({'source': 'country:capital', 'error': str(exc)[:200]})
				try:
					cur_row = _match(_cn_rows('currency'), 'currency')
					code_cur = str(cur_row.get('currency') or '')
					if code_cur:
						currency = {'code': code_cur, 'name': '', 'symbol': _CURRENCY_SYMBOLS.get(code_cur, '')}
				except Exception as exc:
					_errs.append({'source': 'country:currency', 'error': str(exc)[:200]})
				try:
					pop_row = _match(_cn_rows('population'), 'population')
					counts = pop_row.get('populationCounts') or []
					if counts:
						latest = max(counts, key=lambda c: int(c.get('year') or 0))
						population = latest.get('value')
				except Exception as exc:
					_errs.append({'source': 'country:population', 'error': str(exc)[:200]})
				country = {'capital': [capital] if capital else [], 'population': population,
					'currencies': {currency['code']: {'name': '', 'symbol': currency.get('symbol', '')}} if currency.get('code') else {}}
			except Exception as exc:
				_errs.append({'source': 'country', 'error': str(exc)[:200]})
			return {'country': country, 'cca3_alpha3': cca3_alpha3, 'capital': capital, 'currency': currency, 'population': population}, _errs

		def _leg_sites():
			_errs: list[dict] = []
			# 4) Sights (Nominatim) + place overview (Wikipedia)
			sites: list[dict] = []
			try:
				sdata, _h = _get_json(f"https://nominatim.openstreetmap.org/search?q={_up.quote('attractions in ' + str(place), safe='')}&format=json&limit=8")
				for item in (sdata if isinstance(sdata, list) else []):
					sites.append({'name': item.get('display_name', '').split(',')[0], 'type': item.get('type', ''),
						'address': item.get('display_name', '')})
			except Exception as exc:
				_errs.append({'source': 'sites', 'error': str(exc)[:200]})
			overview = ''
			try:
				wdata, _h = _get_json(f'https://en.wikipedia.org/api/rest_v1/page/summary/{_up.quote(str(geo.get("name") or place))}')
				overview = str(wdata.get('extract') or '')[:900]
			except Exception as exc:
				_errs.append({'source': 'wikipedia', 'error': str(exc)[:200]})
			return {'sites': sites, 'overview': overview}, _errs

		def _leg_visa():
			_errs: list[dict] = []
			# 5) Visa note: search by PASSPORT country demonym/name, not destination
			visa_note = ''
			passport_code = str(passport or '').strip().upper()
			if passport_code:
				try:
					pname = passport_code
					passport_alpha3 = passport_code
					try:
						iso_data, _h = _get_json('https://countriesnow.space/api/v0.1/countries/iso')
						for r in (iso_data.get('data') or []):
							if not isinstance(r, dict):
								continue
							codes = {str(r.get('Iso3') or '').upper(): str(r.get('Iso3') or '').upper(), str(r.get('Iso2') or '').upper(): str(r.get('Iso3') or '').upper()}
							if passport_code in codes or str(r.get('name') or '').upper() == passport_code:
								pname = str(r.get('name') or passport_code)
								passport_alpha3 = codes.get(passport_code) or str(r.get('Iso3') or passport_code).upper()
								break
					except Exception:
						pass
					demonym = _PASSPORT_DEMONYMS.get(passport_alpha3, pname)
					q = _up.quote(f'Visa requirements for {demonym} citizens visiting {country_name}', safe='')
					sdata, _h = _get_json(f'https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}&format=json&srlimit=3')
					hits = (((sdata.get('query') or {}).get('search')) or [])
					titles = [h.get('title', '') for h in hits if isinstance(h, dict)]
					_keys = [k.lower() for k in (demonym, pname.split(' ')[0]) if k]
					_pref = [x for x in titles if any(k and k in x.lower() for k in _keys)]
					if _pref:
						titles = _pref
					visa_note = ('See: ' + '; '.join(titles) + ' — verify with the embassy/consulate before travel.') if titles else 'No visa summary found — check the destination embassy/consulate directly.'
				except Exception as exc:
					_errs.append({'source': 'visa', 'error': str(exc)[:200]})
					visa_note = 'Visa check failed — verify with the embassy/consulate directly.'
			return {'visa_note': visa_note, 'passport_code': passport_code}, _errs

		# Legs 2-5 are independent after geocoding: run concurrently under
		# an overall 60s budget (each HTTP call times out at 15s; the
		# country leg makes several cached calls). Per-leg errors are
		# re-ordered deterministically regardless of completion order.
		weather: list[dict] = []
		country: dict = {}
		cca3_alpha3 = ''
		capital = ''
		currency: dict = {}
		sites: list[dict] = []
		overview = ''
		visa_note = ''
		passport_code = str(passport or '').strip().upper()
		_leg_fns = {'weather': _leg_weather, 'country': _leg_country, 'sites': _leg_sites, 'visa': _leg_visa}
		_parts: dict = {}
		_errs_by_leg: dict[str, list] = {}
		try:
			from concurrent.futures import ThreadPoolExecutor, wait as _fut_wait

			_executor = ThreadPoolExecutor(max_workers=4)
			_futs = {_executor.submit(_fn): _n for _n, _fn in _leg_fns.items()}
			_done, _pending = _fut_wait(_futs, timeout=60)
			for _fut in _pending:
				_errs_by_leg[_futs[_fut]] = [{'source': _futs[_fut], 'error': 'leg exceeded 60s budget'}]
			for _fut in _done:
				try:
					_vars, _errs = _fut.result()
					_parts[_futs[_fut]] = _vars
					_errs_by_leg[_futs[_fut]] = _errs
				except Exception as _exc:
					_errs_by_leg[_futs[_fut]] = [{'source': _futs[_fut], 'error': str(_exc)[:200]}]
			_executor.shutdown(wait=False)
		except Exception as _exc:
			errors.append({'source': 'brief-legs', 'error': str(_exc)[:200]})
		for _n in ('weather', 'country', 'sites', 'visa'):
			errors.extend(_errs_by_leg.get(_n, []))
		weather = (_parts.get('weather') or {}).get('weather', [])
		_country = _parts.get('country') or {}
		country = _country.get('country', {})
		cca3_alpha3 = _country.get('cca3_alpha3', '')
		capital = _country.get('capital', '')
		currency = _country.get('currency', {})
		sites = (_parts.get('sites') or {}).get('sites', [])
		overview = (_parts.get('sites') or {}).get('overview', '')
		visa_note = (_parts.get('visa') or {}).get('visa_note', '')
		passport_code = (_parts.get('visa') or {}).get('passport_code', passport_code)

		# 6) Markdown brief
		lines = [f"# Travel brief — {geo.get('name') or place} ({country_name})", '']
		if overview:
			lines += [overview, '']
		capital = (country.get('capital') or [''])[0] if country.get('capital') else ''
		lines.append(f"- Capital: {capital or '—'} · Currency: {(currency.get('name') or currency.get('code') or '—')} ({currency.get('code', '—')} {currency.get('symbol', '')}) · Population: {country.get('population', '—')}")
		lines.append(f'- Timezone: {tz_name or "—"}')
		if visa_note: lines.append(f'- Visa ({passport_code}): {visa_note}')
		lines.append('')
		if weather:
			lines.append('## Weather')
			for w in weather:
				lines.append(f"- {w['date']}: {w['min_c']}–{w['max_c']}°C, rain chance {w['rain_chance_pct']}%" if w['rain_chance_pct'] is not None else f"- {w['date']}: {w['min_c']}–{w['max_c']}°C")
			lines.append('')
		if sites:
			lines.append('## Places to see')
			for s in sites:
				lines.append(f"- {s['name']}")
			lines.append('')
		markdown = chr(10).join(lines) + chr(10)
		return {'status': 'success', 'place': str(place), 'country': country_name, 'cca3': cca3_alpha3 or country_code, 'country_code': country_code,
			'weather': weather, 'currency': currency, 'capital': capital, 'sites': sites,
			'visa_note': visa_note, 'overview': overview, 'markdown': markdown,
			'sources_errors': errors}

	def _save_trip_doc(self, slug: str, markdown: str) -> dict | None:
		try:
			from core.company_profile import get_company_profile

			return get_company_profile().ingest_document(f'trips/{slug}.md', markdown)
		except Exception as exc:
			# Surfaced, not swallowed: callers include save_error in results.
			return {'status': 'error', 'error': f'{type(exc).__name__}: {str(exc)[:200]}'}

	def plan_itinerary(self, place: str = '', days: str = '3', interests: str = '', passport: str = '') -> dict:
		"""Day-by-day itinerary from the live brief: sights rotated across
		days (morning/afternoon/evening), weather per day. Saved as a KB
		trip document under trips/."""
		from core.capability_support import clamp as _clamp, require_text as _req

		_req(place=place)
		ndays = int(_clamp(days, 1, 14, default=3))
		data = self.brief(place=str(place), days=ndays, passport=str(passport or ''))
		sites = [s for s in (data.get('sites') or []) if isinstance(s, dict) and s.get('name')]
		weather = {str(w.get('date')): w for w in (data.get('weather') or []) if isinstance(w, dict)}
		slots = ['Morning', 'Afternoon', 'Evening']
		idx = 0
		lines = [f"# Itinerary — {place} ({ndays} day{'s' if ndays != 1 else ''})", '']
		if interests:
			lines += [f'Interests: {interests}', '']
		if data.get('overview'):
			lines += [str(data['overview'])[:600], '']
		day_dates = sorted(weather)[:ndays]
		for d in range(ndays):
			when = day_dates[d] if d < len(day_dates) else f'Day {d + 1}'
			w = weather.get(when) or {}
			lines.append(f'## {when}')
			if w:
				rain = f", rain {w.get('rain_chance_pct')}%" if w.get('rain_chance_pct') is not None else ''
				lines.append(f"Weather: {w.get('min_c')}–{w.get('max_c')}°C{rain}")
			for slot in slots:
				if idx < len(sites):
					s = sites[idx]
					lines.append(f"- {slot}: {s['name']} ({s.get('type') or 'sight'})")
					idx += 1
				else:
					lines.append(f'- {slot}: free / revisit favourites')
			lines.append('')
		if data.get('visa_note'):
			lines += ['## Visa', str(data['visa_note']), '']
		markdown = '\n'.join(lines)
		slug = re.sub(r'[^a-z0-9]+', '-', str(place).lower()).strip('-') or 'trip'
		saved = self._save_trip_doc(f'{slug}-itinerary', markdown)
		return {'status': 'success', 'place': str(place), 'days': ndays,
				'markdown': markdown, 'saved': saved,
				'save_error': (saved or {}).get('error') if isinstance(saved, dict) else None}

	def packing_list(self, place: str = '', days: str = '3', activities: str = '') -> dict:
		"""Weather/activity-driven packing checklist for a trip."""
		from core.capability_support import clamp as _clamp, require_text as _req

		_req(place=place)
		ndays = int(_clamp(days, 1, 30, default=3))
		data = self.brief(place=str(place), days=min(7, ndays), passport='')
		weather = [w for w in (data.get('weather') or []) if isinstance(w, dict)]
		def _f(v):
			try:
				return float(v)
			except (TypeError, ValueError):
				return None

		maxs = [x for x in (_f(w.get('max_c')) for w in weather) if x is not None]
		mins = [x for x in (_f(w.get('min_c')) for w in weather) if x is not None]
		rainy = any((_f(w.get('rain_chance_pct')) or 0) >= 50 for w in weather)
		items: list[dict] = [{'item': 'Passport / travel documents', 'reason': 'essential'},
							 {'item': 'Phone charger + adapter', 'reason': 'essential'},
							 {'item': 'Payment cards + small cash', 'reason': 'essential'}]
		acts = str(activities or '').lower()
		if maxs and max(maxs) >= 28:
			items.append({'item': 'Sun protection + breathable clothing', 'reason': f'hot: up to {max(maxs):.0f}°C'})
		if mins and min(mins) <= 5:
			items.append({'item': 'Warm layers + insulated jacket', 'reason': f'cold: down to {min(mins):.0f}°C'})
		elif maxs and max(maxs) < 18:
			items.append({'item': 'Mid-weight jacket', 'reason': 'cool temperatures'})
		if rainy:
			items.append({'item': 'Rain jacket / umbrella', 'reason': 'rain chance ≥50% some days'})
		if 'beach' in acts or 'swim' in acts:
			items.append({'item': 'Swimwear + sunscreen', 'reason': 'beach activities'})
		if 'hik' in acts or 'trek' in acts or 'mountain' in acts:
			items.append({'item': 'Hiking boots + daypack', 'reason': 'hiking activities'})
		if 'business' in acts or 'meeting' in acts or 'conference' in acts:
			items.append({'item': 'Smart outfit + laptop kit', 'reason': 'business activities'})
		if 'gym' in acts or 'run' in acts:
			items.append({'item': 'Workout kit + trainers', 'reason': 'exercise activities'})
		items.append({'item': f'Clothing for {ndays} day(s) + sleepwear', 'reason': 'duration'})
		markdown = '\n'.join([f'# Packing list — {place} ({ndays} days)', ''] +
							 [f"- [ ] {i['item']} ({i['reason']})" for i in items])
		return {'status': 'success', 'place': str(place), 'days': ndays,
				'items': items, 'markdown': markdown}

	def trip_wallet(self, bookings: str = '', place: str = '') -> dict:
		"""Turn pasted booking confirmations (flights/hotels/trains) into a
		structured wallet document saved to the KB under trips/."""
		from core.capability_support import require_text as _req

		_req(bookings=bookings)
		raw = str(bookings)
		entries: list[dict] = []
		try:
			parsed = json.loads(raw)
			if isinstance(parsed, list):
				for item in parsed:
					if isinstance(item, dict):
						entries.append({'title': str(item.get('title') or item.get('name') or 'Booking'),
										'date': str(item.get('date') or '')[:10],
										'time': str(item.get('time') or ''),
										'code': str(item.get('code') or ''),
										'kind': str(item.get('kind') or item.get('type') or '')})
		except (ValueError, TypeError):
			entries = []
		warnings: list[str] = []
		if not entries:
			for line in [ln.strip() for ln in raw.splitlines() if ln.strip()]:
				dm = re.search(r'(\d{4}-\d{2}-\d{2})', line) or re.search(r'(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})', line)
				when = ''
				if dm and len(dm.group(0)) == 10 and dm.group(0)[4] == '-':
					when = dm.group(0)
				elif dm:
					when = f'{dm.group(3)}-{int(dm.group(2)):02d}-{int(dm.group(1)):02d}'
				if when:
					try:
						__import__('datetime').date.fromisoformat(when)
					except ValueError:
						warnings.append(f'invalid date {when!r} in line: {line[:80]}')
						when = ''
				tm = re.search(r'\b([01]?\d|2[0-3]):([0-5]\d)\b', line)
				code_m = re.search(r'\b([A-Z]{2}\d{3,4})\b', line)
				low = line.lower()
				kind = ('flight' if 'flight' in low or code_m else
						'hotel' if 'hotel' in low or 'check-in' in low else
						'train' if 'train' in low else '')
				entries.append({'title': line[:160], 'date': when,
								'time': tm.group(0) if tm else '',
								'code': code_m.group(1) if code_m else '', 'kind': kind})
		for _e in entries:
			if _e.get('date'):
				try:
					__import__('datetime').date.fromisoformat(str(_e['date'])[:10])
				except ValueError:
					warnings.append(f"invalid date {_e['date']!r} in entry: {str(_e.get('title') or '')[:80]}")
					_e['date'] = ''
		entries.sort(key=lambda e: (e.get('date') or '9999', e.get('time') or ''))
		slug = re.sub(r'[^a-z0-9]+', '-', str(place or 'trip').lower()).strip('-') or 'trip'
		lines = [f'# Trip wallet — {place or slug}', '']
		for e in entries:
			meta = ' · '.join(x for x in (e.get('date'), e.get('time'), e.get('code')) if x)
			lines.append(f"- [{e.get('kind') or 'booking'}] {e['title']}" + (f' ({meta})' if meta else ''))
		markdown = '\n'.join(lines) + '\n'
		saved = self._save_trip_doc(f'{slug}-wallet', markdown)
		return {'status': 'success', 'count': len(entries), 'entries': entries,
				'markdown': markdown, 'saved': saved, 'warnings': warnings,
				'save_error': (saved or {}).get('error') if isinstance(saved, dict) else None}



# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'vault_export': {'description': 'Export decisions and recent runs into an Obsidian vault as Obsidian-flavoured '
	                'markdown with wikilinks.',
	 'method': 'export',
	 'params': [{'name': 'vault_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Vault root (defaults to ~/src/pjs/work_docs if present)'},
	            {'name': 'include_decisions',
	             'type': 'str',
	             'required': False,
	             'default': 'true',
	             'description': 'true|false'},
	            {'name': 'limit',
	             'type': 'int',
	             'required': False,
	             'default': 100,
	             'description': 'Max decisions exported'}],
	 'deps': [],
	 'module': 'capabilities.productivity',
	 'class': 'VaultExportCap',
	 'category': 'content',
	 'builder': True,
	 'effects': 'write'},
	'usage_stats': {'description': 'Per-capability usage rollups (count, errors, avg elapsed) over persisted '
	                'capability runs.',
	 'method': 'summary',
	 'params': [{'name': 'window_days',
	             'type': 'int',
	             'required': False,
	             'default': 30,
	             'description': 'Lookback window in days'}],
	 'deps': [],
	 'module': 'capabilities.productivity',
	 'class': 'UsageStatsCap',
	 'category': 'analytics',
	 'builder': True,
	 'effects': 'read',
	 'method_effects': {'set_llm_budget': 'write'}},
	'hybrid_search': {'description': 'Hybrid KB search: fuses the BM25 knowledge index with vector search via '
	                'reciprocal rank fusion.',
	 'method': 'search',
	 'params': [{'name': 'query',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Search query'},
	            {'name': 'top_k',
	             'type': 'int',
	             'required': False,
	             'default': 10,
	             'description': 'Results (1-50)'},
	            {'name': 'collection',
	             'type': 'str',
	             'required': False,
	             'default': 'default',
	             'description': 'Vector collection name'}],
	 'deps': [],
	 'module': 'capabilities.productivity',
	 'class': 'HybridSearchCap',
	 'category': 'research',
	 'builder': True,
	 'effects': 'read'},
	'travel_brief': {'description': 'Gather a live travel brief for a destination (weather forecast, '
	                'currency/capital/population, sights, Wikipedia overview, passport visa note) from '
	                'keyless public APIs; the compile method formats caller-supplied calendar events '
	                'instead.',
	 'method': 'brief',
	 'params': [{'name': 'place',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Destination place (city/region/country)'},
	            {'name': 'days',
	             'type': 'int',
	             'required': False,
	             'default': 3,
	             'description': 'Forecast days (1-7)'},
	            {'name': 'passport',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Passport country alpha-3 (KEN), alpha-2 (KE) or name, for the visa '
	                            'note'}],
	 'deps': ['open-meteo', 'countriesnow', 'nominatim', 'wikipedia'],
	 'module': 'capabilities.productivity',
	 'class': 'TravelBriefCap',
	 'category': 'research',
	 'builder': True,
	 'effects': 'write',
	 'method_effects': {'plan_itinerary': 'write', 'packing_list': 'read', 'trip_wallet': 'write', 'compile': 'read'}},
}
