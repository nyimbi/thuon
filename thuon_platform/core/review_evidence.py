# core/review_evidence.py
"""Review evidence store: performance-review packs from decisions.

Evidence items are added manually or imported from decision_log
(deduped by decision_id). A pack is a deterministic grouping by
period + category with a plain-text rendering — no invented
impact claims: the pack only ever restates recorded items.
Dual-backend: embedded PG (reviewev schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
CATEGORIES = ('decision', 'delivery', 'metric', 'feedback', 'learning', 'other')


def _day(value: str) -> _dt.date | None:
	text = str(value or '').strip()[:10]
	if not text:
		return None
	try:
		return _dt.date.fromisoformat(text)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


class ReviewEvidenceStore(PgDualMixin):
	_pg_schema = 'reviewev'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'review_evidence.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					"period TEXT NOT NULL, title TEXT NOT NULL, "
					"category TEXT NOT NULL DEFAULT 'other', "
					"detail TEXT NOT NULL DEFAULT '', evidence_date TEXT NOT NULL DEFAULT '', "
					"decision_id TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['items'], 'items', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					"period TEXT NOT NULL, title TEXT NOT NULL, "
					"category TEXT NOT NULL DEFAULT 'other', "
					"detail TEXT NOT NULL DEFAULT '', evidence_date TEXT NOT NULL DEFAULT '', "
					"decision_id TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL)")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_item(self, period: str, title: str, category: str = 'other',
				 detail: str = '', evidence_date: str = '',
				 decision_id: str = '') -> dict:
		period = str(period or '').strip()
		title = str(title or '').strip()
		if not period or not title:
			raise ValueError('period and title must be non-empty')
		category = str(category or 'other').strip().lower()
		if category not in CATEGORIES:
			raise ValueError(f'category must be one of {CATEGORIES}')
		day = _day(evidence_date)
		iid = uuid.uuid4().hex[:12]
		row = {'id': iid, 'period': period[:80], 'title': title[:500],
			   'category': category, 'detail': str(detail or '')[:4000],
			   'evidence_date': day.isoformat() if day else '',
			   'decision_id': str(decision_id or '')[:60],
			   'created_at': time.time()}
		sql = ('INSERT INTO items (id, period, title, category, detail, evidence_date, '
			   'decision_id, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)'
			   if self._pg else
			   'INSERT INTO items (id, period, title, category, detail, evidence_date, '
			   'decision_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def import_decisions(self, period: str, decisions: list[dict]) -> dict:
		period = str(period or '').strip()
		if not period:
			raise ValueError('period must be non-empty')
		existing = {str(r.get('decision_id') or '')
					for r in self._query('SELECT decision_id FROM items',
										 'SELECT decision_id FROM items')}
		added = skipped = 0
		for d in decisions or []:
			did = str(d.get('id') or '')
			if not did or did in existing:
				skipped += 1
				continue
			detail_parts = []
			if d.get('rationale'):
				detail_parts.append(f"Rationale: {d['rationale']}")
			if d.get('outcome'):
				detail_parts.append(f"Outcome: {d['outcome']}")
			if d.get('actual'):
				detail_parts.append(f"Actual: {d['actual']}")
			if d.get('expected_outcome'):
				detail_parts.append(f"Expected: {d['expected_outcome']}")
			created = d.get('created_at')
			day = ''
			try:
				day = _dt.date.fromtimestamp(float(created)).isoformat() \
					if created else ''
			except (TypeError, ValueError, OSError):
				day = ''
			self.add_item(period, str(d.get('decision') or did)[:500],
						  category='decision', detail=' | '.join(detail_parts),
						  evidence_date=day, decision_id=did)
			existing.add(did)
			added += 1
		return {'added': added, 'skipped_duplicates': skipped}

	def items(self, period: str = '', limit: int = 1000) -> list[dict]:
		rows = self._query(
			'SELECT * FROM items ORDER BY evidence_date DESC, created_at DESC',
			'SELECT * FROM items ORDER BY evidence_date DESC, created_at DESC')
		if period:
			rows = [r for r in rows if str(r.get('period') or '') == str(period)]
		return rows[:int(limit)]

	def periods(self) -> list[str]:
		rows = self._query('SELECT DISTINCT period FROM items ORDER BY period DESC',
						   'SELECT DISTINCT period FROM items ORDER BY period DESC')
		return [str(r['period']) for r in rows]

	def pack(self, period: str) -> dict:
		rows = [r for r in self.items(period, limit=10000)]
		by_cat: dict[str, list[dict]] = {}
		for r in rows:
			by_cat.setdefault(str(r.get('category') or 'other'), []).append(r)
		lines = [f'# Review evidence pack — {period}', '',
				 f'{len(rows)} item(s) recorded.']
		for cat in CATEGORIES:
			items = by_cat.get(cat) or []
			if not items:
				continue
			lines.append('')
			lines.append(f'## {cat.title()} ({len(items)})')
			for it in items:
				when = f" ({it['evidence_date']})" if it.get('evidence_date') else ''
				lines.append(f"- {it['title']}{when}")
				if it.get('detail'):
					lines.append(f"  {str(it['detail'])[:300]}")
		return {'period': period, 'item_count': len(rows),
				'by_category': {k: len(v) for k, v in by_cat.items()},
				'items': rows, 'pack_text': '\n'.join(lines)}
