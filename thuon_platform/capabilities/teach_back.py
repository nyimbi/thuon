# capabilities/teach_back.py
"""Teach-back: grade a spoken/typed explanation (Feynman technique).

Source material comes from the caller, or is retrieved from the KB
by topic (notebook hybrid retrieval). Scoring is the deterministic
core/teach_back.grade_explanation; when an ai_engine is injected,
its critique is attached as `ai_feedback` (best-effort, never
replacing the deterministic grade).
"""

from core.capability_support import clamp, require_text
from core.teach_back import TeachBackStore, grade_explanation


class TeachBackCap:
	def __init__(self, store: TeachBackStore | None = None, ai_engine=None):
		self._store = store or TeachBackStore()
		self.ai_engine = ai_engine

	def _source_from_kb(self, topic: str) -> str:
		from capabilities.kb_query import KbQueryCap

		hits = KbQueryCap().search(query=topic, limit=6, mode='hybrid')
		results = hits.get('results') or []
		return '\n\n'.join(str(r.get('text') or '') for r in results)

	def _ai_feedback(self, topic: str, explanation: str, grade: dict) -> str:
		if self.ai_engine is None:
			return ''
		prompt = (
			f'Feynman check: the user explained "{topic}" as follows:\n\n'
			f'{str(explanation)[:3000]}\n\n'
			f'Deterministic grade: coverage={grade["coverage"]}, '
			f'jargon={grade["jargon_score"]}, structure={grade["structure"]}, '
			f'gaps={grade["gaps"]}. In 3-4 sentences, say what to re-explain '
			'and how. Plain language, no scores.')
		try:
			out = self.ai_engine(prompt) if callable(self.ai_engine) else \
				self.ai_engine.generate(prompt)
			return str(out or '').strip()[:2000]
		except Exception:
			return ''

	def grade(self, topic: str = '', explanation: str = '', source_text: str = '',
			  save: str = 'true') -> dict:
		require_text(topic=topic, explanation=explanation)
		source = str(source_text or '').strip()
		source_origin = 'provided'
		if not source:
			try:
				source = self._source_from_kb(str(topic))
				source_origin = 'kb'
			except Exception as exc:
				return {'status': 'error',
						'error': f'no source material (KB lookup failed: {exc}); pass source_text'}
		if not source:
			return {'status': 'error',
					'error': 'no source material found for topic; pass source_text'}
		try:
			grade = grade_explanation(str(topic), str(explanation), source)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		out = {'status': 'success', 'source_origin': source_origin, **grade}
		feedback = self._ai_feedback(str(topic), str(explanation), grade)
		if feedback:
			out['ai_feedback'] = feedback
		if str(save or '').strip().lower() in ('true', '1', 'yes'):
			row = self._store.record_attempt(grade, str(explanation), source)
			out['attempt_id'] = row['id']
		return out

	def list_attempts(self, topic: str = '', limit: str = '50') -> dict:
		items = self._store.attempts(
			topic, limit=int(clamp(limit, 1, 10000, default=50)))
		return {'status': 'success', 'count': len(items), 'attempts': items}

	def progress(self, topic: str = '') -> dict:
		require_text(topic=topic)
		return {'status': 'success', **self._store.progress(str(topic))}


CAPABILITIES: dict[str, dict] = {
	'teach_back': {
		'description': 'Teach-back (Feynman): grade a spoken/typed explanation of a topic against source material (provided or retrieved from the KB) — concept coverage, undefined jargon, structure; attempts and per-topic progress persisted.',
		'method': 'grade',
		'params': [{'name': 'topic', 'type': 'str', 'required': True, 'default': ''},
				   {'name': 'explanation', 'type': 'str', 'required': True, 'default': ''},
				   {'name': 'source_text', 'type': 'str', 'required': False, 'default': ''},
				   {'name': 'save', 'type': 'str', 'required': False, 'default': 'true'}],
		'deps': [],
		'module': 'capabilities.teach_back',
		'class': 'TeachBackCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'grade': 'write'},
	},
}
