# core/domain_radar.py
"""Domain radar store: domains with registrar + expiry dates.

For a one-person company running client sites (website_creator is
the most-used organic cap), an expired domain is a silent outage:
this register tracks expiry and auto-renew state, with a radar
for expired and expiring domains.
Dual-backend: embedded PG (domains schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
STATUSES = ('active', 'retired')
_DOMAIN_RE = re.compile(r'^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$')


def _day(value: str, field: str) -> str:
	value = str(value or '')[:10]
	try:
		_dt.date.fromisoformat(value)
	except ValueError as exc:
		raise ValueError(f'{field} must be YYYY-MM-DD, got {value!r}') from exc
	return value


def normalize_domain(value: str) -> str:
	domain = str(value or '').strip().lower()
	for prefix in ('https://', 'http://'):
		if domain.startswith(prefix):
			domain = domain[len(prefix):]
	domain = domain.split('/')[0].split(':')[0].strip().strip('.')
	return domain


class DomainRadarStore(PgDualMixin):
	_pg_schema = 'domains'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'domains.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		ddl = (
			'CREATE TABLE IF NOT EXISTS domains (id TEXT PRIMARY KEY, '
			'domain TEXT NOT NULL, registrar TEXT NOT NULL DEFAULT \'\', '
			"registered_date TEXT NOT NULL DEFAULT '', expiry_date TEXT NOT NULL DEFAULT '', "
			'auto_renew INTEGER NOT NULL DEFAULT 0, '
			"status TEXT NOT NULL DEFAULT 'active', notes TEXT NOT NULL DEFAULT '', "
			'created_at %s NOT NULL)')
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(ddl % 'DOUBLE PRECISION')
				conn.commit()
			self._import_legacy_tables(['domains'], 'domains', self.db_path)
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

	def add_domain(self, domain: str, registrar: str = '',
				   registered_date: str = '', expiry_date: str = '',
                   auto_renew: bool = False, notes: str = '') -> dict:
		domain = normalize_domain(domain)
		if not _DOMAIN_RE.match(domain):
			raise ValueError(f'invalid domain: {domain!r}')
		if self.get_by_domain(domain) is not None:
			raise ValueError(f'domain already registered: {domain}')
		registered = _day(registered_date, 'registered_date') if registered_date else ''
		expiry = _day(expiry_date, 'expiry_date') if expiry_date else ''
		if registered and expiry and expiry < registered:
			raise ValueError('expiry_date must not be before registered_date')
		did = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO domains (id, domain, registrar, registered_date, '
				'expiry_date, auto_renew, status, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO domains (id, domain, registrar, registered_date, '
				'expiry_date, auto_renew, status, notes, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(did, domain, str(registrar or '')[:200], registered, expiry,
				 1 if auto_renew else 0, 'active', str(notes or '')[:1000],
				 time.time()))
		return self._require(did)

	def get_by_domain(self, domain: str) -> dict | None:
		rows = self._query(
			f'SELECT * FROM domains WHERE lower(domain) = lower({self._ph()}) LIMIT 1',
			'SELECT * FROM domains WHERE lower(domain) = lower(%s) LIMIT 1',
			(normalize_domain(domain),))
		return rows[0] if rows else None

	def _require(self, domain_id: str) -> dict:
		rows = self._query(f'SELECT * FROM domains WHERE id = {self._ph()}',
						   f'SELECT * FROM domains WHERE id = {self._ph()}',
						   (str(domain_id or ''),))
		if not rows:
			raise ValueError(f'unknown domain_id: {domain_id}')
		return rows[0]

	def list_domains(self, status: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM domains ORDER BY expiry_date, domain',
						   'SELECT * FROM domains ORDER BY expiry_date, domain', ())
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		return rows

	def set_status(self, domain_id: str, status: str) -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		row = self._require(domain_id)
		with _LOCK:
			self._modify('UPDATE domains SET status = ? WHERE id = ?',
						 'UPDATE domains SET status = %s WHERE id = %s',
						 (status, str(domain_id)))
		return {**row, 'status': status}

	def delete_domain(self, domain_id: str) -> bool:
		with _LOCK:
			n = self._modify('DELETE FROM domains WHERE id = ?',
							 'DELETE FROM domains WHERE id = %s',
							 (str(domain_id),))
		return n > 0

	def radar(self, days: int = 60) -> dict:
		today = _dt.date.today()
		end = today + _dt.timedelta(days=max(0, int(days)))
		expired, expiring, no_expiry = [], [], []
		for r in self.list_domains(status='active'):
			if not r.get('expiry_date'):
				no_expiry.append(r)
				continue
			try:
				expiry = _dt.date.fromisoformat(str(r['expiry_date'])[:10])
			except ValueError:
				continue
			item = {**r, 'days_until_expiry': (expiry - today).days}
			if expiry < today:
				expired.append(item)
			elif expiry <= end:
				expiring.append(item)
		expired.sort(key=lambda r: r['days_until_expiry'])
		expiring.sort(key=lambda r: r['days_until_expiry'])
		return {'days': int(days), 'expired': expired, 'expiring': expiring,
				'no_expiry_date': no_expiry,
				'expired_count': len(expired), 'expiring_count': len(expiring),
				'no_expiry_count': len(no_expiry)}
