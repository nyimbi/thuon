# core/ontology.py
"""Ontology services over the KB: typed relations between entities,
conflict detection, and knowledge packs.

The KB is the system of record (notebooks are analysis views over
selected sources); the ontology sits under the KB, not inside a
notebook. Relation extraction is deterministic: verb-phrase patterns
between entity mentions in a sentence (works_at, located_in,
acquired, founded_by, ceo_of, lives_in, owns, partner_of) plus
is-a classification for capitalised subjects. Conflicts are surfaced
(same subject+predicate, different objects), never auto-resolved.
Design adapted from PersonalOS knowledge/ontology services.
"""

from __future__ import annotations

import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.entities import extract_entities

_LOCK = threading.RLock()

_PREDICATE_PATTERNS: list[tuple[str, re.Pattern]] = [
    ('ceo_of', re.compile(r'\bis (?:the )?ceo of\b', re.I)),
    ('works_at', re.compile(r'\b(?:works? (?:at|for)|employed (?:at|by)|joined)\b', re.I)),
    ('located_in', re.compile(r'\b(?:based in|located in|headquartered in|situated in)\b', re.I)),
    ('lives_in', re.compile(r'\b(?:lives? in|resides? in)\b', re.I)),
    ('founded_by', re.compile(r'\bfounded by\b', re.I)),
    ('acquired', re.compile(r'\b(?:acquired|bought|purchased|took over)\b', re.I)),
    ('owns', re.compile(r'\b(?:owns?|owned by)\b', re.I)),
    ('partner_of', re.compile(r'\bpartner(?:ed|s)? (?:with|of)\b', re.I)),
    ('subsidiary_of', re.compile(r'\bsubsidiary of\b', re.I)),
]
_IS_A = re.compile(r'^(.+?)\s+(?:is|was|are|were)\s+(?:a|an|the)\s+([A-Za-z][\w\- ]{1,48}?)(?:[.!?]|$)')


def _sentences(text: str) -> list[str]:
	return [s.strip() for s in re.split(r'(?<=[.!?])\s+', str(text or '')) if s.strip()]


def _find_spans(sentence: str, names: list[str]) -> list[tuple[int, int, str]]:
	spans: list[tuple[int, int, str]] = []
	for name in names:
		idx = sentence.find(name)
		while idx >= 0:
			spans.append((idx, idx + len(name), name))
			idx = sentence.find(name, idx + len(name))
	spans.sort()
	# drop overlaps (keep earliest/longest at same start)
	out: list[tuple[int, int, str]] = []
	for s in spans:
		if out and s[0] < out[-1][1]:
			continue
		out.append(s)
	return out


def extract_relations(text: str) -> list[dict]:
	"""Extract typed relations from one text blob (deterministic)."""
	relations: list[dict] = []
	seen: set[tuple[str, str, str]] = set()

	def offer(subject: str, predicate: str, obj: str, confidence: float) -> None:
		subject = re.sub(r'\s+', ' ', subject).strip(' .,;:()"')
		obj = re.sub(r'\s+', ' ', obj).strip(' .,;:()"')
		if not subject or not obj or subject.lower() == obj.lower():
			return
		key = (subject.lower(), predicate, obj.lower())
		if key in seen:
			return
		seen.add(key)
		relations.append({'subject': subject, 'predicate': predicate, 'object': obj,
						  'confidence': confidence})

	# Entity names from the FULL text (per-sentence extraction would
	# drop sentence-initial names, which is exactly where subjects sit).
	global_names = [e['name'] for e in extract_entities(text)]
	for sentence in _sentences(text):
		# is-a classification: "X is a Y" (Y may be a lowercase concept)
		m = _IS_A.match(sentence)
		if m and not re.search(r'\bceo of\b', sentence, re.I):
			subj = m.group(1).strip()
			# subject must be capitalised (a named entity), not a pronoun fragment
			if subj[:1].isupper() and len(subj.split()) <= 6:
				offer(subj, 'is_a', m.group(2).strip(), 0.8)
		names = [n for n in global_names if n in sentence]
		if len(names) < 2:
			continue
		spans = _find_spans(sentence, names)
		# All ordered pairs, not just adjacent: role words between two
		# entities ("Ada is the CEO of Acme") must not shadow the pair.
		for i in range(len(spans)):
			_s1, e1, name1 = spans[i]
			for _s2, _e2, name2 in spans[i + 1:]:
				between = sentence[e1:_s2].lower()
				for predicate, pat in _PREDICATE_PATTERNS:
					if pat.search(between):
						if predicate == 'owns' and 'owned by' in between:
							offer(name2, predicate, name1, 0.7)
						elif predicate == 'ceo_of':
							offer(name1, predicate, name2, 0.8)
						else:
							offer(name1, predicate, name2, 0.7)
						break
	return relations


