# core/local_services.py
"""Local services directory: vetted tradespeople + job history.

Recommendations are deterministic: vetted providers first, then
average job rating, then jobs completed, then name. Ratings come
only from recorded jobs (a provider with no jobs has no rating —
never invented). Dual-backend: embedded PG (services schema),
SQLite explicit.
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


def _day(value: str) -> _dt.date | None:
	text = str(value or '').strip()[:10]
	if not text:
		return None
	try:
		return _dt.date.fromisoformat(text)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


class LocalServicesStore(PgDualMixin):
	_pg_schema = 'services'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'local_services.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS providers (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, "
					"trade TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', "
					"area TEXT NOT NULL DEFAULT '', vetted INTEGER NOT NULL DEFAULT 0, "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, '
					'provider_id TEXT NOT NULL, job_date TEXT NOT NULL, '
					"description TEXT NOT NULL DEFAULT '', cost DOUBLE PRECISION, "
					'rating INTEGER, created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['providers', 'jobs'], 'providers', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS providers (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						name_key TEXT NOT NULL UNIQUE, trade TEXT NOT NULL DEFAULT '',
						contact TEXT NOT NULL DEFAULT '', area TEXT NOT NULL DEFAULT '',
						vetted INTEGER NOT NULL DEFAULT 0, notes TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS jobs (
						id TEXT PRIMARY KEY, provider_id TEXT NOT NULL,
						job_date TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
						cost REAL, rating INTEGER, created_at REAL NOT NULL);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def _by_key(self, key: str) -> dict | None:
		rows = self._query(f'SELECT * FROM providers WHERE name_key = {self._ph()}',
						   f'SELECT * FROM providers WHERE name_key = {self._ph()}',
						   (key,))
		return rows[0] if rows else None

	def _require(self, name: str) -> dict:
		row = self._by_key(str(name or '').strip().lower())
		if row is None:
			raise ValueError(f'unknown provider: {name}')
		return row

	def add_provider(self, name: str, trade: str = '', contact: str = '',
					 area: str = '', vetted: bool = False, notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('provider name must be non-empty')
		key = name.lower()
		if self._by_key(key) is not None:
			raise ValueError(f'provider already exists: {name}')
		pid = uuid.uuid4().hex[:12]
		row = {'id': pid, 'name': name[:200], 'name_key': key,
			   'trade': str(trade or '').strip().lower()[:80],
			   'contact': str(contact or '')[:300],
			   'area': str(area or '')[:120],
			   'vetted': 1 if vetted else 0,
			   'notes': str(notes or '')[:1000], 'created_at': time.time()}
		sql = ('INSERT INTO providers (id, name, name_key, trade, contact, area, vetted, '
			   'notes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)'
			   if self._pg else
			   'INSERT INTO providers (id, name, name_key, trade, contact, area, vetted, '
			   'notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'vetted': bool(vetted)}

	def log_job(self, provider_name: str, description: str = '',
				job_date: str = '', cost=None, rating=None) -> dict:
		provider = self._require(provider_name)
		day = _day(job_date) or _dt.date.today()
		cost_v = None
		if cost is not None and str(cost).strip() != '':
			try:
				cost_v = float(cost)
			except (ValueError, TypeError):
				raise ValueError('cost must be a number') from None
			if cost_v < 0:
				raise ValueError('cost must be >= 0')
		rating_v = None
		if rating is not None and str(rating).strip() != '':
			try:
				rating_v = int(float(rating))
			except (ValueError, TypeError):
				raise ValueError('rating must be a number 1-5') from None
			if not 1 <= rating_v <= 5:
				raise ValueError('rating must be between 1 and 5')
		jid = uuid.uuid4().hex[:12]
		row = {'id': jid, 'provider_id': provider['id'],
			   'job_date': day.isoformat(),
			   'description': str(description or '')[:1000],
			   'cost': cost_v, 'rating': rating_v, 'created_at': time.time()}
		sql = ('INSERT INTO jobs (id, provider_id, job_date, description, cost, rating, '
			   'created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO jobs (id, provider_id, job_date, description, cost, rating, '
			   'created_at) VALUES (?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'provider_name': provider['name']}

	def _stats_for(self, provider: dict, jobs: list[dict]) -> dict:
		own = [j for j in jobs if j.get('provider_id') == provider['id']]
		ratings = [int(j['rating']) for j in own if j.get('rating') is not None]
		return {'jobs': len(own),
				'total_spent': round(sum(float(j['cost']) for j in own
										if j.get('cost') is not None), 2),
				'avg_rating': (round(sum(ratings) / len(ratings), 2)
							   if ratings else None),
				'rated_jobs': len(ratings)}

	def providers(self, trade: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM providers ORDER BY name',
						   'SELECT * FROM providers ORDER BY name')
		jobs = self._query('SELECT * FROM jobs', 'SELECT * FROM jobs')
		out = []
		for r in rows:
			if trade and str(r.get('trade') or '') != str(trade).lower():
				continue
			out.append({**r, 'vetted': bool(r.get('vetted')),
						**self._stats_for(r, jobs)})
		return out

	def recommend(self, trade: str, area: str = '', limit: int = 5) -> list[dict]:
		pool = self.providers(trade=trade)
		if area:
			area_l = str(area).lower()
			local = [p for p in pool if area_l in str(p.get('area') or '').lower()]
			pool = local if local else pool
		pool.sort(key=lambda p: (not p['vetted'],
								 -(p['avg_rating'] or 0.0),
								 -int(p['jobs']), str(p.get('name') or '')))
		return pool[:int(limit)]

	def provider_history(self, name: str) -> dict:
		provider = self._require(name)
		jobs = self._query(
			f'SELECT * FROM jobs WHERE provider_id = {self._ph()} '
			'ORDER BY job_date DESC, created_at DESC',
			f'SELECT * FROM jobs WHERE provider_id = {self._ph()} '
			'ORDER BY job_date DESC, created_at DESC',
			(str(provider['id']),))
		stats = self._stats_for(provider, jobs)
		stats['jobs_count'] = stats.pop('jobs')
		return {'provider': {**provider, 'vetted': bool(provider.get('vetted'))},
				'jobs': jobs, **stats}
