# core/pg_runtime.py
"""Embedded PostgreSQL runtime: one refcounted server for all stores.

Phase 1 of the SQLite -> embedded-Postgres migration (see
docs/plans/embedded-postgres-evaluation.md). The server lives in
writable_data_dir()/pgdata, starts lazily on first use, and is shared
across processes by embedded-postgres' own inter-process refcount
(start once, stop when the last process exits) — tray, web, CLI and
MCP processes all connect to the same instance with nobody
administering it. Unix-socket URI on macOS/Linux (no port conflicts,
no firewall prompts); loopback TCP fallback elsewhere.

Kill switch: THUON_POSTGRES=off disables PG (stores fall back to
their legacy SQLite backend where one exists). THUON_PGDATA_DIR
overrides the data directory (tests, containers).
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

_LOCK = threading.RLock()
_RUNTIMES: dict[str, PgRuntime] = {}


def pg_enabled() -> bool:
	if str(os.environ.get('THUON_POSTGRES', '')).strip().lower() in ('off', '0', 'false', 'no'):
		return False
	try:
		import embedded_postgres  # noqa: F401
	except Exception:
		return False
	return True


def default_pgdata() -> Path:
	override = str(os.environ.get('THUON_PGDATA_DIR') or '').strip()
	if override:
		return Path(override).expanduser()
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'pgdata'


class PgRuntime:
	"""Owns one embedded server rooted at a pgdata directory."""

	def __init__(self, pgdata: Path | str | None = None):
		self.pgdata = Path(pgdata).expanduser() if pgdata else default_pgdata()
		self._server = None
		self._uri: str | None = None
		self._lock = threading.RLock()

	def ensure_started(self) -> str:
		with self._lock:
			if self._uri:
				return self._uri
			import embedded_postgres

			self.pgdata.mkdir(parents=True, exist_ok=True)
			# get_server() starts initdb+server immediately and registers
			# atexit cleanup in embedded-postgres; the inter-process
			# refcount keeps it alive while any Thuon process uses it.
			self._server = embedded_postgres.get_server(self.pgdata, cleanup_mode='stop')
			self._uri = self._server.get_uri()
			return self._uri

	def uri(self, database: str = 'postgres') -> str:
		base = self.ensure_started()
		if database in ('', 'postgres'):
			return base
		# Socket URIs end with the db name path component; swap it.
		if '/' in base.rsplit('?', 1)[0]:
			head, sep, tail = base.partition('?')
			path, _, _db = head.rpartition('/')
			return f'{path}/{database}{sep}{tail}' if sep else f'{path}/{database}'
		return base

	def connect(self, database: str = 'postgres'):
		"""psycopg3 connection (context manager). Caller commits/closes."""
		import psycopg

		return psycopg.connect(self.uri(database))

	def execute_schema(self, statements: list[str], database: str = 'postgres') -> None:
		from typing import Any, cast

		with self.connect(database) as conn, conn.cursor() as cur:
			for stmt in statements:
				cur.execute(cast(Any, stmt))
			conn.commit()

	@property
	def started(self) -> bool:
		return self._uri is not None


class PgDualMixin:
	"""Shared dual-mode plumbing for store classes (native SQL stays
	at each call site; this only owns connection + dispatch):

	    self._pg_setup(db_path_given=..., pg_uri=..., runtime=...)
	    self._query(sqlite_sql, pg_sql, params)
	    self._query_one(...)
	    self._modify(...) -> rowcount (commits on PG)
	    self._import_legacy_tables(['t1', 't2'], count_table='t1')

	Default-PG gating mirrors the migrated stores: explicit pg_uri/
	runtime wins; otherwise PG only with no explicit db_path and no
	THUON_DATA_DIR/THUON_CHAT_DATA_DIR override (test isolation).
	"""

	_pg: bool = False
	_pg_uri: str | None = None
	_runtime: PgRuntime | None = None
	_is_default_pg: bool = False

	def _pg_setup(self, db_path_given: bool, pg_uri: str | None = None,
				  runtime=None) -> None:
		self._pg_uri = pg_uri
		self._runtime = runtime
		if pg_uri is None and runtime is None and not db_path_given:
			if (not os.environ.get('THUON_DATA_DIR')
					and not os.environ.get('THUON_CHAT_DATA_DIR')):
				if pg_enabled():
					self._runtime = get_pg_runtime()
		self._pg = self._pg_uri is not None or self._runtime is not None
		self._is_default_pg = self._pg and pg_uri is None and not db_path_given

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('PG mode without uri/runtime')
		conn = psycopg.connect(uri)
		schema = getattr(self, '_pg_schema', None)
		if schema:
			# Per-store schema isolation: generic table names (e.g.
			# 'interactions' in people vs crm) must not collide in the
			# shared embedded database.
			from typing import Any, cast

			with conn.cursor() as cur:
				cur.execute(cast(Any, f'CREATE SCHEMA IF NOT EXISTS {schema}'))
				cur.execute(cast(Any, f'SET search_path TO {schema}, public'))
			conn.commit()
		return conn

	def _query(self, sqlite_sql: str, pg_sql: str, params=()) -> list[dict]:
		if self._pg:
			from typing import Any, cast

			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				cur.execute(cast(Any, pg_sql), params)
				return [dict(r) for r in cur.fetchall()]
		with self._connect() as conn:  # type: ignore[attr-defined]
			return [dict(r) for r in conn.execute(sqlite_sql, params).fetchall()]

	def _query_one(self, sqlite_sql: str, pg_sql: str, params=()) -> dict | None:
		rows = self._query(sqlite_sql, pg_sql, params)
		return rows[0] if rows else None

	def _modify(self, sqlite_sql: str, pg_sql: str, params=()) -> int:
		if self._pg:
			from typing import Any, cast

			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(cast(Any, pg_sql), params)
				affected = cur.rowcount
				conn.commit()
			return affected
		with self._connect() as conn:  # type: ignore[attr-defined]
			cur = conn.execute(sqlite_sql, params)
			return cur.rowcount

	def _import_legacy_tables(self, tables: list[str], count_table: str,
							  db_path: Path, exclude_cols: tuple[str, ...] = ()) -> int:
		"""Copy rows from the legacy SQLite file into PG tables (same
		names/columns) when the PG count_table is empty. Default-PG
		stores only; never overwrites existing PG data."""
		import sqlite3 as _sq

		if not self._is_default_pg or not Path(db_path).exists():
			return 0
		from typing import Any, cast

		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(cast(Any, f'SELECT COUNT(*) FROM {count_table}'))
			row = cur.fetchone()
			if row and int(row[0]) > 0:
				return 0
		sconn = _sq.connect(str(db_path))
		sconn.row_factory = _sq.Row
		total = 0
		try:
			with self._pg_connect() as conn, conn.cursor() as cur:
				for table in tables:
					try:
						rows = [dict(r) for r in sconn.execute(f'SELECT * FROM {table}').fetchall()]
					except _sq.Error:
						continue
					for d in rows:
						from typing import Any, cast

						cols = [c for c in d.keys() if c not in exclude_cols]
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


def get_pg_runtime(pgdata: Path | str | None = None) -> PgRuntime:
	key = str(Path(pgdata).expanduser().resolve()) if pgdata else str(default_pgdata().resolve())
	with _LOCK:
		if key not in _RUNTIMES:
			_RUNTIMES[key] = PgRuntime(Path(key))
		return _RUNTIMES[key]
