# tests/ci/test_win_strategy_feedback.py
"""Win/loss feedback closes the loop into win-strategy generation."""

import json

from capabilities.rfp_win_strategy_builder import RFPWinStrategyBuilder, _historical_score
from core.feedback_store import FeedbackStore

_PAYLOAD = {
	'win_themes': [
		{'theme': 'Lowest price', 'headline': 'We are the cheapest option'},
		{'theme': 'Compliance excellence', 'headline': 'Zero findings on every audit'},
	],
	'solution_outline': {},
	'executive_summary_blueprint': 'blueprint',
	'discriminators': [],
	'pricing_strategy_hint': '',
}


class _FakeAI:
	def __init__(self, payload: dict):
		self.payload = payload
		self.prompts: list[str] = []

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.prompts.append(prompt)
		return json.dumps(self.payload)


def _store(tmp_path) -> FeedbackStore:
	return FeedbackStore(db_path=tmp_path / 'feedback.db')


class TestWinThemeWeighting:
	def test_winning_theme_is_weighted_up(self, tmp_path):
		store = _store(tmp_path)
		store.record_outcome(rfp_id='1', naics='541511', win_themes=['compliance excellence'], outcome='won')
		store.record_outcome(rfp_id='2', naics='541511', win_themes=['lowest price'], outcome='lost')

		ai = _FakeAI(_PAYLOAD)
		builder = RFPWinStrategyBuilder(ai, feedback_store=store)
		result = builder.build_strategy(rfp_title='Test RFP', naics='541511')

		assert result['historical_win_themes_considered'] == ['compliance excellence']
		assert result['win_themes'][0]['theme'] == 'Compliance excellence'
		assert 'Historically winning themes' in ai.prompts[0]

	def test_no_history_leaves_order_unchanged(self, tmp_path):
		ai = _FakeAI(_PAYLOAD)
		builder = RFPWinStrategyBuilder(ai, feedback_store=_store(tmp_path))
		result = builder.build_strategy(rfp_title='Test RFP')

		assert result['historical_win_themes_considered'] == []
		assert [t['theme'] for t in result['win_themes']] == ['Lowest price', 'Compliance excellence']
		assert 'Historically winning themes' not in ai.prompts[0]

	def test_naics_scopes_history(self, tmp_path):
		store = _store(tmp_path)
		store.record_outcome(rfp_id='1', naics='541511', win_themes=['compliance excellence'], outcome='won')

		ai = _FakeAI(_PAYLOAD)
		builder = RFPWinStrategyBuilder(ai, feedback_store=store)
		result = builder.build_strategy(naics='999999')

		assert result['historical_win_themes_considered'] == []


def test_historical_score_exact_and_overlap():
	assert _historical_score('Compliance excellence', ['compliance excellence']) == 2
	assert _historical_score('Security readiness program', ['cyber security readiness']) == 1
	# One shared word is deliberately not enough to count as support.
	assert _historical_score('Proven compliance record', ['compliance excellence']) == 0
	assert _historical_score('Lowest price', ['compliance excellence']) == 0
