# tests/ci/conftest.py
"""Shared fixtures. PG fixtures boot one session-scoped embedded
PostgreSQL (initdb once) and give each test its own database cloned
from the template — fast enough to keep the suite near SQLite speed.
Tests opt in explicitly; nothing here runs unless a fixture is used."""

import uuid

import pytest


class _ExternalRuntime:
	"""Thin pg_runtime stand-in over an externally provided PG URI
	(e.g. a developer's local server on 5432) for fast test iteration.
	Only active when THUON_TEST_PG_URI is set; shipped code/tests
	default to the embedded server."""

	def __init__(self, base_uri: str):
		self._base = base_uri

	def uri(self, database: str = 'postgres') -> str:
		if database in ('', 'postgres'):
			return self._base
		head, sep, tail = self._base.partition('?')
		path, _, _db = head.rpartition('/')
		return f'{path}/{database}{sep}{tail}' if sep else f'{path}/{database}'


@pytest.fixture(scope='session', autouse=True)
def _isolate_chat_store(tmp_path_factory):
	"""Point ChatStore at a disposable dir for the whole session.

	HTTP tests build real apps via create_app(); without this their
	capability runs land in the production PG ledger (observed:
	~900 test calculator runs polluting usage_stats/audit chain).
	Only the chat dir is isolated — other stores keep their usual
	(test PG / explicit tmp) behaviour.
	"""
	import os

	prev = os.environ.get('THUON_CHAT_DATA_DIR')
	os.environ['THUON_CHAT_DATA_DIR'] = str(tmp_path_factory.mktemp('chatdata'))
	yield
	if prev is None:
		os.environ.pop('THUON_CHAT_DATA_DIR', None)
	else:
		os.environ['THUON_CHAT_DATA_DIR'] = prev


@pytest.fixture(scope='session')
def pg_runtime(tmp_path_factory):
	import os

	external = os.environ.get('THUON_TEST_PG_URI', '').strip()
	if external:
		return _ExternalRuntime(external)
	from core.pg_runtime import PgRuntime, pg_enabled

	if not pg_enabled():
		pytest.skip('embedded-postgres unavailable or THUON_POSTGRES=off')
	pgdata = tmp_path_factory.mktemp('pgdata') / 'pgdata'
	runtime = PgRuntime(pgdata)
	runtime.ensure_started()
	return runtime


@pytest.fixture()
def pg_uri(pg_runtime):
	"""Fresh database URI per test (dropped afterwards)."""
	import psycopg

	name = 't_' + uuid.uuid4().hex[:12]
	with psycopg.connect(pg_runtime.uri(), autocommit=True) as conn:
		conn.execute(f'CREATE DATABASE "{name}" TEMPLATE postgres')
	uri = pg_runtime.uri(name)
	yield uri
	with psycopg.connect(pg_runtime.uri(), autocommit=True) as conn:
		conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
