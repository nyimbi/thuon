# tests/ci/test_feedback_thresholds.py
"""Learned bid/no-bid gates derived from recorded outcomes."""

from core.feedback_store import FeedbackStore, _percentile
from core.rfp_tracker import RFPTracker


def _store(tmp_path) -> FeedbackStore:
	return FeedbackStore(db_path=tmp_path / 'feedback.db')


def _record(store: FeedbackStore, rows: list[tuple[float, str]], naics: str = '') -> None:
	for i, (score, outcome) in enumerate(rows):
		store.record_outcome(rfp_id=str(i), naics=naics, bid_score=score, outcome=outcome)


class TestScoreThresholds:
	def test_not_enough_samples(self, tmp_path):
		store = _store(tmp_path)
		_record(store, [(90, 'won'), (50, 'lost')])
		assert store.score_thresholds() is None

	def test_derives_from_won_and_lost_distribution(self, tmp_path):
		store = _store(tmp_path)
		_record(store, [(80, 'won'), (85, 'won'), (90, 'won'), (40, 'lost'), (60, 'lost')])

		result = store.score_thresholds()

		assert result == {
			'auto_go': 82.5,       # 25th percentile of [80, 85, 90]
			'auto_no_bid': 55.0,   # 75th percentile of [40, 60]
			'sample_size': 5,
			'win_pct': 60.0,
		}

	def test_clamps_to_sane_band(self, tmp_path):
		store = _store(tmp_path)
		_record(store, [(10, 'won'), (20, 'won'), (99, 'lost'), (98, 'lost'), (97, 'lost')])

		result = store.score_thresholds()

		assert result['auto_go'] == 70.0
		assert result['auto_no_bid'] == 60.0

	def test_no_bid_rows_excluded(self, tmp_path):
		store = _store(tmp_path)
		_record(store, [(90, 'won'), (85, 'won'), (80, 'won'), (50, 'lost'), (40, 'lost')])
		store.record_outcome(rfp_id='x', bid_score=5, outcome='no_bid')

		assert store.score_thresholds()['sample_size'] == 5

	def test_unscored_rows_do_not_drive_thresholds(self, tmp_path):
		store = _store(tmp_path)
		_record(store, [(90, 'won'), (85, 'won'), (80, 'won'), (50, 'lost'), (40, 'lost')])
		for i in range(6):
			store.record_outcome(rfp_id=f'unscored{i}', bid_score=0.0, outcome='lost')

		assert store.score_thresholds()['auto_go'] == 82.5

	def test_naics_filter(self, tmp_path):
		store = _store(tmp_path)
		_record(store, [(90, 'won'), (85, 'won'), (80, 'won'), (50, 'lost'), (40, 'lost')], naics='111')
		_record(store, [(95, 'won'), (30, 'lost')], naics='222')

		assert store.score_thresholds(naics='111')['sample_size'] == 5
		assert store.score_thresholds(naics='222') is None

	def test_no_wins_returns_none(self, tmp_path):
		store = _store(tmp_path)
		_record(store, [(50, 'lost')] * 6)
		assert store.score_thresholds() is None


class TestCheckpointUsesLearnedThresholds:
	def test_suggest_action_uses_learned_gates(self, tmp_path, monkeypatch):
		from core import feedback_store as fs_module

		store = _store(tmp_path)
		_record(store, [(80, 'won'), (85, 'won'), (90, 'won'), (40, 'lost'), (60, 'lost')])
		monkeypatch.setattr(fs_module, 'get_feedback_store', lambda: store)

		tracker = RFPTracker(store_path=tmp_path / 'rfp.json')
		record = tracker.create(title='T', issuer='I', summary='S', bid_score=83)

		suggestion = tracker.suggest_checkpoint_action(record.id)

		assert suggestion['thresholds'] == {'auto_go': 82.5, 'auto_no_bid': 55.0}
		assert suggestion['action'] == 'auto-go'


def test_percentile_interpolates():
	assert _percentile([10.0], 0.5) == 10.0
	assert _percentile([0.0, 10.0], 0.25) == 2.5
	assert _percentile([0.0, 10.0], 0.75) == 7.5
