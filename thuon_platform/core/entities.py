# core/entities.py
"""Entity extraction + graph store over KB chunks.

Deterministic extraction (no LLM required): capitalised multiword
names mid-sentence, acronyms, email addresses and URLs, typed by
heuristic (organisation/place/person/contact/source). Mentions are
stored per chunk; co-occurrence in a chunk defines graph edges.
Design adapted from PersonalOS knowledge/entity services — a
lightweight, honest subset (no ontology service, no LLM NER).
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, cast

_LOCK = threading.RLock()

_ORG_WORDS = ('bank', 'university', 'institute', 'labs', 'technologies', 'systems',
			  'group', 'holdings', 'airways', 'airlines', 'ministry', 'authority',
			  'commission', 'agency', 'company', 'ltd', 'inc', 'corp', 'llc')
_PLACE_WORDS = ('river', 'mount', 'lake', 'city', 'street', 'road', 'island',
				'valley', 'bridge', 'airport', 'park', 'forest', 'desert', 'beach')
_STOP_START = {'The', 'A', 'An', 'In', 'On', 'At', 'It', 'This', 'That', 'These',
			   'Those', 'He', 'She', 'They', 'We', 'Our', 'Their', 'His', 'Her',
			   'If', 'When', 'While', 'After', 'Before', 'As', 'For', 'With',
			   'From', 'To', 'But', 'And', 'Or', 'However', 'Meanwhile', 'Today'}
_CAP_SEQ = re.compile(r'\b([A-Z][a-z]+(?:\s+(?:[A-Z][a-z]+|of|the|de|van|von)){0,3})\b')
_ACRONYM = re.compile(r'\b([A-Z]{2,6})\b')
_EMAIL = re.compile(r'\b([\w.+-]+@[\w-]+\.[\w]{2,})\b')
_URL = re.compile(r'\b(https?://[^\s<>"\']+)\b')


def _entity_type(name: str, text: str) -> str:
	low = name.lower()
	if any(w in low for w in _ORG_WORDS):
		return 'organisation'
	if any(w in low for w in _PLACE_WORDS):
		return 'place'
	# person heuristic: exactly two capitalised words, no org/place markers
	parts = name.split()
	if len(parts) == 2 and all(p[:1].isupper() for p in parts):
		return 'person'
	return 'entity'


def extract_entities(text: str) -> list[dict]:
	"""Deterministic entity extraction from one chunk of text.

	Returns [{name, type}] unique per chunk (first-seen casing kept)."""
	raw = str(text or '')
	found: dict[str, dict] = {}

	def offer(name: str, etype: str) -> None:
		name = re.sub(r'\s+', ' ', name).strip(' .,;:()')
		if not name or len(name) < 2:
			return
		key = name.lower()
		if key not in found:
			found[key] = {'name': name, 'type': etype}

	for m in _EMAIL.finditer(raw):
		offer(m.group(1), 'contact')
	for m in _URL.finditer(raw):
		offer(m.group(1).rstrip(').,'), 'source')
	for m in _CAP_SEQ.finditer(raw):
		name = m.group(1).strip()
		first = name.split()[0]
		if first in _STOP_START:
			continue
		# Sentence-initial single words are usually ordinary words
		# capitalised by position — drop those unless they also occur
		# mid-sentence. Multiword capitalised sequences at sentence
		# start are almost always names ("Ada Example met ...").
		prefix = raw[max(0, m.start() - 2):m.start()]
		if m.start() == 0 or prefix.endswith('. ') or prefix.endswith('! ') or prefix.endswith('? '):
			if len(name.split()) == 1 and raw.count(name) < 2:
				continue
		if name.lower() in _STOP_START:
			continue
		offer(name, _entity_type(name, raw))
	for m in _ACRONYM.finditer(raw):
		word = m.group(1)
		if word in ('I', 'AM', 'PM', 'OK', 'MD', 'PHD', 'USA', 'UK',
					'CEO', 'CFO', 'CTO', 'COO', 'VP', 'HR', 'IT', 'PR', 'TV', 'PC'):
			continue
		offer(word, 'entity')
	return list(found.values())


def _eid(name: str) -> str:
	return hashlib.sha1(name.lower().encode()).hexdigest()[:12]


def _normalize_name(name: str) -> str:
	"""Alias key: casefolded, punctuation-as-space, collapsed whitespace."""
	import re as _re

	return _re.sub(r'\s+', ' ', _re.sub(r'[^a-z0-9]+', ' ',
										  str(name or '').casefold())).strip()


class EntityStore:
	"""Entities/mentions store. Dual-backend: embedded PG by default in
	production (no explicit path, PG available, no data-dir env
	override); SQLite for explicit paths. Legacy entities.db imported
	once on first PG start while the PG table is empty."""

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_uri = pg_uri
		self._runtime = runtime
		if pg_uri is None and runtime is None and db_path is None:
			import os as _os

			if (not _os.environ.get('THUON_DATA_DIR')
					and not _os.environ.get('THUON_CHAT_DATA_DIR')):
				from core.pg_runtime import get_pg_runtime, pg_enabled

				if pg_enabled():
					self._runtime = get_pg_runtime()
		self._pg = self._pg_uri is not None or self._runtime is not None
		self._is_default_pg = self._pg and pg_uri is None and db_path is None
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'entities.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			self._init_pg_schema()
			if self._is_default_pg:
				self._import_legacy_sqlite()
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS entities (
						id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, type TEXT NOT NULL,
						mention_count INTEGER NOT NULL DEFAULT 0,
						first_seen REAL NOT NULL, last_seen REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS mentions (
						entity_id TEXT NOT NULL, chunk_id TEXT NOT NULL, source TEXT NOT NULL,
						text_sha TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL,
						PRIMARY KEY (entity_id, chunk_id)
					);
					CREATE TABLE IF NOT EXISTS entity_aliases (
						alias_key TEXT PRIMARY KEY, canonical_id TEXT NOT NULL,
						alias_name TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL
					);
					"""
				)

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('EntityStore: PG mode without uri/runtime')
		return psycopg.connect(uri)

	def _init_pg_schema(self) -> None:
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(
				'CREATE TABLE IF NOT EXISTS entities (id TEXT PRIMARY KEY, '
				'name TEXT NOT NULL UNIQUE, type TEXT NOT NULL, '
				'mention_count INTEGER NOT NULL DEFAULT 0, '
				'first_seen DOUBLE PRECISION NOT NULL, last_seen DOUBLE PRECISION NOT NULL)')
			cur.execute(
				'CREATE TABLE IF NOT EXISTS mentions (entity_id TEXT NOT NULL, '
				'chunk_id TEXT NOT NULL, source TEXT NOT NULL, '
				'text_sha TEXT NOT NULL DEFAULT \'\', created_at DOUBLE PRECISION NOT NULL, '
				'PRIMARY KEY (entity_id, chunk_id))')
			cur.execute(
				'CREATE TABLE IF NOT EXISTS entity_aliases (alias_key TEXT PRIMARY KEY, '
				'canonical_id TEXT NOT NULL, alias_name TEXT NOT NULL DEFAULT \'\', '
				"reason TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
			conn.commit()

	def _import_legacy_sqlite(self) -> int:
		if not self.db_path.exists():
			return 0
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute('SELECT COUNT(*) FROM entities')
			row = cur.fetchone()
			if row and int(row[0]) > 0:
				return 0
		sconn = sqlite3.connect(str(self.db_path))
		sconn.row_factory = sqlite3.Row
		total = 0
		try:
			with self._pg_connect() as conn, conn.cursor() as cur:
				for table in ('entities', 'mentions'):
					try:
						rows = [dict(r) for r in sconn.execute(f'SELECT * FROM {table}').fetchall()]
					except sqlite3.Error:
						continue
					for d in rows:
						from typing import Any, cast

						cols = list(d.keys())
						ph = ', '.join(['%s'] * len(cols))
						cur.execute(
							cast(Any, f'INSERT INTO {table} ({", ".join(cols)}) VALUES ({ph}) '
							'ON CONFLICT DO NOTHING'),
							tuple(d[c] for c in cols))
						total += 1
				conn.commit()
		finally:
			sconn.close()
		return total

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	def _query(self, sqlite_sql: str, pg_sql: str, params=()) -> list[dict]:
		if self._pg:
			from typing import Any, cast

			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				cur.execute(cast(Any, pg_sql), params)
				return [dict(r) for r in cur.fetchall()]
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(sqlite_sql, params).fetchall()]

	def _query_one(self, sqlite_sql: str, pg_sql: str, params=()) -> dict | None:
		rows = self._query(sqlite_sql, pg_sql, params)
		return rows[0] if rows else None

	def _modify(self, sqlite_sql: str, pg_sql: str, params=()) -> int:
		if self._pg:
			from typing import Any, cast

			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(cast(Any, pg_sql), params)
				affected = cur.rowcount
				conn.commit()
			return affected
		with _LOCK, self._connect() as conn:
			cur = conn.execute(sqlite_sql, params)
			return cur.rowcount

	def rebuild(self, chunks: list[dict]) -> dict:
		"""Rebuild entities+mentions from scratch over chunk dicts."""
		now = time.time()
		entities: dict[str, dict] = {}
		mention_rows: list[tuple] = []
		for c in chunks:
			for ent in extract_entities(str(c.get('text') or '')):
				eid = _eid(ent['name'])
				rec = entities.setdefault(eid, {**ent, 'id': eid, 'count': 0,
												'first': now, 'last': now})
				rec['count'] += 1
				mention_rows.append((eid, str(c.get('id') or ''), str(c.get('source') or ''),
									 str(c.get('text_sha') or ''), now))
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('DELETE FROM mentions')
				cur.execute('DELETE FROM entities')
				cur.executemany(
					'INSERT INTO entities (id, name, type, mention_count, first_seen, last_seen) '
					'VALUES (%s, %s, %s, %s, %s, %s)',
					[(e['id'], e['name'], e['type'], e['count'], e['first'], e['last'])
					 for e in entities.values()])
				cur.executemany(
					'INSERT INTO mentions (entity_id, chunk_id, source, text_sha, created_at) '
					'VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING', mention_rows)
				conn.commit()
		else:
			with _LOCK, self._connect() as conn:
				conn.execute('DELETE FROM mentions')
				conn.execute('DELETE FROM entities')
				conn.executemany(
					'INSERT INTO entities (id, name, type, mention_count, first_seen, last_seen) '
					'VALUES (?, ?, ?, ?, ?, ?)',
					[(e['id'], e['name'], e['type'], e['count'], e['first'], e['last'])
					 for e in entities.values()])
				conn.executemany(
					'INSERT OR IGNORE INTO mentions (entity_id, chunk_id, source, text_sha, created_at) '
					'VALUES (?, ?, ?, ?, ?)', mention_rows)
		return {'entities': len(entities), 'mentions': len(mention_rows)}

	def get(self, name: str) -> dict | None:
		out = self._query_one(
			'SELECT * FROM entities WHERE lower(name) = lower(?)',
			'SELECT * FROM entities WHERE lower(name) = lower(%s)',
			(str(name or ''),))
		if out is None:
			out = self._query_one(
				'SELECT * FROM entities WHERE id = ?', 'SELECT * FROM entities WHERE id = %s',
				(str(name or ''),))
		if out is None:
			# Alias resolution: merged names resolve to the canonical entity.
			alias = self._query_one(
				'SELECT canonical_id FROM entity_aliases WHERE alias_key = ?',
				'SELECT canonical_id FROM entity_aliases WHERE alias_key = %s',
				(_normalize_name(name),))
			if alias is not None:
				out = self._query_one(
					'SELECT * FROM entities WHERE id = ?', 'SELECT * FROM entities WHERE id = %s',
					(str(alias['canonical_id']),))
		if out is None:
			return None
		out['mentions'] = self._query(
			'SELECT * FROM mentions WHERE entity_id = ? ORDER BY created_at DESC LIMIT 50',
			'SELECT * FROM mentions WHERE entity_id = %s ORDER BY created_at DESC LIMIT 50',
			(out['id'],))
		return out

	def list_entities(self, type_: str = '', limit: int = 100) -> list[dict]:
		ph = '%s' if self._pg else '?'
		sql = 'SELECT * FROM entities'
		params: list = []
		if type_:
			sql += f' WHERE type = {ph}'
			params.append(str(type_))
		sql += f' ORDER BY mention_count DESC, name LIMIT {ph}'
		params.append(int(limit))
		return self._query(sql, sql, params)

	def related(self, name: str, limit: int = 20) -> list[dict]:
		"""Entities co-occurring in the same chunks, ranked by overlap."""
		ent = self._query_one(
			'SELECT id FROM entities WHERE lower(name) = lower(?)',
			'SELECT id FROM entities WHERE lower(name) = lower(%s)',
			(str(name or ''),))
		if ent is None:
			return []
		return self._query(
			'SELECT e2.id, e2.name, e2.type, e2.mention_count, COUNT(*) AS shared '
			'FROM mentions m1 '
			'JOIN mentions m2 ON m2.chunk_id = m1.chunk_id AND m2.entity_id != m1.entity_id '
			'JOIN entities e2 ON e2.id = m2.entity_id '
			'WHERE m1.entity_id = ? GROUP BY e2.id ORDER BY shared DESC, e2.name LIMIT ?',
			'SELECT e2.id, e2.name, e2.type, e2.mention_count, COUNT(*) AS shared '
			'FROM mentions m1 '
			'JOIN mentions m2 ON m2.chunk_id = m1.chunk_id AND m2.entity_id != m1.entity_id '
			'JOIN entities e2 ON e2.id = m2.entity_id '
			'WHERE m1.entity_id = %s GROUP BY e2.id, e2.name, e2.type, e2.mention_count '
			'ORDER BY shared DESC, e2.name LIMIT %s',
			(str(ent['id']), int(limit)))

	def stats(self) -> dict:
		ent = self._query_one('SELECT COUNT(*) AS n FROM entities', 'SELECT COUNT(*) AS n FROM entities')
		men = self._query_one('SELECT COUNT(*) AS n FROM mentions', 'SELECT COUNT(*) AS n FROM mentions')
		type_rows = self._query(
			'SELECT type, COUNT(*) AS n FROM entities GROUP BY type',
			'SELECT type, COUNT(*) AS n FROM entities GROUP BY type')
		types = {str(r['type']): int(r['n']) for r in type_rows}
		alias_row = self._query_one('SELECT COUNT(*) AS n FROM entity_aliases',
									'SELECT COUNT(*) AS n FROM entity_aliases')
		return {'entities': int(ent['n']) if ent else 0, 'mentions': int(men['n']) if men else 0,
				'by_type': types, 'aliases': int(alias_row['n']) if alias_row else 0}

	# ── entity resolution (aliases + merges) ────────────────────────────────

	def _resolve_entity_id(self, ref: str) -> str | None:
		"""Entity id for a name/id/alias reference, or None."""
		got = self.get(ref)
		return str(got['id']) if got else None

	def suggested_merges(self, people_store=None, limit: int = 20,
						 similarity: float = 0.88) -> list[dict]:
		"""Deterministic merge candidates ranked by signal strength.

		Signals: shared email/phone via PeopleStore (strongest),
		normalized-name collisions, then name similarity within
		first-token blocks. Already-merged pairs are excluded."""
		entities = self.list_entities(limit=100000)
		by_id = {str(e['id']): e for e in entities}
		scores: dict[tuple[str, str], dict[str, Any]] = {}

		def offer(a: str, b: str, score: float, reason: str) -> None:
			if a == b or a not in by_id or b not in by_id:
				return
			key: tuple[str, str] = (a, b) if a < b else (b, a)
			cur = scores.setdefault(key, cast(dict[str, Any], {'score': 0.0, 'reasons': []}))
			cur['score'] += score
			if reason not in cur['reasons']:
				cur['reasons'].append(reason)

		# 1) normalized-name collisions (case/punctuation variants)
		groups: dict[str, list[dict]] = {}
		for e in entities:
			groups.setdefault(_normalize_name(e['name']), []).append(e)
		for _key, members in groups.items():
			for i in range(len(members)):
				for j in range(i + 1, len(members)):
					offer(str(members[i]['id']), str(members[j]['id']), 3.0,
						  'normalized-name match')

		# 2) name similarity within first-token blocks (bounded pairwise)
		import difflib

		blocks: dict[str, list[dict]] = {}
		for e in entities:
			toks = _normalize_name(e['name']).split()
			if toks:
				blocks.setdefault(toks[0], []).append(e)
		for members in blocks.values():
			if len(members) > 200:
				continue
			for i in range(len(members)):
				for j in range(i + 1, len(members)):
					a, b = members[i], members[j]
					if str(a.get('type') or '') != str(b.get('type') or ''):
						continue
					ratio = difflib.SequenceMatcher(
						None, _normalize_name(a['name']), _normalize_name(b['name'])).ratio()
					if ratio >= similarity:
						offer(str(a['id']), str(b['id']), round(2.0 * ratio, 2),
							  f'name similarity {ratio:.2f}')

		# 3) shared email/phone via PeopleStore (name-matched people)
		try:
			store = people_store
			if store is None:
				from core.people import PeopleStore

				store = PeopleStore()
			people = store.list_people()
		except Exception:
			people = []
		by_contact: dict[str, list[str]] = {}
		for person in people:
			name = str(person.get('name') or '')
			ent = self.get(name) if name else None
			if ent is None:
				continue
			for field in ('email', 'phone'):
				value = str(person.get(field) or '').strip().lower()
				if value:
					by_contact.setdefault(f'{field}:{value}', []).append(str(ent['id']))
		for key, ids in by_contact.items():
			uniq = sorted(set(ids))
			for i in range(len(uniq)):
				for j in range(i + 1, len(uniq)):
					offer(uniq[i], uniq[j], 5.0, f'shared {key}')

		out = []
		for (a, b), info in scores.items():
			ea, eb = by_id[a], by_id[b]
			out.append({'a_id': a, 'a_name': ea['name'], 'a_type': ea.get('type', ''),
						'b_id': b, 'b_name': eb['name'], 'b_type': eb.get('type', ''),
						'score': round(info['score'], 2), 'reasons': info['reasons']})
		out.sort(key=lambda r: (-r['score'], r['a_name'], r['b_name']))
		return out[:max(1, int(limit or 20))]

	def merge_entity(self, canonical_ref: str, alias_ref: str,
					 reason: str = 'manual merge') -> dict:
		"""Merge *alias_ref* into *canonical_ref*: alias rows recorded,
		mentions repointed (deduped on chunk), counts recomputed."""
		canonical_id = self._resolve_entity_id(canonical_ref)
		alias_id = self._resolve_entity_id(alias_ref)
		if canonical_id is None:
			raise ValueError(f'no such entity: {canonical_ref!r}')
		if alias_id is None:
			raise ValueError(f'no such entity: {alias_ref!r}')
		if canonical_id == alias_id:
			raise ValueError('cannot merge an entity into itself')
		now = time.time()
		with _LOCK:
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute(
						'SELECT id, name FROM entities WHERE id IN (%s, %s)', (canonical_id, alias_id))
					names = {str(r[0]): str(r[1]) for r in cur.fetchall()}
					cur.execute(
						'DELETE FROM mentions WHERE entity_id = %s AND chunk_id IN '
						'(SELECT chunk_id FROM mentions WHERE entity_id = %s)',
						(alias_id, canonical_id))
					cur.execute('UPDATE mentions SET entity_id = %s WHERE entity_id = %s',
								(canonical_id, alias_id))
					cur.execute(
						'INSERT INTO entity_aliases (alias_key, canonical_id, alias_name, reason, created_at) '
						'VALUES (%s, %s, %s, %s, %s) ON CONFLICT (alias_key) DO UPDATE '
						'SET canonical_id = EXCLUDED.canonical_id, reason = EXCLUDED.reason',
						(_normalize_name(names.get(alias_id, '')), canonical_id,
						 names.get(alias_id, ''), str(reason or 'manual merge')[:300], now))
					cur.execute(
						'UPDATE entity_aliases SET canonical_id = %s WHERE canonical_id = %s',
						(canonical_id, alias_id))
					cur.execute(
						'SELECT COUNT(*), MIN(created_at), MAX(created_at) FROM mentions WHERE entity_id = %s',
						(canonical_id,))
					agg_row = cur.fetchone()
					cnt, first_seen, last_seen = agg_row if agg_row else (0, now, now)
					cur.execute(
						'UPDATE entities SET mention_count = %s, first_seen = LEAST(first_seen, %s), '
						'last_seen = GREATEST(last_seen, %s) WHERE id = %s',
						(int(cnt or 0), float(first_seen or now), float(last_seen or now), canonical_id))
					cur.execute('DELETE FROM entities WHERE id = %s', (alias_id,))
					conn.commit()
			else:
				with self._connect() as conn:
					row = conn.execute(
						'SELECT name FROM entities WHERE id = ?', (alias_id,)).fetchone()
					alias_name = str(row['name']) if row else ''
					conn.execute(
						'DELETE FROM mentions WHERE entity_id = ? AND chunk_id IN '
						'(SELECT chunk_id FROM mentions WHERE entity_id = ?)',
						(alias_id, canonical_id))
					conn.execute('UPDATE mentions SET entity_id = ? WHERE entity_id = ?',
								(canonical_id, alias_id))
					conn.execute(
						'INSERT INTO entity_aliases (alias_key, canonical_id, alias_name, reason, created_at) '
						'VALUES (?, ?, ?, ?, ?) ON CONFLICT(alias_key) DO UPDATE SET '
						'canonical_id = excluded.canonical_id, reason = excluded.reason',
						(_normalize_name(alias_name), canonical_id, alias_name,
						 str(reason or 'manual merge')[:300], now))
					conn.execute(
						'UPDATE entity_aliases SET canonical_id = ? WHERE canonical_id = ?',
						(canonical_id, alias_id))
					agg = conn.execute(
						'SELECT COUNT(*), MIN(created_at), MAX(created_at) FROM mentions WHERE entity_id = ?',
						(canonical_id,)).fetchone()
					conn.execute(
						'UPDATE entities SET mention_count = ?, '
						'first_seen = MIN(first_seen, ?), last_seen = MAX(last_seen, ?) WHERE id = ?',
						(int(agg[0] or 0), float(agg[1] or now), float(agg[2] or now), canonical_id))
					conn.execute('DELETE FROM entities WHERE id = ?', (alias_id,))
		result = self.get(canonical_id)
		assert result is not None
		return result

	def list_aliases(self, canonical_ref: str) -> list[dict]:
		canonical_id = self._resolve_entity_id(canonical_ref)
		if canonical_id is None:
			return []
		return self._query(
			'SELECT * FROM entity_aliases WHERE canonical_id = ? ORDER BY created_at',
			'SELECT * FROM entity_aliases WHERE canonical_id = %s ORDER BY created_at',
			(canonical_id,))
