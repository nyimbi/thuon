# core/language_tutor.py
"""Language tutor store: vocabulary with mastery levels + practice.

Boundary vs spaced_repetition (generic SM-2 flashcards): this is
the language-specific layer — target-language goal, vocabulary
entries with pronunciation/examples, mastery progression
(new→learning→known→mastered on correct answers, demoted on
wrong ones) and due-word selection for daily practice. Quiz
construction (deterministic multiple-choice) lives here too so
cap grading is a thin loop over `record_answer`.
Dual-backend: embedded PG (language schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
MASTERY_MAX = 3


def _seeded_order(words: list[dict], seed: str) -> list[dict]:
	return sorted(words, key=lambda w: hashlib.sha256(
		f'{seed}:{w.get("id")}:{w.get("term")}'.encode()).hexdigest())


class LanguageTutorStore(PgDualMixin):
	_pg_schema = 'language'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'language.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS vocab (id TEXT PRIMARY KEY, '
					"language TEXT NOT NULL, term TEXT NOT NULL, "
					"translation TEXT NOT NULL, pronunciation TEXT NOT NULL DEFAULT '', "
					"example TEXT NOT NULL DEFAULT '', level TEXT NOT NULL DEFAULT 'A1', "
					'mastery INTEGER NOT NULL DEFAULT 0, correct INTEGER NOT NULL DEFAULT 0, '
					'wrong INTEGER NOT NULL DEFAULT 0, last_practiced TEXT NOT NULL DEFAULT \'\', '
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, '
					'value TEXT NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_vocab_lang '
							'ON vocab(language, mastery)')
				conn.commit()
			self._import_legacy_tables(['vocab', 'settings'], 'vocab', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS vocab (
						id TEXT PRIMARY KEY, language TEXT NOT NULL, term TEXT NOT NULL,
						translation TEXT NOT NULL, pronunciation TEXT NOT NULL DEFAULT '',
						example TEXT NOT NULL DEFAULT '', level TEXT NOT NULL DEFAULT 'A1',
						mastery INTEGER NOT NULL DEFAULT 0, correct INTEGER NOT NULL DEFAULT 0,
						wrong INTEGER NOT NULL DEFAULT 0, last_practiced TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS settings (
						key TEXT PRIMARY KEY, value TEXT NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_vocab_lang ON vocab(language, mastery);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	# -- vocabulary -------------------------------------------------------
	def add_word(self, language: str, term: str, translation: str,
				 pronunciation: str = '', example: str = '', level: str = 'A1') -> dict:
		language = str(language or '').strip().lower()
		term = str(term or '').strip()
		translation = str(translation or '').strip()
		if not language or not term or not translation:
			raise ValueError('language, term and translation must be non-empty')
		dup = self._query(
			f'SELECT id FROM vocab WHERE language = {self._ph()} AND lower(term) = lower({self._ph()})',
			f'SELECT id FROM vocab WHERE language = {self._ph()} AND lower(term) = lower({self._ph()})',
			(language, term))
		if dup:
			raise ValueError(f'word already in {language} vocabulary: {term}')
		wid = uuid.uuid4().hex[:12]
		row = {'id': wid, 'language': language, 'term': term[:300],
			   'translation': translation[:500],
			   'pronunciation': str(pronunciation or '')[:300],
			   'example': str(example or '')[:1000],
			   'level': str(level or 'A1').strip()[:10],
			   'mastery': 0, 'correct': 0, 'wrong': 0, 'last_practiced': '',
			   'created_at': time.time()}
		sql = ('INSERT INTO vocab (id, language, term, translation, pronunciation, example, '
			   'level, mastery, correct, wrong, last_practiced, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO vocab (id, language, term, translation, pronunciation, example, '
			   'level, mastery, correct, wrong, last_practiced, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def words(self, language: str = '', mastery: int | None = None) -> list[dict]:
		rows = self._query('SELECT * FROM vocab ORDER BY language, term',
						   'SELECT * FROM vocab ORDER BY language, term')
		if language:
			rows = [r for r in rows if str(r.get('language') or '') == str(language).lower()]
		if mastery is not None:
			rows = [r for r in rows if int(r.get('mastery') or 0) == int(mastery)]
		return rows

	def due_words(self, language: str = '', limit: int = 10) -> list[dict]:
		rows = [w for w in self.words(language) if int(w.get('mastery') or 0) < MASTERY_MAX]
		# Never-practiced first, then least-practiced date, then mastery.
		rows.sort(key=lambda w: (bool(w.get('last_practiced')),
								 str(w.get('last_practiced') or ''),
								 int(w.get('mastery') or 0), str(w.get('term'))))
		return rows[:int(limit)]

	def record_answer(self, word_id: str, correct: bool) -> dict:
		rows = self._query(f'SELECT * FROM vocab WHERE id = {self._ph()}',
						   f'SELECT * FROM vocab WHERE id = {self._ph()}',
						   (str(word_id or ''),))
		if not rows:
			raise ValueError(f'unknown word_id: {word_id}')
		row = dict(rows[0])
		mastery = int(row.get('mastery') or 0)
		if correct:
			mastery = min(MASTERY_MAX, mastery + 1)
			row['correct'] = int(row.get('correct') or 0) + 1
		else:
			mastery = max(0, mastery - 1)
			row['wrong'] = int(row.get('wrong') or 0) + 1
		today = _dt.date.today().isoformat()
		with _LOCK:
			self._modify(
				'UPDATE vocab SET mastery = ?, correct = ?, wrong = ?, last_practiced = ? WHERE id = ?',
				'UPDATE vocab SET mastery = %s, correct = %s, wrong = %s, last_practiced = %s WHERE id = %s',
				(mastery, row['correct'], row['wrong'], today, str(word_id)))
		row.update({'mastery': mastery, 'last_practiced': today})
		return row

	# -- quiz -------------------------------------------------------------
	def build_quiz(self, language: str = '', n: int = 5, seed: str = '',
				   options_per_q: int = 4) -> list[dict]:
		pool = self.words(language)
		if not pool:
			return []
		seed = str(seed or _dt.date.today().isoformat())
		due = self.due_words(language, limit=max(int(n), 1))
		targets = due if due else _seeded_order(pool, seed)[:int(n)]
		questions = []
		for w in targets[:int(n)]:
			distractors = [o for o in _seeded_order(pool, f'{seed}:{w["id"]}')
						   if o['id'] != w['id']]
			opts = _seeded_order(
				[{'id': w['id'], 'translation': w['translation']}] +
				[{'id': d['id'], 'translation': d['translation']}
				 for d in distractors[:int(options_per_q) - 1]],
				f'{seed}:opts:{w["id"]}')
			questions.append({
				'word_id': w['id'], 'term': w['term'],
				'pronunciation': w.get('pronunciation') or '',
				'example': w.get('example') or '',
				'options': [o['id'] for o in opts],
				'option_texts': [o['translation'] for o in opts]})
		return questions

	# -- goal settings ------------------------------------------------------
	def set_goal(self, language: str, daily_goal: int = 10, level: str = 'A1') -> dict:
		values = {'language': str(language or '').strip().lower(),
				 'daily_goal': str(max(1, int(daily_goal or 10))),
				 'level': str(level or 'A1').strip()}
		if not values['language']:
			raise ValueError('goal language must be non-empty')
		sql = ('INSERT INTO settings (key, value) VALUES (%s, %s) '
			   'ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value' if self._pg else
			   'INSERT INTO settings (key, value) VALUES (?, ?) '
			   'ON CONFLICT(key) DO UPDATE SET value = excluded.value')
		with _LOCK:
			for k, v in values.items():
				self._modify(sql, sql, (k, v))
		return self.goal()

	def goal(self) -> dict:
		rows = self._query('SELECT * FROM settings', 'SELECT * FROM settings')
		data = {str(r['key']): str(r['value']) for r in rows}
		return {'language': data.get('language', ''),
				'daily_goal': int(data.get('daily_goal') or 10),
				'level': data.get('level', 'A1')}

	def progress(self, language: str = '') -> dict:
		rows = self.words(language)
		by_mastery = {i: 0 for i in range(MASTERY_MAX + 1)}
		for r in rows:
			by_mastery[int(r.get('mastery') or 0)] += 1
		today = _dt.date.today().isoformat()
		return {'language': language or self.goal()['language'],
				'total': len(rows), 'by_mastery': by_mastery,
				'mastered': by_mastery[MASTERY_MAX],
				'practiced_today': sum(1 for r in rows
									   if str(r.get('last_practiced') or '') == today),
				'goal': self.goal()}
