# tests/ci/test_output_validator_think.py
"""Thinking-model output handling in the shared JSON extractor."""

from core.output_validator import _extract_json, _strip_think


class TestStripThink:
	def test_no_think_unchanged(self):
		assert _strip_think('{"a": 1}') == '{"a": 1}'

	def test_full_block_removed(self):
		text = '<think>reasoning here</think>\n{"a": 1}'
		assert _strip_think(text) == '{"a": 1}'

	def test_lone_closing_tag_stripped(self):
		# Some Ollama templates drop the opening tag (granite4.2 behaviour).
		text = 'reasoning without opener</think>\n{"a": 1}'
		assert _strip_think(text) == '{"a": 1}'

	def test_unclosed_block_dropped(self):
		assert _strip_think('answer <think>never closed') == 'answer'

	def test_last_closing_tag_wins(self):
		text = '<think>one</think>middle</think>\n{"a": 1}'
		assert _strip_think(text) == '{"a": 1}'


class TestExtractJsonWithThink:
	def test_granite_style_response_parses(self):
		text = (
			'Okay, I need to output {"ok": true, "answer": 42} exactly. '
			'Let me verify...</think>\n{"ok": true, "answer": 42}'
		)
		assert _extract_json(text) == {'ok': True, 'answer': 42}

	def test_standard_response_still_parses(self):
		assert _extract_json('{"a": 1}') == {'a': 1}
		assert _extract_json('prose {"a": 1} more') == {'a': 1}
