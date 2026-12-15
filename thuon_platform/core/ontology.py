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
	def __init__(self, db_path: Path | str | None = None):
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'ontology.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		with _LOCK, self._connect() as conn:
			conn.executescript(
				"""
				CREATE TABLE IF NOT EXISTS relations (
					id TEXT PRIMARY KEY, subject_key TEXT NOT NULL, subject_name TEXT NOT NULL,
					predicate TEXT NOT NULL, object_key TEXT NOT NULL, object_name TEXT NOT NULL,
					chunk_id TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '',
					evidence TEXT NOT NULL DEFAULT '', confidence REAL NOT NULL DEFAULT 0.7,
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

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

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
		with _LOCK, self._connect() as conn:
			conn.execute('DELETE FROM relations')
			conn.executemany(
				'INSERT INTO relations (id, subject_key, subject_name, predicate, object_key, '
				'object_name, chunk_id, source, evidence, confidence, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', rows)
		return {'relations': len(rows), 'chunks_scanned': len(chunks)}

	def relations_for(self, name: str, limit: int = 50) -> list[dict]:
		key = str(name or '').strip().lower()
		with self._connect() as conn:
			rows = conn.execute(
				'SELECT * FROM relations WHERE subject_key = ? OR object_key = ? '
				'ORDER BY predicate, subject_name LIMIT ?', (key, key, int(limit))).fetchall()
		return [dict(r) for r in rows]

	def conflicts(self, limit: int = 50) -> list[dict]:
		"""Same subject+predicate pointing at different objects."""
		with self._connect() as conn:
			groups = conn.execute(
				'SELECT subject_key, subject_name, predicate, COUNT(DISTINCT object_key) AS n '
				'FROM relations GROUP BY subject_key, predicate HAVING n > 1 '
				'ORDER BY subject_name LIMIT ?', (int(limit),)).fetchall()
			out: list[dict] = []
			for g in groups:
				objs = conn.execute(
					'SELECT DISTINCT object_name FROM relations '
					'WHERE subject_key = ? AND predicate = ? ORDER BY object_name',
					(str(g['subject_key']), str(g['predicate']))).fetchall()
				out.append({'subject': str(g['subject_name']), 'predicate': str(g['predicate']),
							'objects': [str(o['object_name']) for o in objs]})
		return out

	def predicates(self) -> list[dict]:
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(
				'SELECT predicate, COUNT(*) AS n FROM relations GROUP BY predicate '
				'ORDER BY n DESC').fetchall()]

	# -- packs ---------------------------------------------------------------

	def create_pack(self, name: str, entity_names: list[str] | None = None,
					types: list[str] | None = None) -> dict:
		import json as _json

		name = str(name or '').strip()
		if not name:
			raise ValueError('pack name must be non-empty')
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO packs (name, entity_names, types, created_at) VALUES (?, ?, ?, ?) '
				'ON CONFLICT(name) DO UPDATE SET entity_names = excluded.entity_names, types = excluded.types',
				(name[:200], _json.dumps([str(x) for x in (entity_names or [])]),
				 _json.dumps([str(x) for x in (types or [])]), time.time()))
		return self.get_pack(name) or {}

	def get_pack(self, name: str) -> dict | None:
		import json as _json

		with self._connect() as conn:
			row = conn.execute('SELECT * FROM packs WHERE lower(name) = lower(?)',
							   (str(name or ''),)).fetchone()
		if not row:
			return None
		out = dict(row)
		try:
			out['entity_names'] = _json.loads(out.get('entity_names') or '[]')
			out['types'] = _json.loads(out.get('types') or '[]')
		except ValueError:
			out['entity_names'], out['types'] = [], []
		return out

	def list_packs(self) -> list[dict]:
		import json as _json

		with self._connect() as conn:
			rows = [dict(r) for r in conn.execute('SELECT * FROM packs ORDER BY created_at').fetchall()]
		for r in rows:
			try:
				r['entity_names'] = _json.loads(r.get('entity_names') or '[]')
				r['types'] = _json.loads(r.get('types') or '[]')
			except ValueError:
				r['entity_names'], r['types'] = [], []
		return rows

	def stats(self) -> dict:
		with self._connect() as conn:
			rels = conn.execute('SELECT COUNT(*) AS n FROM relations').fetchone()['n']
			packs = conn.execute('SELECT COUNT(*) AS n FROM packs').fetchone()['n']
		return {'relations': int(rels), 'packs': int(packs), 'predicates': self.predicates()}
