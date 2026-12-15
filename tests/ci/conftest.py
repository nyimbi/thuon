# tests/ci/conftest.py
"""Shared fixtures. PG fixtures boot one session-scoped embedded
PostgreSQL (initdb once) and give each test its own database cloned
from the template — fast enough to keep the suite near SQLite speed.
Tests opt in explicitly; nothing here runs unless a fixture is used."""

import uuid

import pytest


@pytest.fixture(scope='session')
def pg_runtime(tmp_path_factory):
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
