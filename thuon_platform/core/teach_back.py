# core/teach_back.py
"""Teach-back store + deterministic Feynman grading.

Grades a user's explanation of a topic against source material:
- coverage: fraction of source key concepts present in the
  explanation (concept = frequent content word or capitalized
  phrase in the source; simple stemming by prefix match)
- jargon: distinctive explanation words that never appear with a
  definition marker ("X is / means / refers to") nearby — the
  classic Feynman failure of hiding behind terminology
- structure: intro sentence, an example marker, a closing marker

Scores are 0..1 heuristics with the gaps listed explicitly —
never a bare number. Attempts persist so progress per topic is
visible. An LLM critique can be layered on by the cap when an
ai_engine is injected; the deterministic grade stands alone.
Dual-backend: embedded PG (teachback schema), SQLite explicit.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
_STOP = {
	'the', 'and', 'for', 'with', 'that', 'this', 'from', 'are', 'was', 'were',
	'has', 'have', 'had', 'will', 'would', 'can', 'could', 'should', 'their',
	'they', 'them', 'then', 'than', 'into', 'over', 'under', 'about', 'because',
	'when', 'which', 'while', 'what', 'your', 'you', 'our', 'its', 'it', 'is',
	'a', 'an', 'of', 'to', 'in', 'on', 'by', 'as', 'at', 'or', 'be', 'do',
	'used', 'using', 'use', 'one', 'two', 'also', 'more', 'most', 'other',
	'such', 'each', 'per', 'via', 'e', 'g',
}
_EXAMPLE_MARKERS = ('for example', 'for instance', 'such as', 'imagine', 'like when')
_CLOSE_MARKERS = ('in short', 'in summary', 'therefore', 'so ', 'overall',
				  'to summarize', 'to summarise', 'in essence', 'bottom line')
_DEF_MARKERS = (' is ', ' means ', ' refers to ', ' called ', ' known as ')


def _tokens(text: str) -> list[str]:
	return re.findall(r"[a-z][a-z\-']+", str(text or '').lower())


def key_concepts(source: str, max_concepts: int = 14) -> list[str]:
	"""Frequent content words + capitalized phrases from the source."""
	text = str(source or '')
	counts = Counter(t for t in _tokens(text) if len(t) > 4 and t not in _STOP)
	concepts = [w for w, _ in counts.most_common(max_concepts * 2)]
	for phrase in re.findall(r'\b(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b', text):
		low = phrase.lower()
		if low not in concepts and len(low) > 5:
			concepts.append(low)
	return concepts[:max_concepts]


def _matches(concept: str, explanation_tokens: set[str]) -> bool:
	if concept in explanation_tokens:
		return True
	# Light stemming: shared 5-char prefix either way.
	return any(t[:5] == concept[:5] and len(concept) >= 6 for t in explanation_tokens)


def grade_explanation(topic: str, explanation: str, source: str) -> dict:
	expl = str(explanation or '')
	src = str(source or '')
	if not expl.strip():
		raise ValueError('explanation must be non-empty')
	if not src.strip():
		raise ValueError('source material must be non-empty')
	concepts = key_concepts(src)
	expl_tokens_list = _tokens(expl)
	expl_tokens = set(expl_tokens_list)
	covered = [c for c in concepts if _matches(c, expl_tokens)]
	missing = [c for c in concepts if c not in covered]
	coverage = round(len(covered) / len(concepts), 3) if concepts else 0.0

	# Jargon: distinctive source words used in the explanation without
	# a definition marker in the same sentence.
	source_vocab = {t for t in _tokens(src) if len(t) > 5 and t not in _STOP}
	sentences = [s for s in re.split(r'(?<=[.!?])\s+', expl) if s.strip()]
	jargon: list[str] = []
	for sent in sentences:
		low = sent.lower()
		if any(m in low for m in _DEF_MARKERS):
			continue
		for tok in set(_tokens(sent)):
			if tok in source_vocab and tok not in jargon:
				jargon.append(tok)
	jargon_score = round(max(0.0, 1.0 - len(jargon) / 8.0), 3)

	has_example = any(m in expl.lower() for m in _EXAMPLE_MARKERS)
	has_close = any(m in expl.lower() for m in _CLOSE_MARKERS)
	structure_bits = [bool(sentences), has_example, has_close]
	structure = round(sum(structure_bits) / 3.0, 3)

	overall = round(0.5 * coverage + 0.25 * jargon_score + 0.25 * structure, 3)
	verdict = ('strong' if overall >= 0.7 else
			   'developing' if overall >= 0.45 else 'needs work')
	gaps: list[str] = []
	if missing:
		gaps.append('missing concepts: ' + ', '.join(missing[:6]))
	if jargon:
		gaps.append('undefined jargon: ' + ', '.join(sorted(jargon)[:6]))
	if not has_example:
		gaps.append('no concrete example')
	if not has_close:
		gaps.append('no closing summary')
	if len(expl_tokens_list) < 40:
		gaps.append('explanation is very short (<40 words)')
	return {'topic': str(topic or '')[:200], 'coverage': coverage,
			'jargon_score': jargon_score, 'structure': structure,
			'overall': overall, 'verdict': verdict,
			'covered_concepts': covered, 'missing_concepts': missing,
			'undefined_jargon': sorted(jargon), 'gaps': gaps}


class TeachBackStore(PgDualMixin):
	_pg_schema = 'teachback'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'teachback.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, '
					"topic TEXT NOT NULL, explanation TEXT NOT NULL, "
					'source_excerpt TEXT NOT NULL DEFAULT \'\', '
					'coverage DOUBLE PRECISION, jargon_score DOUBLE PRECISION, '
					'structure DOUBLE PRECISION, overall DOUBLE PRECISION, '
					"verdict TEXT NOT NULL DEFAULT '', gaps TEXT NOT NULL DEFAULT '[]', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['attempts'], 'attempts', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, '
					"topic TEXT NOT NULL, explanation TEXT NOT NULL, "
					"source_excerpt TEXT NOT NULL DEFAULT '', "
					'coverage REAL, jargon_score REAL, structure REAL, overall REAL, '
					"verdict TEXT NOT NULL DEFAULT '', gaps TEXT NOT NULL DEFAULT '[]', "
					'created_at REAL NOT NULL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def record_attempt(self, grade: dict, explanation: str, source: str) -> dict:
		aid = uuid.uuid4().hex[:12]
		row = {'id': aid, 'topic': grade['topic'],
			   'explanation': str(explanation or '')[:8000],
			   'source_excerpt': str(source or '')[:4000],
			   'coverage': grade['coverage'], 'jargon_score': grade['jargon_score'],
			   'structure': grade['structure'], 'overall': grade['overall'],
			   'verdict': grade['verdict'],
			   'gaps': json.dumps(grade['gaps']),
			   'created_at': time.time()}
		sql = ('INSERT INTO attempts (id, topic, explanation, source_excerpt, coverage, '
			   'jargon_score, structure, overall, verdict, gaps, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO attempts (id, topic, explanation, source_excerpt, coverage, '
			   'jargon_score, structure, overall, verdict, gaps, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'gaps': grade['gaps']}

	def attempts(self, topic: str = '', limit: int = 50) -> list[dict]:
		ph = self._ph()
		if topic:
			rows = self._query(
				f'SELECT * FROM attempts WHERE lower(topic) = lower({ph}) '
				'ORDER BY created_at DESC LIMIT ' + ph,
				f'SELECT * FROM attempts WHERE lower(topic) = lower({ph}) '
				'ORDER BY created_at DESC LIMIT ' + ph,
				(str(topic), int(limit)))
		else:
			rows = self._query(
				f'SELECT * FROM attempts ORDER BY created_at DESC LIMIT {ph}',
				f'SELECT * FROM attempts ORDER BY created_at DESC LIMIT {ph}',
				(int(limit),))
		for r in rows:
			try:
				r['gaps'] = json.loads(str(r.get('gaps') or '[]'))
			except (TypeError, ValueError):
				r['gaps'] = []
		return rows

	def progress(self, topic: str) -> dict:
		rows = self.attempts(topic, limit=10000)
		rows.reverse()  # chronological
		avgs = {}
		for field in ('coverage', 'jargon_score', 'structure', 'overall'):
			vals = [float(r[field]) for r in rows if r.get(field) is not None]
			avgs[field] = round(sum(vals) / len(vals), 3) if vals else None
		trend = None
		if len(rows) >= 2 and rows[0].get('overall') is not None and rows[-1].get('overall') is not None:
			trend = round(float(rows[-1]['overall']) - float(rows[0]['overall']), 3)
		return {'topic': topic, 'attempts': len(rows), 'averages': avgs,
				'overall_trend': trend,
				'best_overall': max((float(r['overall']) for r in rows
									 if r.get('overall') is not None), default=None)}
