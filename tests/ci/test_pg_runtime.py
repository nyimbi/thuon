# tests/ci/test_pg_runtime.py
"""Phase 1 embedded-Postgres: runtime lifecycle, llm_budgets dual-mode
store, and multi-process concurrent writers (the motivation for the
migration). PG tests use the session server + per-test DB fixtures in
conftest.py; SQLite-mode tests need no server."""

import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(
	os.environ.get('THUON_POSTGRES', '').strip().lower() in ('off', '0', 'false', 'no'),
	reason='THUON_POSTGRES=off')


class TestPgRuntime:
	def test_server_starts_and_vector_extension(self, pg_runtime):
		import psycopg

		with psycopg.connect(pg_runtime.uri()) as conn, conn.cursor() as cur:
			cur.execute('SELECT version()')
			assert 'PostgreSQL' in cur.fetchone()[0]
			cur.execute('CREATE EXTENSION IF NOT EXISTS vector')
			cur.execute("SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector")
			assert cur.fetchone()[0] is not None

	def test_kill_switch(self, monkeypatch):
		from core.pg_runtime import pg_enabled

		monkeypatch.setenv('THUON_POSTGRES', 'off')
		assert pg_enabled() is False

	def test_concurrent_process_writers(self, pg_runtime, pg_uri, tmp_path):
		"""Two subprocesses write the same table at once; no loss, and
		the shared server keeps running for the parent process."""
		import psycopg

		with psycopg.connect(pg_uri, autocommit=True) as conn:
			conn.execute('CREATE TABLE hits (who text, n int)')
		script = (
			'import psycopg, sys, time\n'
			'uri, who = sys.argv[1], sys.argv[2]\n'
			'with psycopg.connect(uri, autocommit=True) as c:\n'
			'    for i in range(25):\n'
			'        c.execute("INSERT INTO hits VALUES (%s, %s)", (who, i))\n'
			'        time.sleep(0.02)\n'
		)
		script_path = tmp_path / 'writer.py'
		script_path.write_text(script)
		procs = [subprocess.Popen([sys.executable, str(script_path), pg_uri, who],
								  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
				 for who in ('A', 'B')]
		for p in procs:
			_, err = p.communicate(timeout=180)
			assert p.returncode == 0, err
		with psycopg.connect(pg_uri) as conn, conn.cursor() as cur:
			cur.execute('SELECT who, COUNT(*) FROM hits GROUP BY who ORDER BY who')
			assert cur.fetchall() == [('A', 25), ('B', 25)]


class TestLlmBudgetsPgMode:
	def test_pg_crud(self, pg_uri):
		from core.llm_budgets import LlmBudgetStore

		store = LlmBudgetStore(pg_uri=pg_uri)
		assert store._pg is True
		store.set_budget('chat', 1000)
		store.set_budget('chat', 2000)  # upsert
		assert store.budget_for('chat') == 2000
		assert store.budget_for('missing') is None
		rows = store.budgets()
		assert len(rows) == 1 and rows[0]['capability'] == 'chat'

	def test_sqlite_mode_unchanged(self, tmp_path):
		from core.llm_budgets import LlmBudgetStore

		store = LlmBudgetStore(db_path=tmp_path / 'budgets.db')
		assert store._pg is False
		store.set_budget('chat', 500)
		assert store.budget_for('chat') == 500
		assert store.budgets()[0]['daily_token_limit'] == 500
