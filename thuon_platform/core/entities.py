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


class EntityStore:
	def __init__(self, db_path: Path | str | None = None):
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'entities.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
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
				"""
			)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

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
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM entities WHERE lower(name) = lower(?)',
							   (str(name or ''),)).fetchone()
			if row is None:
				# try id lookup
				row = conn.execute('SELECT * FROM entities WHERE id = ?', (str(name or ''),)).fetchone()
			if row is None:
				return None
			out = dict(row)
			out['mentions'] = [dict(r) for r in conn.execute(
				'SELECT * FROM mentions WHERE entity_id = ? ORDER BY created_at DESC LIMIT 50',
				(out['id'],)).fetchall()]
		return out

	def list_entities(self, type_: str = '', limit: int = 100) -> list[dict]:
		sql = 'SELECT * FROM entities'
		params: list = []
		if type_:
			sql += ' WHERE type = ?'
			params.append(str(type_))
		sql += ' ORDER BY mention_count DESC, name LIMIT ?'
		params.append(int(limit))
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(sql, params).fetchall()]

	def related(self, name: str, limit: int = 20) -> list[dict]:
		"""Entities co-occurring in the same chunks, ranked by overlap."""
		with self._connect() as conn:
			ent = conn.execute('SELECT id FROM entities WHERE lower(name) = lower(?)',
							   (str(name or ''),)).fetchone()
			if ent is None:
				return []
			rows = conn.execute(
				'SELECT e2.id, e2.name, e2.type, e2.mention_count, COUNT(*) AS shared '
				'FROM mentions m1 '
				'JOIN mentions m2 ON m2.chunk_id = m1.chunk_id AND m2.entity_id != m1.entity_id '
				'JOIN entities e2 ON e2.id = m2.entity_id '
				'WHERE m1.entity_id = ? GROUP BY e2.id ORDER BY shared DESC, e2.name LIMIT ?',
				(str(ent['id']), int(limit))).fetchall()
		return [dict(r) for r in rows]

	def stats(self) -> dict:
		with self._connect() as conn:
			ent = conn.execute('SELECT COUNT(*) AS n FROM entities').fetchone()['n']
			men = conn.execute('SELECT COUNT(*) AS n FROM mentions').fetchone()['n']
			types = {str(r['type']): int(r['n']) for r in conn.execute(
				'SELECT type, COUNT(*) AS n FROM entities GROUP BY type').fetchall()}
		return {'entities': int(ent), 'mentions': int(men), 'by_type': types}
