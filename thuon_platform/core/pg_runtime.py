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


def get_pg_runtime(pgdata: Path | str | None = None) -> PgRuntime:
	key = str(Path(pgdata).expanduser().resolve()) if pgdata else str(default_pgdata().resolve())
	with _LOCK:
		if key not in _RUNTIMES:
			_RUNTIMES[key] = PgRuntime(Path(key))
		return _RUNTIMES[key]
