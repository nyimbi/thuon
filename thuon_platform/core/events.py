# core/events.py
"""Deterministic event extraction over KB chunks + invoice<->ledger links.

Layer 3 of docs/plans/kb-structure-semantica-autoontology.md: chunks
answer "what does this text say", events answer "what happened, when,
for how much, with whom". Extraction is pattern-based (no LLM):
invoice numbers + amounts, payment verbs + amounts, deadline dates.
Invoices are then joined to finance_ledger transactions by amount +
date window + counterparty overlap — the canonical punter question
"the invoice in my email — did I pay it?".

Dual-backend store: embedded PG (events schema) by default in
production, SQLite for explicit paths (tests).
"""

from __future__ import annotations

import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.entities import extract_entities
from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()

_AMOUNT_RE = re.compile(
	r'(?:KES|KSh|USD|EUR|GBP|\$|€|£)\s*([\d]{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+\.\d{2}|\d+)'
	r'|([\d]{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+\.\d{2}|\d+)\s*(?:KES|KSh|USD|EUR|GBP|shillings?)',
	re.I)
_CURRENCY_RE = re.compile(r'KES|KSh|USD|EUR|GBP|\$|€|£', re.I)
_INVOICE_RE = re.compile(r'invoice\s*(?:no\.?|number|#)?\s*([A-Za-z0-9][A-Za-z0-9\-/]{2,})', re.I)
_PAYMENT_RE = re.compile(r'\b(paid|payment received|received payment|payment of|paid by)\b', re.I)
_DEADLINE_RE = re.compile(
	r'\b(?:due(?: date)?|deadline|pay by|valid until)\s*:?\s*'
	r'(\d{4}-\d{2}-\d{2}'
	r'|\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}'
	r'|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4})',
	re.I)
_DATE_RE = re.compile(r'\b(\d{4}-\d{2}-\d{2})\b')
_MONTHS = {m: i + 1 for i, m in enumerate(
	('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'))}


def _sentences(text: str) -> list[str]:
	return [s.strip() for s in re.split(r'(?<=[.!?])\s+', str(text or '')) if s.strip()]


def _parse_date(value: str) -> str:
	text = str(value or '').strip()
	m = re.match(r'^(\d{4})-(\d{2})-(\d{2})$', text)
	if m:
		return text
	m = re.match(r'^(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3})[a-z]*\s+(\d{4})$', text)
	if m:
		month = _MONTHS.get(m.group(2).lower()[:3])
		if month:
			return f'{int(m.group(3)):04d}-{month:02d}-{int(m.group(1)):02d}'
	m = re.match(r'^([A-Za-z]{3})[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})$', text)
	if m:
		month = _MONTHS.get(m.group(1).lower()[:3])
		if month:
			return f'{int(m.group(3)):04d}-{month:02d}-{int(m.group(2)):02d}'
	return ''


def _amounts(sentence: str) -> list[tuple[float, str]]:
	out: list[tuple[float, str]] = []
	for m in _AMOUNT_RE.finditer(sentence):
		raw = m.group(1) or m.group(2) or ''
		currency_m = _CURRENCY_RE.search(sentence[max(0, m.start() - 12):m.end() + 12])
		currency = (currency_m.group(0).upper() if currency_m else '')
		if currency == 'KSH':
			currency = 'KES'
		if currency == '$':
			currency = 'USD'
		try:
			out.append((round(float(raw.replace(',', '')), 2), currency))
		except ValueError:
			continue
	return out


def _counterparty(sentence: str) -> str:
	ents = extract_entities(sentence)
	for wanted in ('organisation', 'person', 'contact'):
		for e in ents:
			if e.get('type') == wanted and e.get('name'):
				return str(e['name'])
	return str(ents[0]['name']) if ents else ''


def extract_events(text: str, chunk_id: str = '', source: str = '',
				   default_date: str = '') -> list[dict]:
	"""Deterministic events from one text blob (invoice/payment/deadline)."""
	events: list[dict] = []
	seen: set[tuple[str, float, str]] = set()
	for sentence in _sentences(text):
		amounts = _amounts(sentence)
		date_m = _DATE_RE.search(sentence)
		sentence_date = date_m.group(1) if date_m else (default_date or '')
		invoice_m = _INVOICE_RE.search(sentence)
		if invoice_m and amounts:
			amount, currency = amounts[0]
			key = ('invoice_issued', amount, invoice_m.group(1))
			if key not in seen:
				seen.add(key)
				events.append({
					'event_type': 'invoice_issued', 'amount': amount,
					'currency': currency, 'counterparty': _counterparty(sentence),
					'event_date': sentence_date, 'reference': invoice_m.group(1),
					'chunk_id': chunk_id, 'source': source,
					'evidence': sentence[:300]})
		if _PAYMENT_RE.search(sentence) and amounts:
			amount, currency = amounts[0]
			key = ('payment', amount, sentence_date)
			if key not in seen:
				seen.add(key)
				events.append({
					'event_type': 'payment', 'amount': amount,
					'currency': currency, 'counterparty': _counterparty(sentence),
					'event_date': sentence_date, 'reference': '',
					'chunk_id': chunk_id, 'source': source,
					'evidence': sentence[:300]})
		deadline_m = _DEADLINE_RE.search(sentence)
		if deadline_m:
			when = _parse_date(deadline_m.group(1))
			if when:
				key = ('deadline', 0.0, when)
				if key not in seen:
					seen.add(key)
					events.append({
						'event_type': 'deadline',
						'amount': amounts[0][0] if amounts else None,
						'currency': amounts[0][1] if amounts else '',
						'counterparty': _counterparty(sentence),
						'event_date': when, 'reference': '',
						'chunk_id': chunk_id, 'source': source,
						'evidence': sentence[:300]})
	return events


