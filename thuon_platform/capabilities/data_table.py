# capabilities/data_table.py
"""Flow-native data tables: named key→JSON tables in one SQLite file.

Tables are flow memory between runs (lookups, dedupe markers, counters)
without standing up a real database. Table names are sanitised to a
strict identifier shape; keys are caller-chosen strings.
"""

import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

from core.capability_support import clamp

_LOCK = threading.Lock()
_NAME_RE = re.compile(r'^[A-Za-z0-9_]{1,64}$')


def _db_path() -> Path:
	override = os.environ.get('THUON_DATA_TABLES_DB', '')
	if override:
		return Path(override)
	from core.chat_store import data_dir

	env_name = re.sub(r'[^A-Za-z0-9_-]', '', str(os.environ.get('THUON_ENV') or '').strip())
	fname = f'data_tables.{env_name}.db' if env_name and env_name != 'default' else 'data_tables.db'
	return data_dir() / fname


def _pg_mode() -> bool:
	if os.environ.get('THUON_DATA_TABLES_DB'):
		return False
	if os.environ.get('THUON_DATA_DIR') or os.environ.get('THUON_CHAT_DATA_DIR'):
		return False
	from core.pg_runtime import pg_enabled

	return pg_enabled()


def _pg_connect_dt():
	import psycopg

	from core.pg_runtime import get_pg_runtime

	conn = psycopg.connect(get_pg_runtime().uri())
	with conn.cursor() as cur:
		cur.execute('CREATE SCHEMA IF NOT EXISTS datatable')
		cur.execute('SET search_path TO datatable, public')
	conn.commit()
	return conn



def _exec_pg(cur, sql, params=()):
	"""Execute dynamic-table SQL (table name is sanitised by _table())."""
	from typing import Any, cast

	cur.execute(cast(Any, sql), params)

_imported = False


def _import_legacy_dt() -> None:
	global _imported
	if _imported:
		return
	_imported = True
	path = _db_path()
	if not path.exists():
		return
	conn = _pg_connect_dt()
	try:
		with conn.cursor() as cur:
			_exec_pg(cur, 'SELECT COUNT(*) FROM pg_tables WHERE schemaname = %s', ('datatable',))
			count_row = cur.fetchone()
			if count_row and int(count_row[0]) > 0:
				return
	except Exception:
		return
	finally:
		conn.close()
	sconn = sqlite3.connect(str(path))
	sconn.row_factory = sqlite3.Row
	try:
		tables = [r[0] for r in sconn.execute(
			"SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'dt_%'").fetchall()]
	except sqlite3.Error:
		return
	finally:
		sconn.close()
	if not tables:
		return
	conn = _pg_connect_dt()
	try:
		with conn.cursor() as cur:
			for table in tables:
				if not _NAME_RE.match(table[3:]):
					continue
				_exec_pg(cur, 
					f'CREATE TABLE IF NOT EXISTS "{table}" (key TEXT PRIMARY KEY, '
					'data TEXT NOT NULL, updated_at DOUBLE PRECISION NOT NULL)')
			sconn = sqlite3.connect(str(path))
			sconn.row_factory = sqlite3.Row
			try:
				rows = [dict(r) for r in sconn.execute(f'SELECT * FROM "{table}"').fetchall()]
			finally:
				sconn.close()
			for d in rows:
				_exec_pg(cur, 
					f'INSERT INTO "{table}" (key, data, updated_at) VALUES (%s, %s, %s) '
					'ON CONFLICT (key) DO NOTHING',
					(d.get('key'), d.get('data'), float(d.get('updated_at') or 0)))
		conn.commit()
	finally:
		conn.close()


def _connect() -> sqlite3.Connection:
	path = _db_path()
	path.parent.mkdir(parents=True, exist_ok=True)
	conn = sqlite3.connect(str(path), check_same_thread=False)
	conn.row_factory = sqlite3.Row
	return conn


def _table(name: str) -> str | None:
	text = str(name or '').strip()
	return f'dt_{text}' if _NAME_RE.match(text) else None


def _ensure(table: str) -> None:
	if _pg_mode():
		_import_legacy_dt()
		with _pg_connect_dt() as conn, conn.cursor() as cur:
			_exec_pg(cur, 
				f'CREATE TABLE IF NOT EXISTS "{table}" (key TEXT PRIMARY KEY, data TEXT NOT NULL, '
				'updated_at DOUBLE PRECISION NOT NULL)')
			conn.commit()
		return
	with _LOCK, _connect() as conn:
		conn.execute(
			f'CREATE TABLE IF NOT EXISTS "{table}" (key TEXT PRIMARY KEY, data TEXT NOT NULL, updated_at REAL NOT NULL)'
		)


def _parse_data(value):
	if isinstance(value, (dict, list)):
		return value
	if isinstance(value, str) and value.strip():
		try:
			return json.loads(value)
		except Exception:
			return {'value': value}
	return {'value': value}


class DataTableCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def put(self, table: str = '', key: str = '', data: str = '') -> dict:
		phys = _table(table)
		if phys is None:
			return {'status': 'error', 'error': f'invalid table name {table!r} (letters/digits/underscore, max 64)'}
		if not str(key or '').strip():
			return {'status': 'error', 'error': 'key is required'}
		_ensure(phys)
		parsed = _parse_data(data)
		if _pg_mode():
			with _LOCK, _pg_connect_dt() as conn, conn.cursor() as cur:
				_exec_pg(cur, 
					f'INSERT INTO "{phys}" (key, data, updated_at) VALUES (%s, %s, %s) '
					'ON CONFLICT (key) DO UPDATE SET data = EXCLUDED.data, updated_at = EXCLUDED.updated_at',
					(str(key), json.dumps(parsed, default=str), time.time()))
				conn.commit()
			return {'status': 'success', 'table': str(table), 'key': str(key), 'data': parsed}
		with _LOCK, _connect() as conn:
			conn.execute(
				f'INSERT OR REPLACE INTO "{phys}" (key, data, updated_at) VALUES (?, ?, ?)',
				(str(key), json.dumps(parsed, default=str), time.time()),
			)
		return {'status': 'success', 'table': str(table), 'key': str(key), 'data': parsed}

	def get(self, table: str = '', key: str = '') -> dict:
		phys = _table(table)
		if phys is None:
			return {'status': 'error', 'error': f'invalid table name {table!r}'}
		_ensure(phys)
		if _pg_mode():
			from psycopg.rows import dict_row

			with _pg_connect_dt() as conn, conn.cursor(row_factory=dict_row) as cur:
				_exec_pg(cur, f'SELECT * FROM "{phys}" WHERE key = %s', (str(key),))
				row = cur.fetchone()
			if row is None:
				return {'status': 'success', 'found': False, 'table': str(table), 'key': str(key), 'data': None}
			return {'status': 'success', 'found': True, 'table': str(table), 'key': str(key),
					'data': json.loads(row['data'] or '{}'), 'updated_at': row['updated_at']}
		with _connect() as conn:
			row = conn.execute(f'SELECT * FROM "{phys}" WHERE key = ?', (str(key),)).fetchone()
		if row is None:
			return {'status': 'success', 'found': False, 'table': str(table), 'key': str(key), 'data': None}
		return {'status': 'success', 'found': True, 'table': str(table), 'key': str(key),
				'data': json.loads(row['data'] or '{}'), 'updated_at': row['updated_at']}

	def list(self, table: str = '', limit: int = 100) -> dict:
		phys = _table(table)
		if phys is None:
			return {'status': 'error', 'error': f'invalid table name {table!r}'}
		_ensure(phys)
		cap = int(clamp(limit, 1, 1000, default=100))
		if _pg_mode():
			from psycopg.rows import dict_row

			with _pg_connect_dt() as conn, conn.cursor(row_factory=dict_row) as cur:
				_exec_pg(cur, f'SELECT * FROM "{phys}" ORDER BY updated_at DESC LIMIT %s', (cap,))
				rows = cur.fetchall()
			items = [
				{'key': r['key'], 'data': json.loads(r['data'] or '{}'), 'updated_at': r['updated_at']}
				for r in rows
			]
			return {'status': 'success', 'table': str(table), 'items': items, 'count': len(items)}
		with _connect() as conn:
			rows = conn.execute(
				f'SELECT * FROM "{phys}" ORDER BY updated_at DESC LIMIT ?', (cap,)
			).fetchall()
		items = [
			{'key': r['key'], 'data': json.loads(r['data'] or '{}'), 'updated_at': r['updated_at']}
			for r in rows
		]
		return {'status': 'success', 'table': str(table), 'items': items, 'count': len(items)}

	def delete(self, table: str = '', key: str = '') -> dict:
		phys = _table(table)
		if phys is None:
			return {'status': 'error', 'error': f'invalid table name {table!r}'}
		_ensure(phys)
		if _pg_mode():
			with _LOCK, _pg_connect_dt() as conn, conn.cursor() as cur:
				_exec_pg(cur, f'DELETE FROM "{phys}" WHERE key = %s', (str(key),))
				deleted = cur.rowcount > 0
				conn.commit()
			return {'status': 'success', 'deleted': deleted, 'table': str(table), 'key': str(key)}
		with _LOCK, _connect() as conn:
			cur = conn.execute(f'DELETE FROM "{phys}" WHERE key = ?', (str(key),))
			deleted = cur.rowcount > 0
		return {'status': 'success', 'deleted': deleted, 'table': str(table), 'key': str(key)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'data_table': {'description': 'Flow-native data tables: named key->JSON tables in SQLite for lookups, dedupe '
	                'markers and counters between runs.',
	 'method': 'put',
	 'params': [{'name': 'table',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Table name (letters/digits/underscore)'},
	            {'name': 'key',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Row key'},
	            {'name': 'data',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'JSON value to store'}],
	 'deps': [],
	 'module': 'capabilities.data_table',
	 'class': 'DataTableCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
}
