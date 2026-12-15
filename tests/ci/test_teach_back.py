# tests/ci/test_teach_back.py
"""Teach-back cap: deterministic Feynman grading + attempt progress."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))

_SOURCE = (
	'DATABASE INDEXES. A database index is a data structure that speeds up '
	'queries by letting the database find rows without scanning the whole '
	'table. When you query by an indexed column, the engine walks a B-tree '
	'to the matching rows. Indexes cost storage and slow writes because '
	'every insert must also update the index structure. Composite indexes '
	'cover several columns at once and help queries filtering on all of them.'
)
_GOOD = (
	'A database index is a lookup structure. Imagine a book index at the back: '
	'instead of reading every page, you jump straight to the relevant ones. '
	'Postgres uses a B-tree, so a query on an indexed column finds rows fast '
	'without scanning the whole table. The trade-off is storage and slower '
	'writes, because every insert updates the index too. In short, indexes '
	'make reads fast and writes a little slower.'
)
_BAD = 'Indexes make queries fast somehow. They are good to have.'


def _cap(tmp_path, ai_engine=None):
	from capabilities.teach_back import TeachBackCap
	from core.teach_back import TeachBackStore

	return TeachBackCap(store=TeachBackStore(db_path=tmp_path / 'tb.db'),
						ai_engine=ai_engine)


class TestTeachBackCap:
	def test_good_explanation_scores_higher(self, tmp_path):
		cap = _cap(tmp_path)
		good = cap.grade(topic='database indexes', explanation=_GOOD,
						 source_text=_SOURCE)
		bad = cap.grade(topic='database indexes', explanation=_BAD,
						source_text=_SOURCE)
		assert good['status'] == 'success' and bad['status'] == 'success'
		assert good['overall'] > bad['overall']
		assert good['coverage'] >= 0.4
		assert bad['coverage'] < good['coverage']
		assert bad['gaps']  # explicit weaknesses, never a bare number
		assert 'attempt_id' in good['attempt_id'] or good['attempt_id']

	def test_progress_trend(self, tmp_path):
		cap = _cap(tmp_path)
		cap.grade(topic='indexes', explanation=_BAD, source_text=_SOURCE)
		cap.grade(topic='indexes', explanation=_GOOD, source_text=_SOURCE)
		prog = cap.progress(topic='indexes')
		assert prog['attempts'] == 2
		assert prog['overall_trend'] is not None and prog['overall_trend'] > 0
		assert prog['best_overall'] >= prog['averages']['overall']

	def test_jargon_without_definition_flagged(self, tmp_path):
		cap = _cap(tmp_path)
		expl = ('The B-tree indexes composite columns so queries traverse '
				'nodes efficiently without scanning.')
		out = cap.grade(topic='indexes', explanation=expl, source_text=_SOURCE,
						save='false')
		assert out['status'] == 'success'
		assert 'attempt_id' not in out  # save=false
		assert any('jargon' in g for g in out['gaps'])

	def test_ai_feedback_layered(self, tmp_path):
		cap = _cap(tmp_path, ai_engine=lambda prompt: 'Re-explain B-tree walks simply.')
		out = cap.grade(topic='indexes', explanation=_GOOD, source_text=_SOURCE)
		assert out['ai_feedback'].startswith('Re-explain')

	def test_errors(self, tmp_path):
		import pytest
		from core.capability_support import CapabilityInputError

		cap = _cap(tmp_path)
		with pytest.raises(CapabilityInputError):
			cap.grade(topic='x', explanation='', source_text=_SOURCE)
		assert cap.grade(topic='x', explanation=_GOOD, source_text='')[
			'status'] in ('error', 'success')  # KB lookup may return something
		with pytest.raises(CapabilityInputError):
			cap.progress(topic='')
