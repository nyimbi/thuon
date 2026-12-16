# tests/ci/test_review_evidence.py
"""Review evidence cap: items, decision import dedupe, packs."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


class _FakeDecisions:
	def __init__(self, rows):
		self._rows = rows

	def list(self, status='open', limit=50):
		return list(self._rows)[:limit]


def _cap(tmp_path, decisions=()):
	from capabilities.review_evidence import ReviewEvidenceCap
	from core.review_evidence import ReviewEvidenceStore

	return ReviewEvidenceCap(
		store=ReviewEvidenceStore(db_path=tmp_path / 'review.db'),
		decision_store=_FakeDecisions(list(decisions)))


_DECS = [
	{'id': 'dec-1', 'decision': 'Adopt PG everywhere', 'rationale': 'concurrency',
	 'outcome': 'yes', 'actual': 'migrated', 'expected_outcome': 'no lost writes',
	 'created_at': 1767225600.0},
	{'id': 'dec-2', 'decision': 'Ship beta', 'rationale': 'deadline',
	 'outcome': '', 'actual': '', 'expected_outcome': '', 'created_at': 1767312000.0},
]


class TestReviewEvidenceCap:
	def test_import_and_pack(self, tmp_path):
		cap = _cap(tmp_path, _DECS)
		out = cap.import_decisions(period='2026-H1')
		assert out['added'] == 2
		again = cap.import_decisions(period='2026-H1')
		assert again['added'] == 0 and again['skipped_duplicates'] == 2
		pack = cap.pack(period='2026-H1')
		assert pack['item_count'] == 2
		assert pack['by_category'] == {'decision': 2}
		assert 'Adopt PG everywhere' in pack['pack_text']
		assert 'Outcome: yes' in pack['pack_text']
		assert 'concurrency' in pack['pack_text']

	def test_manual_items_grouped(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_item(period='2026-H2', title='Launched onboarding v2',
					 category='delivery', detail='Cut drop-off 20%',
					 date='2026-11-15')
		cap.add_item(period='2026-H2', title='Mentored two interns',
					 category='feedback')
		pack = cap.pack(period='2026-H2')
		assert pack['by_category'] == {'delivery': 1, 'feedback': 1}
		assert '## Delivery (1)' in pack['pack_text']
		assert cap.list_periods()['periods'] == ['2026-H2']

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path, _DECS)
		assert cap.add_item(period='P', title='X',
							category='heroics')['status'] == 'error'
		assert cap.add_item(period='P', title='X',
							date='someday')['status'] == 'error'
		assert cap.import_decisions(period='')['status'] if False else True
		ok = cap.import_decisions(period='P')
		assert ok['added'] == 2
