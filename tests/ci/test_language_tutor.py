# tests/ci/test_language_tutor.py
"""Language tutor cap: vocab mastery, deterministic quizzes, grading."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))

_WORDS = [('bonjour', 'hello'), ('merci', 'thank you'), ('chat', 'cat'),
		  ('chien', 'dog'), ('maison', 'house'), ('livre', 'book')]


def _cap(tmp_path):
	from capabilities.language_tutor import LanguageTutorCap
	from core.language_tutor import LanguageTutorStore

	cap = LanguageTutorCap(store=LanguageTutorStore(db_path=tmp_path / 'lang.db'))
	for term, tr in _WORDS:
		assert cap.add_word(language='fr', term=term, translation=tr)['status'] == 'success'
	return cap


class TestLanguageTutorCap:
	def test_quiz_is_deterministic_and_gradable(self, tmp_path):
		cap = _cap(tmp_path)
		q1 = cap.quiz(language='fr', n='4', seed='2026-12-16')
		q2 = cap.quiz(language='fr', n='4', seed='2026-12-16')
		assert q1['status'] == 'success' and q1['questions'] == q2['questions']
		for q in q1['questions']:
			assert q['word_id'] in q['options']
			assert len(q['options']) == 4
		# Answer first correctly, rest wrong (pick a distractor).
		answers = []
		for q in q1['questions']:
			chosen = q['word_id'] if len(answers) == 0 else next(
				o for o in q['options'] if o != q['word_id'])
			answers.append(f"{q['word_id']}={chosen}")
		out = cap.submit_answers(answers=','.join(answers))
		assert out['status'] == 'success' and out['score'] == '1/4'
		words = {w['term']: w for w in cap.list_words(language='fr')['words']}
		first_term = q1['questions'][0]['term']
		assert words[first_term]['mastery'] == 1  # correct promoted
		second_term = q1['questions'][1]['term']
		assert words[second_term]['mastery'] == 0  # wrong stays floored

	def test_mastery_progression_and_demotion(self, tmp_path):
		cap = _cap(tmp_path)
		wid = cap.list_words(language='fr')['words'][0]['id']
		for expected in (1, 2, 3, 3):  # caps at mastered
			out = cap.submit_answers(answers=f'{wid}={wid}')
			assert out['results'][0]['mastery'] == expected
		out = cap.submit_answers(answers=f'{wid}=wrong-option')
		assert out['results'][0]['mastery'] == 2  # demoted

	def test_due_words_ordering_and_progress(self, tmp_path):
		cap = _cap(tmp_path)
		cap.set_goal(language='fr', daily_goal='5', level='A2')
		due = cap.due_words(language='fr', limit='3')
		assert due['count'] == 3 and all(w['mastery'] == 0 for w in due['words'])
		prog = cap.progress(language='fr')
		assert prog['total'] == 6 and prog['by_mastery'][0] == 6
		assert prog['goal']['language'] == 'fr' and prog['goal']['daily_goal'] == 5

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_word(language='fr', term='bonjour',
							translation='hi')['status'] == 'error'  # duplicate
		import pytest
		from core.capability_support import CapabilityInputError

		with pytest.raises(CapabilityInputError):
			cap.add_word(language='', term='x', translation='y')
		assert cap.quiz(language='de')['status'] == 'error'  # no German vocab
		assert cap.submit_answers(answers='no-equals-here')['status'] == 'error'
		assert cap.submit_answers(answers='')['status'] == 'error'
		assert cap.submit_answers(answers='nope=nope')['status'] == 'error'
