# tests/ci/test_sleep_log.py
"""Sleep log cap #213: duration computation, debt summary, proactive
source; SQLite + PG parity."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _day(offset):
	return (_dt.date.today() - _dt.timedelta(days=offset)).isoformat()


def _exercise(store):
	from core.sleep_log import SleepLogStore

	assert isinstance(store, SleepLogStore)
	# Overnight computation: 23:00 -> 06:30 next morning = 7.5h.
	e = store.log_sleep(sleep_date=_day(2), bedtime=f'{_day(3)}T23:00:00',
						wake=f'{_day(2)}T06:30:00', quality=4)
	assert e['duration_hours'] == 7.5
	# Wake clock time before bedtime clock time rolls a day inside the store
	# only when datetimes are earlier; here explicit datetimes already span.
	store.log_sleep(sleep_date=_day(1), hours=5.5, quality=2)
	store.log_sleep(sleep_date=_day(0), hours=8.0, quality=5)
	s = store.summary(days=7, target_hours=8.0)
	assert s['nights_logged'] == 3
	assert s['total_hours'] == 21.0
	assert s['avg_hours'] == 7.0
	assert s['avg_quality'] == round(11 / 3, 2)
	assert s['short_nights'] == 1
	assert s['sleep_debt_hours'] == 3.0  # 3*8 - 21
	assert store.delete_entry(e['id']) is True
	assert store.summary(days=7)['nights_logged'] == 2
	return store


class TestSleepLogStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.sleep_log import SleepLogStore

		store = _exercise(SleepLogStore(db_path=tmp_path / 's.db'))
		with pytest.raises(ValueError):
			store.log_sleep(hours=25)
		with pytest.raises(ValueError):
			store.log_sleep(hours=7, quality=9)
		with pytest.raises(ValueError):
			store.log_sleep(bedtime='not-a-datetime')
		with pytest.raises(ValueError):
			store.log_sleep(sleep_date='x')

	def test_pg_parity(self, pg_uri):
		from core.sleep_log import SleepLogStore

		_exercise(SleepLogStore(pg_uri=pg_uri))


class TestSleepLogCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.sleep_log import SleepLogCap
		from core.sleep_log import SleepLogStore

		cap = SleepLogCap(store=SleepLogStore(db_path=tmp_path / 's.db'))
		out = cap.log_sleep(sleep_date=_day(0), hours='6.5', quality='3')
		assert out['status'] == 'success'
		assert cap.log_sleep(hours='lots')['status'] == 'error'
		assert cap.log_sleep(hours='7', quality='9')['status'] == 'error'
		s = cap.summary(days='7')
		assert s['avg_hours'] == 6.5 and s['sleep_debt_hours'] == 1.5
		assert cap.recent(days='7')['count'] == 1
		assert cap.delete_entry(entry_id='missing')['status'] == 'error'

	def test_proactive_source(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from capabilities.proactive_scan import _default_sources
		from core.sleep_log import SleepLogStore

		store = SleepLogStore()
		for i in range(4):
			store.log_sleep(sleep_date=_day(i), hours=4.5)
		findings = _default_sources()['sleep']()
		kinds = {f['kind'] for f in findings}
		assert 'sleep_short_week' in kinds
		assert 'sleep_short_night' in kinds