class EventsStore(PgDualMixin):
	_pg_schema = 'events'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'events.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, '
					'event_type TEXT NOT NULL, amount DOUBLE PRECISION, '
					"currency TEXT NOT NULL DEFAULT '', counterparty TEXT NOT NULL DEFAULT '', "
					"event_date TEXT NOT NULL DEFAULT '', reference TEXT NOT NULL DEFAULT '', "
					"chunk_id TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', "
					"evidence TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_events_date ON events(event_date)')
				conn.commit()
			self._import_legacy_tables(['events'], 'events', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, '
					'event_type TEXT NOT NULL, amount REAL, '
					"currency TEXT NOT NULL DEFAULT '', counterparty TEXT NOT NULL DEFAULT '', "
					"event_date TEXT NOT NULL DEFAULT '', reference TEXT NOT NULL DEFAULT '', "
					"chunk_id TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', "
					"evidence TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL)")
				conn.execute('CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type)')
				conn.execute('CREATE INDEX IF NOT EXISTS idx_events_date ON events(event_date)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def rebuild(self, chunks: list[dict]) -> dict:
		now = time.time()
		rows: list[tuple] = []
		for c in chunks:
			default_date = str(c.get('valid_from') or '')[:10]
			for ev in extract_events(str(c.get('text') or ''),
									 chunk_id=str(c.get('id') or ''),
									 source=str(c.get('source') or ''),
									 default_date=default_date):
				rows.append((uuid.uuid4().hex[:12], ev['event_type'], ev['amount'],
							 ev['currency'], ev['counterparty'], ev['event_date'],
							 ev['reference'], ev['chunk_id'], ev['source'],
							 ev['evidence'], now))
		with _LOCK:
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute('DELETE FROM events')
					cur.executemany(
						'INSERT INTO events (id, event_type, amount, currency, counterparty, '
						'event_date, reference, chunk_id, source, evidence, created_at) '
						'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)', rows)
					conn.commit()
			else:
				with self._connect() as conn:
					conn.execute('DELETE FROM events')
					conn.executemany(
						'INSERT INTO events (id, event_type, amount, currency, counterparty, '
						'event_date, reference, chunk_id, source, evidence, created_at) '
						'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', rows)
		return {'events': len(rows), 'chunks_scanned': len(chunks)}

	def list_events(self, event_type: str = '', limit: int = 100) -> list[dict]:
		ph = '%s' if self._pg else '?'
		sql = 'SELECT * FROM events'
		params: list = []
		if event_type:
			sql += f' WHERE event_type = {ph}'
			params.append(str(event_type))
		sql += f' ORDER BY event_date DESC, created_at DESC LIMIT {ph}'
		params.append(int(limit))
		return self._query(sql, sql, params)

	def stats(self) -> dict:
		sql = 'SELECT event_type, COUNT(*) AS n FROM events GROUP BY event_type'
		rows = self._query(sql, sql)
		return {'total': sum(int(r['n']) for r in rows),
				'by_type': {str(r['event_type']): int(r['n']) for r in rows}}


def _date_diff_days(a: str, b: str) -> int | None:
	import datetime as _dt

	try:
		return abs((_dt.date.fromisoformat(str(a)[:10])
					- _dt.date.fromisoformat(str(b)[:10])).days)
	except ValueError:
		return None


def link_invoices(events: list[dict], transactions: list[dict]) -> dict:
	"""Match invoice events to finance_ledger transactions.

	Score: exact amount (3), date exact (2) / within 3 days (1),
	counterparty token overlap with the transaction description (2).
	A link needs amount + (date or counterparty) evidence."""
	links: list[dict] = []
	unmatched: list[dict] = []
	invoices = [e for e in events if e.get('event_type') == 'invoice_issued']
	for ev in invoices:
		best: dict | None = None
		for tx in transactions:
			amount_match = (ev.get('amount') is not None
							and abs(float(ev['amount']) - abs(float(tx.get('amount') or 0))) < 0.015)
			if not amount_match:
				continue
			score = 3.0
			reasons = ['amount']
			diff = _date_diff_days(str(ev.get('event_date') or ''),
								   str(tx.get('tx_date') or ''))
			if diff == 0:
				score += 2.0
				reasons.append('same date')
			elif diff is not None and diff <= 3:
				score += 1.0
				reasons.append(f'date within {diff}d')
			cp_tokens = {t for t in re.findall(r'[a-z0-9]+',
											   str(ev.get('counterparty') or '').lower())
						 if len(t) > 2}
			desc_tokens = {t for t in re.findall(r'[a-z0-9]+',
												 str(tx.get('description') or '').lower())
						   if len(t) > 2}
			if cp_tokens & desc_tokens:
				score += 2.0
				reasons.append('counterparty overlap')
			if score >= 4.0 and (best is None or score > best['score']):
				best = {'event_id': ev.get('id', ''), 'reference': ev.get('reference', ''),
						'amount': ev.get('amount'), 'counterparty': ev.get('counterparty', ''),
						'transaction_id': tx.get('id', ''),
						'transaction_description': str(tx.get('description') or ''),
						'paid': float(tx.get('amount') or 0) < 0,
						'score': score, 'reasons': reasons}
		if best:
			links.append(best)
		else:
			unmatched.append(ev)
	links.sort(key=lambda r: -r['score'])
	return {'links': links, 'unmatched_invoices': unmatched,
			'paid_count': sum(1 for ln in links if ln['paid'])}
