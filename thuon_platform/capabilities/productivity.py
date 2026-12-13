# capabilities/productivity.py
"""Productivity capabilities: vault export, usage stats, hybrid search.

Hybrid search fuses the BM25 knowledge index (knowledge_ingestion) with
vector search (tools.vector_search) via reciprocal rank fusion.
"""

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


class HybridSearchCap:
	"""BM25 + vector search fused with reciprocal rank fusion (RRF)."""

	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def search(self, query: str = '', top_k: int = 10, collection: str = 'default') -> dict:
		from core.capability_support import clamp, require_text

		require_text(query=query)
		limit = int(clamp(top_k, 1, 50, default=10))
		fused: dict[str, dict] = {}

		def _key(text: str, source: str) -> str:
			return (str(source or '') + '|' + ' '.join(str(text or '').lower().split())[:120])

		bm25_hits: list[dict] = []
		bm25_error = ''
		try:
			from core.chat_store import data_dir
			from core.knowledge_ingestion import KnowledgeIngestionPipeline

			candidates = list(data_dir().rglob('_company_kb.json'))
			pipe = (KnowledgeIngestionPipeline(store_path=str(candidates[0]))
					if candidates else KnowledgeIngestionPipeline())
			bm25_hits = pipe.search(str(query), top_k=limit)
		except Exception as exc:
			bm25_error = str(exc)
		for rank, hit in enumerate(bm25_hits):
			text = str(hit.get('text') or '')
			key = _key(text, hit.get('source', ''))
			entry = fused.setdefault(key, {'text': text, 'source': hit.get('source', ''),
										   'score': 0.0, 'sources': []})
			entry['score'] += 1.0 / (60 + rank + 1)
			entry['bm25_score'] = hit.get('score')
			if 'bm25' not in entry['sources']:
				entry['sources'].append('bm25')

		vector_hits: list[dict] = []
		vector_error = ''
		try:
			from tools.vector_search import VectorSearchTool

			raw = VectorSearchTool().search(str(query), collection=str(collection or 'default'), max_results=limit)
			if isinstance(raw, dict) and raw.get('status') == 'success':
				vector_hits = raw.get('results') or []
			elif isinstance(raw, dict):
				vector_error = str(raw.get('error') or 'vector search failed')
			elif isinstance(raw, list):
				vector_hits = raw
		except Exception as exc:
			vector_error = str(exc)
		for rank, hit in enumerate(vector_hits):
			if not isinstance(hit, dict):
				continue
			text = str(hit.get('text') or hit.get('content') or '')
			meta = hit.get('metadata') if isinstance(hit.get('metadata'), dict) else {}
			source = str(meta.get('source') or hit.get('id') or 'vector')
			key = _key(text, source)
			entry = fused.get(key)
			if entry is None:
				entry = fused[key] = {'text': text, 'source': source, 'score': 0.0, 'sources': []}
			entry['score'] += 1.0 / (60 + rank + 1)
			entry['vector_score'] = hit.get('score')
			if 'vector' not in entry['sources']:
				entry['sources'].append('vector')

		results = sorted(fused.values(), key=lambda e: -e['score'])[:limit]
		if not results and bm25_error and vector_error:
			return {'status': 'error', 'error': f'hybrid search failed (bm25: {bm25_error}; vector: {vector_error})'}
		return {'status': 'success', 'results': results, 'count': len(results),
				'bm25_count': len(bm25_hits), 'vector_count': len(vector_hits),
				'bm25_error': bm25_error or '', 'vector_error': vector_error or ''}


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
