# core/places_memory.py
"""Places memory store: visited places worth remembering.

Trip planning is ephemeral (travel_brief composes a brief per
trip); this is the persistent memory underneath it — where you
have been, what it was like, and whether you would go back —
so recommendations for the next trip start from your own record.
Dual-backend: embedded PG (places schema), SQLite explicit.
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
KINDS = ('restaurant', 'hotel', 'attraction', 'cafe', 'neighborhood',
		 'park', 'venue', 'other')
WOULD_RETURN = ('', 'yes', 'no', 'unsure')


class PlacesMemoryStore(PgDualMixin):
	_pg_schema = 'places'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'places.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		ddl = (
			'CREATE TABLE IF NOT EXISTS places (id TEXT PRIMARY KEY, '
			'name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT \'other\', '
			'city TEXT NOT NULL DEFAULT \'\', visited_date TEXT NOT NULL DEFAULT \'\', '
			'rating INTEGER, would_return TEXT NOT NULL DEFAULT \'\', '
			'price_level INTEGER, notes TEXT NOT NULL DEFAULT \'\', '
			"tags TEXT NOT NULL DEFAULT '', created_at %s NOT NULL)")
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(ddl % 'DOUBLE PRECISION')
				conn.commit()
			self._import_legacy_tables(['places'], 'places', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(ddl % 'REAL')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_place(self, name: str, kind: str = 'other', city: str = '',
				  visited_date: str = '', rating: int | None = None,
				  would_return: str = '', price_level: int | None = None,
				  notes: str = '', tags: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('place name must be non-empty')
		kind = str(kind or 'other').strip().lower()
		if kind not in KINDS:
			raise ValueError(f'kind must be one of {KINDS}')
		would_return = str(would_return or '').strip().lower()
		if would_return not in WOULD_RETURN:
			raise ValueError("would_return must be 'yes', 'no' or 'unsure'")
		if rating is not None and not (1 <= int(rating) <= 5):
			raise ValueError('rating must be between 1 and 5')
		if price_level is not None and not (1 <= int(price_level) <= 3):
			raise ValueError('price_level must be between 1 and 3')
		when = str(visited_date or '')[:10]
		if when:
			try:
				_dt.date.fromisoformat(when)
			except ValueError as exc:
				raise ValueError(
					f'visited_date must be YYYY-MM-DD, got {visited_date!r}') from exc
		city = str(city or '').strip()
		existing = self._query(
			f'SELECT * FROM places WHERE lower(name) = lower({self._ph()}) '
			f'AND lower(city) = lower({self._ph()}) LIMIT 1',
			'SELECT * FROM places WHERE lower(name) = lower(%s) '
			'AND lower(city) = lower(%s) LIMIT 1',
			(name, city))
		if existing:
			raise ValueError(f'place already recorded: {name} ({city})')
		pid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO places (id, name, kind, city, visited_date, rating, '
				'would_return, price_level, notes, tags, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO places (id, name, kind, city, visited_date, rating, '
				'would_return, price_level, notes, tags, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(pid, name[:200], kind, city[:120], when,
				 None if rating is None else int(rating), would_return,
				 None if price_level is None else int(price_level),
				 str(notes or '')[:2000], str(tags or '')[:500], time.time()))
		return self._require(pid)

	def _require(self, place_id: str) -> dict:
		rows = self._query(f'SELECT * FROM places WHERE id = {self._ph()}',
						   f'SELECT * FROM places WHERE id = {self._ph()}',
						   (str(place_id or ''),))
		if not rows:
			raise ValueError(f'unknown place_id: {place_id}')
		return rows[0]

	def list_places(self, search: str = '', kind: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM places ORDER BY name',
						   'SELECT * FROM places ORDER BY name', ())
		q = str(search or '').strip().lower()
		if q:
			rows = [r for r in rows
					if q in str(r.get('name') or '').lower()
					or q in str(r.get('city') or '').lower()
					or q in str(r.get('notes') or '').lower()
					or q in str(r.get('tags') or '').lower()]
		if kind:
			rows = [r for r in rows
					if str(r.get('kind') or '') == str(kind).lower()]
		return rows

	def recommend(self, city: str = '', kind: str = '',
				  min_rating: int = 0) -> list[dict]:
		rows = self.list_places(kind=kind)
		if city:
			rows = [r for r in rows
					if str(r.get('city') or '').lower() == str(city).lower()]
		rows = [r for r in rows
				if (r.get('rating') is None or int(r['rating']) >= int(min_rating))]
		rows.sort(key=lambda r: (
			0 if str(r.get('would_return')) == 'yes' else 1,
			-(int(r['rating']) if r.get('rating') is not None else 0),
			str(r.get('name') or '')))
		return rows

	def stats(self) -> dict:
		rows = self.list_places()
		ratings = [int(r['rating']) for r in rows if r.get('rating') is not None]
		return {'total': len(rows),
				'by_kind': {k: sum(1 for r in rows if r.get('kind') == k)
							for k in KINDS},
				'avg_rating': (round(sum(ratings) / len(ratings), 2)
							   if ratings else None),
				'would_return_yes': sum(1 for r in rows
										if r.get('would_return') == 'yes')}
