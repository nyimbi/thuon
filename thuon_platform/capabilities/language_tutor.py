# capabilities/language_tutor.py
"""Language tutor: vocabulary mastery + deterministic quizzes.

Quiz options are word ids (the correct option is the word itself);
`submit_answers` takes ``word_id=chosen_option_id,word_id=chosen_id``
and applies mastery progression via the store. Same inputs (pool +
seed date) reproduce the same quiz — no randomness at runtime.
"""

from core.capability_support import clamp, require_text
from core.language_tutor import LanguageTutorStore


class LanguageTutorCap:
	def __init__(self, store: LanguageTutorStore | None = None):
		self._store = store or LanguageTutorStore()

	def add_word(self, language: str = '', term: str = '', translation: str = '',
				 pronunciation: str = '', example: str = '', level: str = 'A1') -> dict:
		require_text(language=language, term=term, translation=translation)
		try:
			row = self._store.add_word(language, term, translation,
									   pronunciation=pronunciation,
									   example=example, level=level)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'word': row}

	def list_words(self, language: str = '', mastery: str = '') -> dict:
		m = None
		if str(mastery or '').strip() != '':
			try:
				m = int(clamp(mastery, 0, 3, default=0))
			except (ValueError, TypeError):
				return {'status': 'error', 'error': 'mastery must be 0-3'}
		items = self._store.words(language, mastery=m)
		return {'status': 'success', 'count': len(items), 'words': items}

	def due_words(self, language: str = '', limit: str = '10') -> dict:
		items = self._store.due_words(
			language, limit=int(clamp(limit, 1, 500, default=10)))
		return {'status': 'success', 'count': len(items), 'words': items}

	def quiz(self, language: str = '', n: str = '5', seed: str = '') -> dict:
		questions = self._store.build_quiz(
			language, n=int(clamp(n, 1, 100, default=5)), seed=seed)
		if not questions:
			return {'status': 'error',
					'error': 'no vocabulary yet (add words first)'}
		return {'status': 'success', 'count': len(questions),
				'questions': questions}

	def submit_answers(self, answers: str = '') -> dict:
		pairs = []
		for part in str(answers or '').split(','):
			part = part.strip()
			if not part:
				continue
			if '=' not in part:
				return {'status': 'error',
						'error': 'answers must be word_id=chosen_option_id pairs'}
			word_id, chosen = [p.strip() for p in part.split('=', 1)]
			pairs.append((word_id, chosen))
		if not pairs:
			return {'status': 'error', 'error': 'no answers supplied'}
		results = []
		correct_count = 0
		for word_id, chosen in pairs:
			try:
				row = self._store.record_answer(word_id, correct=(chosen == word_id))
			except ValueError as exc:
				return {'status': 'error', 'error': str(exc)}
			ok = chosen == word_id
			correct_count += 1 if ok else 0
			results.append({'word_id': word_id, 'term': row.get('term'),
							'correct': ok, 'mastery': row.get('mastery')})
		return {'status': 'success', 'score': f'{correct_count}/{len(pairs)}',
				'correct_count': correct_count, 'results': results}

	def set_goal(self, language: str = '', daily_goal: str = '10',
				 level: str = 'A1') -> dict:
		require_text(language=language)
		try:
			goal = self._store.set_goal(
				language, daily_goal=int(clamp(daily_goal, 1, 1000, default=10)),
				level=level)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'goal': goal}

	def progress(self, language: str = '') -> dict:
		return {'status': 'success', **self._store.progress(language)}


CAPABILITIES: dict[str, dict] = {
	'language_tutor': {
		'description': 'Language tutor: target-language vocabulary with mastery progression (new→mastered), deterministic multiple-choice quizzes, due-word practice lists and daily goals.',
		'method': 'progress',
		'params': [{'name': 'language', 'type': 'str', 'required': False, 'default': ''}],
		'deps': [],
		'module': 'capabilities.language_tutor',
		'class': 'LanguageTutorCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_word': 'write', 'submit_answers': 'write',
						   'set_goal': 'write'},
	},
}
