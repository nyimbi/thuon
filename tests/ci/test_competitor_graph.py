# tests/ci/test_competitor_graph.py
"""CompetitorGraph: SQLite graph plus lock reentrancy regressions."""

import threading

from core.competitor_graph import CompetitorGraph


def _run_with_timeout(fn, timeout: float = 5.0) -> None:
	"""Fail instead of hanging the suite if fn deadlocks."""
	done = threading.Event()
	errors: list[BaseException] = []

	def work():
		try:
			fn()
		except BaseException as exc:  # noqa: BLE001 - re-raised below
			errors.append(exc)
		finally:
			done.set()

	thread = threading.Thread(target=work, daemon=True)
	thread.start()
	if not done.wait(timeout):
		raise AssertionError(f'{getattr(fn, "__name__", fn)} did not finish in {timeout}s (deadlock?)')
	if errors:
		raise errors[0]


def test_upsert_and_read(tmp_path):
	graph = CompetitorGraph(db_path=tmp_path / 'g.db')
	cid = graph.upsert_competitor('Acme', website='https://acme.example')
	assert cid
	assert graph.get_competitor('Acme')['website'] == 'https://acme.example'


def test_record_appearance_for_new_competitor_does_not_deadlock(tmp_path):
	graph = CompetitorGraph(db_path=tmp_path / 'g.db')
	_run_with_timeout(
		lambda: graph.record_rfp_appearance('Acme', 'rfp-1', 'Title', 'Issuer', role='incumbent')
	)
	landscape = graph.get_rfp_landscape('rfp-1')
	assert [c['name'] for c in landscape['incumbents']] == ['Acme']


def test_contract_win_for_new_competitor_does_not_deadlock(tmp_path):
	graph = CompetitorGraph(db_path=tmp_path / 'g.db')
	_run_with_timeout(
		lambda: graph.add_contract_win('Acme', 'NASA', 'Cloud services')
	)
	assert graph.win_history('Acme')


def test_relationship_for_new_competitors_does_not_deadlock(tmp_path):
	graph = CompetitorGraph(db_path=tmp_path / 'g.db')
	_run_with_timeout(
		lambda: graph.add_relationship('Acme', 'Globex', 'teaming_partner')
	)
	assert graph.get_competitor('Acme') and graph.get_competitor('Globex')
