# capabilities/spaced_repetition.py
"""SM-2 spaced repetition over notebook flashcards.

Notebook flashcards (front/back cards saved as KB notes + CSV exports)
gain a schedule: due queue, grading (again/hard/good/easy), easiness
and interval adaptation, retention stats. Design adapted from
PersonalOS domains/spaced_repetition (deterministic SM-2, CAP-064) —
clean-room port of the algorithm onto a Thuon SQLite store.
"""

import csv
import hashlib
import sqlite3
import threading
import time
from datetime import date, timedelta
from pathlib import Path

from core.capability_support import clamp, require_text

_LOCK = threading.RLock()
_GRADES = {'again': 1, 'hard': 3, 'good': 4, 'easy': 5}


def _card_id(front: str) -> str:
	return hashlib.sha1(str(front or '').encode()).hexdigest()[:12]


def _today() -> date:
	return date.today()


from core.pg_runtime import PgDualMixin


class _Store(PgDualMixin):
	_pg_schema = 'sr'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'spaced_repetition.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS sr_cards (id TEXT PRIMARY KEY, '
					'front TEXT NOT NULL, back TEXT NOT NULL, ease DOUBLE PRECISION NOT NULL DEFAULT 2.5, '
					'reps INTEGER NOT NULL DEFAULT 0, interval_days INTEGER NOT NULL DEFAULT 0, '
					"due_date TEXT NOT NULL, reviews INTEGER NOT NULL DEFAULT 0, "
					"last_grade TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_sr_due ON sr_cards(due_date)')
				conn.commit()
			self._import_legacy_tables(['sr_cards'], 'sr_cards', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS sr_cards (
						id TEXT PRIMARY KEY, front TEXT NOT NULL, back TEXT NOT NULL,
						ease REAL NOT NULL DEFAULT 2.5, reps INTEGER NOT NULL DEFAULT 0,
						interval_days INTEGER NOT NULL DEFAULT 0, due_date TEXT NOT NULL,
						reviews INTEGER NOT NULL DEFAULT 0, last_grade TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL
					);
					CREATE INDEX IF NOT EXISTS idx_sr_due ON sr_cards(due_date);
					"""
				)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	@staticmethod
	def _row(row) -> dict:
		return dict(row)

	def add_card(self, front: str, back: str) -> tuple[dict, bool]:
		cid = _card_id(front)
		with _LOCK:
			existing = self.get(cid)
			if existing:
				return existing, False
			self._modify(
				'INSERT INTO sr_cards (id, front, back, ease, reps, interval_days, due_date, created_at) VALUES (?, ?, ?, 2.5, 0, 0, ?, ?)',
				'INSERT INTO sr_cards (id, front, back, ease, reps, interval_days, due_date, created_at) VALUES (%s, %s, %s, 2.5, 0, 0, %s, %s)',
				(cid, str(front), str(back), _today().isoformat(), time.time()))
		return self.get(cid) or {}, True

	def get(self, cid: str) -> dict | None:
		row = self._query_one(
			'SELECT * FROM sr_cards WHERE id = ?', 'SELECT * FROM sr_cards WHERE id = %s',
			(str(cid),))
		return self._row(row) if row else None

	def due(self, limit: int = 20) -> list[dict]:
		rows = self._query(
			'SELECT * FROM sr_cards WHERE due_date <= ? ORDER BY due_date, created_at LIMIT ?',
			'SELECT * FROM sr_cards WHERE due_date <= %s ORDER BY due_date, created_at LIMIT %s',
			(_today().isoformat(), int(limit)))
		return [self._row(r) for r in rows]

	def save(self, card: dict) -> dict:
		with _LOCK:
			self._modify(
				'UPDATE sr_cards SET ease=?, reps=?, interval_days=?, due_date=?, reviews=?, last_grade=? WHERE id=?',
				'UPDATE sr_cards SET ease=%s, reps=%s, interval_days=%s, due_date=%s, reviews=%s, last_grade=%s WHERE id=%s',
				(card['ease'], card['reps'], card['interval_days'], card['due_date'],
				 card['reviews'], card['last_grade'], card['id']))
		return self.get(card['id']) or card

	def all(self) -> list[dict]:
		sql = 'SELECT * FROM sr_cards ORDER BY created_at'
		return [self._row(r) for r in self._query(sql, sql)]


def _sm2(card: dict, grade: str) -> dict:
	"""One SM-2 step. Returns the updated scheduling fields."""
	ease = float(card.get('ease') or 2.5)
	reps = int(card.get('reps') or 0)
	interval = int(card.get('interval_days') or 0)
	if grade == 'again':
		reps, interval = 0, 0
		ease = max(1.3, ease - 0.2)
	elif grade == 'hard':
		interval = 1 if reps == 0 else max(1, round(interval * 1.2))
		reps += 1
		ease = max(1.3, ease - 0.15)
	elif grade == 'easy':
		if reps == 0:
			interval = 1
		elif reps == 1:
			interval = 6
		else:
			interval = max(1, round(interval * ease * 1.3))
		reps += 1
		ease = min(2.8, ease + 0.15)
	else:  # good
		if reps == 0:
			interval = 1
		elif reps == 1:
			interval = 6
		else:
			interval = max(1, round(interval * ease))
		reps += 1
	due = _today() + timedelta(days=interval)
	return {'ease': round(ease, 3), 'reps': reps, 'interval_days': interval,
			'due_date': due.isoformat(), 'reviews': int(card.get('reviews') or 0) + 1,
			'last_grade': grade}


class SpacedRepetitionCap:
	def __init__(self, store: _Store | None = None):
		self._store = store or _Store()

	def import_cards(self, csv_path: str = '', cards_json: str = '') -> dict:
		"""Import cards from a notebook flashcards CSV (front,back columns,
		as written by notebook.flashcards) or a JSON array [{front,back}]."""
		import json as _json

		pairs: list[tuple[str, str]] = []
		if str(csv_path or '').strip():
			p = Path(str(csv_path)).expanduser()
			if not p.is_file():
				return {'status': 'error', 'error': f'csv_path not found: {csv_path}'}
			with p.open(newline='', encoding='utf-8') as fh:
				for row in csv.DictReader(fh):
					lower = {str(k).strip().lower(): v for k, v in row.items() if k}
					front, back = str(lower.get('front') or ''), str(lower.get('back') or '')
					if front.strip():
						pairs.append((front, back))
		elif str(cards_json or '').strip():
			try:
				data = _json.loads(str(cards_json))
			except ValueError as exc:
				return {'status': 'error', 'error': f'cards_json is not valid JSON: {exc}'}
			if not isinstance(data, list):
				return {'status': 'error', 'error': 'cards_json must be a JSON array of {front, back}'}
			for item in data:
				if isinstance(item, dict) and str(item.get('front') or '').strip():
					pairs.append((str(item['front']), str(item.get('back') or '')))
		else:
			require_text(csv_path=csv_path)
		added = skipped = 0
		for front, back in pairs:
			_, is_new = self._store.add_card(front, back)
			added, skipped = added + (1 if is_new else 0), skipped + (0 if is_new else 1)
		return {'status': 'success', 'imported': added, 'skipped_existing': skipped}

	def due(self, limit: str = '20') -> dict:
		"""Cards due for review today (new cards first by creation)."""
		lim = int(clamp(limit, 1, 200, default=20))
		cards = self._store.due(limit=lim)
		return {'status': 'success', 'count': len(cards), 'cards': cards}

	def review(self, card_id: str = '', grade: str = 'good', front: str = '', back: str = '') -> dict:
		"""Grade a card: again|hard|good|easy (SM-2 reschedule)."""
		grade_key = str(grade or 'good').strip().lower()
		if grade_key not in _GRADES:
			return {'status': 'error', 'error': f'grade must be one of {sorted(_GRADES)}'}
		card = None
		if str(card_id or '').strip():
			card = self._store.get(str(card_id))
		elif str(front or '').strip():
			card, _ = self._store.add_card(str(front), str(back or ''))
		if not card:
			return {'status': 'error', 'error': 'no such card (give card_id, or front to create+review)'}
		with _LOCK:
			card = self._store.get(card['id']) or card
			updated = _sm2(card, grade_key)
			saved = self._store.save({**card, **updated})
		return {'status': 'success', 'card': saved}

	def list_cards(self, due_only: str = 'false') -> dict:
		if str(due_only or 'false').strip().lower() in ('true', '1', 'yes'):
			return self.due()
		cards = self._store.all()
		return {'status': 'success', 'count': len(cards), 'cards': cards}

	def stats(self) -> dict:
		cards = self._store.all()
		today = _today().isoformat()
		eases = [float(c['ease']) for c in cards]
		return {'status': 'success', 'total_cards': len(cards),
				'due_now': sum(1 for c in cards if str(c['due_date']) <= today),
				'new_cards': sum(1 for c in cards if not int(c['reviews'])),
				'mature_cards': sum(1 for c in cards if int(c['interval_days']) >= 21),
				'avg_ease': round(sum(eases) / len(eases), 3) if eases else None}


CAPABILITIES: dict[str, dict] = {
	'spaced_repetition': {'description': 'SM-2 spaced repetition over notebook flashcards: import cards (CSV from '
	                'notebook.flashcards or JSON), due queue, again/hard/good/easy grading with '
	                'easiness/interval adaptation, retention stats.',
	 'method': 'due',
	 'params': [{'name': 'limit',
	             'type': 'str',
	             'required': False,
	             'default': '20',
	             'description': 'Max due cards to return'}],
	 'deps': [],
	 'module': 'capabilities.spaced_repetition',
	 'class': 'SpacedRepetitionCap',
	 'category': 'personal',
	 'builder': True,
	 'effects': 'read',
	 'method_effects': {'import_cards': 'write', 'review': 'write'}},
}
