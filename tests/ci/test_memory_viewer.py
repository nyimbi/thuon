# tests/ci/test_memory_viewer.py
"""Memory viewer completion: per-fact delete + episode delete (store + routes)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _store(tmp_path, pg_uri=None):
	from core.memory_store import MemoryStore

	if pg_uri:
		return MemoryStore(mem_dir=tmp_path, pg_uri=pg_uri)
	return MemoryStore(mem_dir=tmp_path)


class TestMemoryViewerStore:
	def test_delete_fact_and_episode_sqlite(self, tmp_path):
		store = _store(tmp_path)
		store.add_user_fact('Likes tea')
		store.add_user_fact('Likes coffee')
		assert store.delete_user_fact('Likes tea') is True
		assert store.delete_user_fact('Likes tea') is False
		content = store.read_user()
		assert 'Likes coffee' in content and 'Likes tea' not in content
		store.add_memory_fact('Company founded 2020')
		assert store.delete_memory_fact('Company founded 2020') is True

		ep_id = store.log_episode('sess1', 'note', 'hello episode')
		assert ep_id
		assert store.delete_episode(ep_id) is True
		assert store.delete_episode(ep_id) is False
		assert store.recent_episodes(limit=5) == []

	def test_delete_episode_pg(self, pg_uri, tmp_path):
		store = _store(tmp_path, pg_uri=pg_uri)
		ep_id = store.log_episode('sess1', 'note', 'pg episode')
		assert ep_id
		assert store.delete_episode(int(ep_id)) is True
		assert store.recent_episodes(limit=5) == []
		store.add_memory_fact('PG fact')
		assert store.delete_memory_fact('PG fact') is True


class TestMemoryViewerRoutes:
	def _client(self, tmp_path, monkeypatch):
		import core.memory_store as ms_mod
		from flask import Flask
		from interfaces.route_modules.workspace_routes import workspace_bp

		store = _store(tmp_path)
		monkeypatch.setattr(ms_mod, 'get_memory_store', lambda: store)
		app = Flask(__name__)
		app.register_blueprint(workspace_bp)
		app.config['TESTING'] = True
		return app.test_client(), store

	def test_delete_fact_route(self, tmp_path, monkeypatch):
		client, store = self._client(tmp_path, monkeypatch)
		store.add_user_fact('Route fact')
		r = client.post('/api/memory/user/delete_fact',
						json={'fact': 'Route fact'})
		assert r.status_code == 200 and r.get_json()['deleted'] == 'Route fact'
		assert 'Route fact' not in store.read_user()
		missing = client.post('/api/memory/user/delete_fact',
							  json={'fact': 'nope'})
		assert missing.status_code == 404

	def test_replace_fact_route(self, tmp_path, monkeypatch):
		client, store = self._client(tmp_path, monkeypatch)
		store.add_memory_fact('Old fact')
		r = client.post('/api/memory/memory/replace_fact',
						json={'old': 'Old fact', 'new': 'New fact'})
		assert r.status_code == 200
		assert 'New fact' in store.read_memory()

	def test_delete_episode_route(self, tmp_path, monkeypatch):
		client, store = self._client(tmp_path, monkeypatch)
		ep_id = store.log_episode('sess1', 'note', 'route episode')
		r = client.post(f'/api/memory/episodes/{ep_id}/delete')
		assert r.status_code == 200 and r.get_json()['deleted'] == ep_id
		again = client.post(f'/api/memory/episodes/{ep_id}/delete')
		assert again.status_code == 404