class OntologyStore:
	"""Relations/packs store. Dual-backend: embedded PG by default in
	production (no explicit path, PG available, no data-dir env
	override); SQLite for explicit paths. Legacy ontology.db imported
	once on first PG start while the PG relations table is empty."""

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

			db_path = writable_data_dir() / 'ontology.db'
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
					CREATE TABLE IF NOT EXISTS relations (
						id TEXT PRIMARY KEY, subject_key TEXT NOT NULL, subject_name TEXT NOT NULL,
						predicate TEXT NOT NULL, object_key TEXT NOT NULL, object_name TEXT NOT NULL,
						chunk_id TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
						evidence TEXT NOT NULL DEFAULT '', confidence REAL NOT NULL DEFAULT 0.7,
						certified INTEGER NOT NULL DEFAULT 0, certified_at REAL,
						created_at REAL NOT NULL
					);
					CREATE INDEX IF NOT EXISTS idx_rel_subject ON relations(subject_key, predicate);
					CREATE INDEX IF NOT EXISTS idx_rel_object ON relations(object_key);
					CREATE TABLE IF NOT EXISTS packs (
						name TEXT PRIMARY KEY, entity_names TEXT NOT NULL DEFAULT '[]',
						types TEXT NOT NULL DEFAULT '[]', created_at REAL NOT NULL
					);
					"""
				)
				rel_cols = {r[1] for r in conn.execute('PRAGMA table_info(relations)').fetchall()}
				if 'certified' not in rel_cols:
					conn.execute('ALTER TABLE relations ADD COLUMN certified INTEGER NOT NULL DEFAULT 0')
				if 'certified_at' not in rel_cols:
					conn.execute('ALTER TABLE relations ADD COLUMN certified_at REAL')

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('OntologyStore: PG mode without uri/runtime')
		return psycopg.connect(uri)

	def _init_pg_schema(self) -> None:
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(
				'CREATE TABLE IF NOT EXISTS relations (id TEXT PRIMARY KEY, '
				'subject_key TEXT NOT NULL, subject_name TEXT NOT NULL, predicate TEXT NOT NULL, '
				'object_key TEXT NOT NULL, object_name TEXT NOT NULL, '
				'chunk_id TEXT NOT NULL DEFAULT \'\', source TEXT NOT NULL DEFAULT \'\', '
				'evidence TEXT NOT NULL DEFAULT \'\', confidence DOUBLE PRECISION NOT NULL DEFAULT 0.7, '
				'certified BOOLEAN NOT NULL DEFAULT FALSE, certified_at DOUBLE PRECISION, '
				'created_at DOUBLE PRECISION NOT NULL)')
			cur.execute('ALTER TABLE relations ADD COLUMN IF NOT EXISTS certified BOOLEAN NOT NULL DEFAULT FALSE')
			cur.execute('ALTER TABLE relations ADD COLUMN IF NOT EXISTS certified_at DOUBLE PRECISION')
			cur.execute('CREATE INDEX IF NOT EXISTS idx_rel_subject ON relations(subject_key, predicate)')
			cur.execute('CREATE INDEX IF NOT EXISTS idx_rel_object ON relations(object_key)')
			cur.execute(
				'CREATE TABLE IF NOT EXISTS packs (name TEXT PRIMARY KEY, '
				'entity_names TEXT NOT NULL DEFAULT \'[]\', types TEXT NOT NULL DEFAULT \'[]\', '
				'created_at DOUBLE PRECISION NOT NULL)')
			conn.commit()

	def _import_legacy_sqlite(self) -> int:
		if not self.db_path.exists():
			return 0
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute('SELECT COUNT(*) FROM relations')
			row = cur.fetchone()
			if row and int(row[0]) > 0:
				return 0
		sconn = sqlite3.connect(str(self.db_path))
		sconn.row_factory = sqlite3.Row
		total = 0
		try:
			with self._pg_connect() as conn, conn.cursor() as cur:
				for table in ('relations', 'packs'):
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

			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(cast(Any, pg_sql), params)
				affected = cur.rowcount
				conn.commit()
			return affected
		with _LOCK, self._connect() as conn:
			cur = conn.execute(sqlite_sql, params)
			return cur.rowcount

	def rebuild(self, chunks: list[dict]) -> dict:
		now = time.time()
		rows: list[tuple] = []
		seen: set[tuple[str, str, str, str]] = set()
		for c in chunks:
			text = str(c.get('text') or '')
			for rel in extract_relations(text):
				key = (rel['subject'].lower(), rel['predicate'], rel['object'].lower(),
					   str(c.get('id') or ''))
				if key in seen:
					continue
				seen.add(key)
				rows.append((uuid.uuid4().hex[:12], rel['subject'].lower(), rel['subject'],
							 rel['predicate'], rel['object'].lower(), rel['object'],
							 str(c.get('id') or ''), str(c.get('source') or ''),
							 text[:300], float(rel['confidence']), now))
		# Preserve user certifications across rebuilds: capture certified
		# triples first, re-apply after the rewrite.
		certified_before = {
			(str(r['subject_key']), str(r['predicate']), str(r['object_key']))
			for r in self._query(
				'SELECT subject_key, predicate, object_key FROM relations WHERE certified',
				'SELECT subject_key, predicate, object_key FROM relations WHERE certified')
		}
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('DELETE FROM relations')
				cur.executemany(
					'INSERT INTO relations (id, subject_key, subject_name, predicate, object_key, '
					'object_name, chunk_id, source, evidence, confidence, created_at) '
					'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)', rows)
				for sk, pred, ok in certified_before:
					cur.execute(
						'UPDATE relations SET certified = TRUE, certified_at = %s '
						'WHERE subject_key = %s AND predicate = %s AND object_key = %s',
						(now, sk, pred, ok))
				conn.commit()
		else:
			with _LOCK, self._connect() as conn:
				conn.execute('DELETE FROM relations')
				conn.executemany(
					'INSERT INTO relations (id, subject_key, subject_name, predicate, object_key, '
					'object_name, chunk_id, source, evidence, confidence, created_at) '
					'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', rows)
				for sk, pred, ok in certified_before:
					conn.execute(
						'UPDATE relations SET certified = 1, certified_at = ? '
						'WHERE subject_key = ? AND predicate = ? AND object_key = ?',
						(now, sk, pred, ok))
		return {'relations': len(rows), 'chunks_scanned': len(chunks)}

	def certify_relation(self, subject: str, predicate: str, obj: str,
						 certified: bool = True) -> int:
		"""Mark matching relations user-certified (or clear the flag).
		Returns rows updated. Certified relations are the trusted
		substrate for context assembly; uncertified stay surfaced-only."""
		flag: object = certified if self._pg else (1 if certified else 0)
		with _LOCK:
			return self._modify(
				'UPDATE relations SET certified = ?, certified_at = ? '
				'WHERE lower(subject_name) = lower(?) AND predicate = ? AND lower(object_name) = lower(?)',
				'UPDATE relations SET certified = %s, certified_at = %s '
				'WHERE lower(subject_name) = lower(%s) AND predicate = %s AND lower(object_name) = lower(%s)',
				(flag, time.time() if certified else None,
				 str(subject or ''), str(predicate or ''), str(obj or '')))

	def certified_relations_for(self, name: str, limit: int = 20) -> list[dict]:
		key = str(name or '').strip().lower()
		return self._query(
			'SELECT * FROM relations WHERE certified AND (subject_key = ? OR object_key = ?) '
			'ORDER BY predicate, subject_name LIMIT ?',
			'SELECT * FROM relations WHERE certified AND (subject_key = %s OR object_key = %s) '
			'ORDER BY predicate, subject_name LIMIT %s',
			(key, key, int(limit)))

	def relations_for(self, name: str, limit: int = 50) -> list[dict]:
		key = str(name or '').strip().lower()
		return self._query(
			'SELECT * FROM relations WHERE subject_key = ? OR object_key = ? '
			'ORDER BY predicate, subject_name LIMIT ?',
			'SELECT * FROM relations WHERE subject_key = %s OR object_key = %s '
			'ORDER BY predicate, subject_name LIMIT %s',
			(key, key, int(limit)))

	def conflicts(self, limit: int = 50) -> list[dict]:
		"""Same subject+predicate pointing at different objects."""
		groups = self._query(
			'SELECT subject_key, subject_name, predicate, COUNT(DISTINCT object_key) AS n '
			'FROM relations GROUP BY subject_key, predicate HAVING n > 1 '
			'ORDER BY subject_name LIMIT ?',
			'SELECT subject_key, subject_name, predicate, COUNT(DISTINCT object_key) AS n '
			'FROM relations GROUP BY subject_key, subject_name, predicate '
			'HAVING COUNT(DISTINCT object_key) > 1 '
			'ORDER BY subject_name LIMIT %s',
			(int(limit),))
		out: list[dict] = []
		for g in groups:
			objs = self._query(
				'SELECT DISTINCT object_name FROM relations '
				'WHERE subject_key = ? AND predicate = ? ORDER BY object_name',
				'SELECT DISTINCT object_name FROM relations '
				'WHERE subject_key = %s AND predicate = %s ORDER BY object_name',
				(str(g['subject_key']), str(g['predicate'])))
			out.append({'subject': str(g['subject_name']), 'predicate': str(g['predicate']),
						'objects': [str(o['object_name']) for o in objs]})
		return out

	def predicates(self) -> list[dict]:
		sql = ('SELECT predicate, COUNT(*) AS n FROM relations GROUP BY predicate '
			   'ORDER BY n DESC')
		return self._query(sql, sql)

	# -- packs ---------------------------------------------------------------

	def create_pack(self, name: str, entity_names: list[str] | None = None,
					types: list[str] | None = None) -> dict:
		import json as _json

		name = str(name or '').strip()
		if not name:
			raise ValueError('pack name must be non-empty')
		self._modify(
			'INSERT INTO packs (name, entity_names, types, created_at) VALUES (?, ?, ?, ?) '
			'ON CONFLICT(name) DO UPDATE SET entity_names = excluded.entity_names, types = excluded.types',
			'INSERT INTO packs (name, entity_names, types, created_at) VALUES (%s, %s, %s, %s) '
			'ON CONFLICT (name) DO UPDATE SET entity_names = EXCLUDED.entity_names, types = EXCLUDED.types',
			(name[:200], _json.dumps([str(x) for x in (entity_names or [])]),
			 _json.dumps([str(x) for x in (types or [])]), time.time()))
		return self.get_pack(name) or {}

	def get_pack(self, name: str) -> dict | None:
		import json as _json

		out = self._query_one(
			'SELECT * FROM packs WHERE lower(name) = lower(?)',
			'SELECT * FROM packs WHERE lower(name) = lower(%s)',
			(str(name or ''),))
		if not out:
			return None
		try:
			out['entity_names'] = _json.loads(out.get('entity_names') or '[]')
			out['types'] = _json.loads(out.get('types') or '[]')
		except ValueError:
			out['entity_names'], out['types'] = [], []
		return out

	def list_packs(self) -> list[dict]:
		import json as _json

		sql = 'SELECT * FROM packs ORDER BY created_at'
		rows = self._query(sql, sql)
		for r in rows:
			try:
				r['entity_names'] = _json.loads(r.get('entity_names') or '[]')
				r['types'] = _json.loads(r.get('types') or '[]')
			except ValueError:
				r['entity_names'], r['types'] = [], []
		return rows

	def stats(self) -> dict:
		rels_row = self._query_one('SELECT COUNT(*) AS n FROM relations',
								   'SELECT COUNT(*) AS n FROM relations')
		packs_row = self._query_one('SELECT COUNT(*) AS n FROM packs',
									'SELECT COUNT(*) AS n FROM packs')
		return {'relations': int(rels_row['n']) if rels_row else 0,
				'packs': int(packs_row['n']) if packs_row else 0,
				'predicates': self.predicates()}
