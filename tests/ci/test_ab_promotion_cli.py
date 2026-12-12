# tests/ci/test_ab_promotion_cli.py
"""thuon ab-promote: promote the winning variant of an A/B experiment."""

import sys

from core.ab_test_store import ABTestStore


def _store(tmp_path) -> ABTestStore:
	return ABTestStore(db_path=tmp_path / 'ab.db')


def _clear_experiment(store: ABTestStore) -> str:
	exp_id = store.create_experiment(
		'demo_capability', 'variant A', 'variant B', promotions_needed=2,
	)
	for _ in range(2):
		store.record_trial(exp_id, 'a', 'same input', 9.0)
	for _ in range(2):
		store.record_trial(exp_id, 'b', 'same input', 1.0)
	return exp_id


def test_ab_promote_promotes_winner(tmp_path, monkeypatch, capsys):
	from core import ab_test_store as ab

	store = _store(tmp_path)
	exp_id = _clear_experiment(store)
	monkeypatch.setattr(ab, 'get_ab_test_store', lambda: store)
	monkeypatch.setattr(sys, 'argv', ['thuon', 'ab-promote', exp_id])

	from interfaces.cli import main_cli
	main_cli()

	assert "Promoted variant 'a'" in capsys.readouterr().out
	assert store.list_experiments(status='promoted')[0]['winner'] == 'a'


def test_ab_promote_lists_active_experiments(tmp_path, monkeypatch, capsys):
	from core import ab_test_store as ab

	store = _store(tmp_path)
	exp_id = _clear_experiment(store)
	monkeypatch.setattr(ab, 'get_ab_test_store', lambda: store)
	monkeypatch.setattr(sys, 'argv', ['thuon', 'ab-promote'])

	from interfaces.cli import main_cli
	main_cli()

	out = capsys.readouterr().out
	assert exp_id in out
	assert 'demo_capability' in out


def test_ab_promote_exits_when_no_winner(tmp_path, monkeypatch):
	from core import ab_test_store as ab

	store = _store(tmp_path)
	exp_id = store.create_experiment('demo_capability', 'A', 'B', promotions_needed=5)
	monkeypatch.setattr(ab, 'get_ab_test_store', lambda: store)
	monkeypatch.setattr(sys, 'argv', ['thuon', 'ab-promote', exp_id])

	from interfaces.cli import main_cli
	try:
		main_cli()
	except SystemExit as exc:
		assert exc.code == 2
	else:
		raise AssertionError('expected SystemExit(2) when no winner is declared')
