# tests/ci/test_notebooks_store.py
"""Notebook membership store: dual-mode roundtrip + legacy JSON import."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


class TestNotebookStore:
	def test_sqlite_roundtrip_and_replace(self, tmp_path):
		from core.notebooks import NotebookStore

		store = NotebookStore(db_path=tmp_path / 'notebooks.db')
		assert store.load_all() == {}
		store.save_all({'Work': {'sources': ['imports/work/'],
								 'description': 'work kb',
								 'created': '2026-01-01T00:00:00'}})
		assert store.load_all() == {'Work': {
			'sources': ['imports/work/'], 'description': 'work kb',
			'created': '2026-01-01T00:00:00'}}
		store.save_all({'Personal': {'sources': ['imports/personal/'],
									 'description': '', 'created': ''}})
		assert list(store.load_all()) == ['Personal']  # replace, not merge

	def test_pg_parity_and_legacy_import(self, pg_uri, tmp_path):
		from core.notebooks import NotebookStore

		pg_store = NotebookStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		legacy = tmp_path / 'notebooks.json'
		legacy.write_text(json.dumps({'Legacy': {
			'sources': ['imports/legacy/'], 'description': 'old',
			'created': '2025-01-01T00:00:00'}}), encoding='utf-8')
		assert pg_store.import_legacy_json(legacy) == 1
		assert pg_store.import_legacy_json(legacy) == 0  # already populated
		assert pg_store.load_all()['Legacy']['sources'] == ['imports/legacy/']

		sqlite_store = NotebookStore(db_path=tmp_path / 'nb.db')
		assert sqlite_store.import_legacy_json(legacy) == 1
		assert sqlite_store.load_all() == pg_store.load_all()

	def test_singleton_cutover_attaches_pg_stores(self, monkeypatch):
		# Regression: get_company_profile() passed the resolved dir
		# explicitly, defeating CompanyProfile's PG-cutover condition
		# (profile_dir is None) on the normal server path.
		import core.company_profile as cp
		import pytest
		from core.pg_runtime import pg_enabled

		if not pg_enabled():
			pytest.skip('embedded-postgres unavailable')
		for var in ('THUON_DATA_DIR', 'THUON_CHAT_DATA_DIR'):
			monkeypatch.delenv(var, raising=False)
		cp.reset_company_profile()
		try:
			profile = cp.get_company_profile()
			assert profile._kb._pg is True
			assert profile._notebook_store is not None
		finally:
			cp.reset_company_profile()

	def test_profile_file_mode_notebooks(self, tmp_path):
		from core.company_profile import CompanyProfile

		profile = CompanyProfile(profile_dir=tmp_path / 'company')
		created = profile.create_notebook('Work', sources='imports/work/, imports/shared/')
		assert created['name'] == 'Work'
		assert profile.notebook_sources('work') == [
			'imports/work/', 'imports/shared/']
		assert profile.notebook_sources('missing') is None
		profile.add_notebook_source('Work', 'imports/extra/')
		assert 'imports/extra/' in profile.notebook_sources('Work')
		profile.remove_notebook_source('Work', 'imports/shared/')
		assert 'imports/shared/' not in profile.notebook_sources('Work')
		assert profile.delete_notebook('Work')['deleted'] is True
		assert profile.list_notebooks() == []
