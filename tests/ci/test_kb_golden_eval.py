# tests/ci/test_kb_golden_eval.py
"""Tests for scripts/kb_golden_eval.py (synthetic chunks, no live KB)."""
import importlib.util
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))

_spec = importlib.util.spec_from_file_location(
	'kb_golden_eval',
	os.path.join(os.path.dirname(__file__), '../../scripts/kb_golden_eval.py'))
golden = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(golden)


class TestGoldenEval:
	def test_evaluate_measures_recall_and_context_lift(self):
		long_text = ('Ada Example leads the team. ' * 30
					 + 'Ada Example is the CEO of Acme Labs and announced today.')
		chunks = [
			{'text': '# Quarterly Review\nAda Example leads the team. '
					 'Revenue grew steadily all quarter long.',
			 'source': 'reports/q3.md', 'id': 'c1'},
			{'text': long_text, 'source': 'reports/people.md', 'id': 'c2'},
		]
		questions = golden.build_questions(chunks, n_retrieval=1, n_context=1)
		assert len(questions) == 2

		def retrieve(q):
			return [{'text': c['text'], 'source': c['source'],
					 'chunk_id': c['id']} for c in chunks]

		def after_ctx(q, results):
			# Simulate certified-relation injection surfacing full text.
			return ('\n'.join(str(r['text']) for r in results)
					+ ' Ada Example ceo_of Acme Labs')

		out = golden.evaluate(questions, retrieve, after_ctx)
		assert out['recall_at_k'] == 1.0
		assert out['mrr'] == 0.75  # ranks 1 and 2 over the two questions
		assert out['evidence_after'] >= out['evidence_before']
		# Context question: triple sits past the 700-char truncation, so
		# only the injected context carries it.
		assert out['context_evidence_before'] == 0.0
		assert out['context_evidence_after'] == 1.0

	def test_clean_relation_filters_pronouns(self):
		assert not golden._clean_relation('Where', 'is_a', 'gold I gave to thee')
		assert not golden._clean_relation('Ada Example', 'ceo_of', 'lowercase co')
		assert golden._clean_relation('Ada Example', 'ceo_of', 'Acme Labs')

	def test_norm_collapses_whitespace(self):
		assert golden._norm('Ada  Example\nceo_of Acme') == 'ada example ceo_of acme'
