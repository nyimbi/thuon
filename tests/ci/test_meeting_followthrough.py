# tests/ci/test_meeting_followthrough.py
"""Meeting follow-through cap: actions, nudges, radar."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.meeting_followthrough import MeetingFollowthroughCap
	from core.meeting_followthrough import MeetingFollowthroughStore

	return MeetingFollowthroughCap(
		store=MeetingFollowthroughStore(db_path=tmp_path / 'ft.db'))


class TestMeetingFollowthroughCap:
	def test_actions_radar_and_nudge(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()

		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		cap.add_meeting(title='Weekly sync', date=iso(-7))
		a1 = cap.add_action(text='Send Q3 numbers', meeting='Weekly sync',
							owner='Ama', due_date=iso(-2))['action']
		cap.add_action(text='Book venue', meeting='Weekly sync',
					   due_date=iso(3))  # unowned, due soon
		cap.add_action(text='Far future thing', meeting='New Meeting',
					   owner='Kofi', due_date=iso(90))
		r = cap.radar(days='14')
		assert [a['text'] for a in r['overdue']] == ['Send Q3 numbers']
		assert r['overdue'][0]['meeting_title'] == 'Weekly sync'
		assert [a['text'] for a in r['due_soon']] == ['Book venue']
		assert r['unowned_count'] == 1

		n = cap.nudge(action_id=a1['id'])
		assert n['status'] == 'success' and n['reminded_count'] == 1
		assert 'Ama' in n['nudge_text'] and '2d ago' in n['nudge_text']
		n2 = cap.nudge(action_id=a1['id'])
		assert n2['reminded_count'] == 2

	def test_complete_removes_from_radar(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		past = (today - _dt.timedelta(days=1)).isoformat()
		a = cap.add_action(text='Late task', meeting='M', owner='Ama',
						   due_date=past)['action']
		assert cap.radar()['overdue_count'] == 1
		assert cap.complete_action(action_id=a['id'])['status'] == 'success'
		assert cap.radar()['overdue_count'] == 0
		assert cap.list_actions(status='done')['count'] == 1

	def test_new_meeting_created_by_title(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.add_action(text='Do thing', meeting='Brand New Meeting',
							 owner='Ama')
		assert out['action']['meeting_title'] == 'Brand New Meeting'
		assert out['action']['meeting_id']

	def test_nudge_notify_publishes_to_bus(self, tmp_path):
		from capabilities.meeting_followthrough import MeetingFollowthroughCap
		from core.meeting_followthrough import MeetingFollowthroughStore

		published = []

		class FakeBus:
			def publish(self, event='', title='', body='', url='', data=None):
				published.append({'event': event, 'title': title, 'body': body,
								  'url': url, 'data': data})

		cap = MeetingFollowthroughCap(
			store=MeetingFollowthroughStore(db_path=tmp_path / 'ft.db'),
			notification_bus=FakeBus())
		a = cap.add_action(text='Send numbers', meeting='Sync', owner='Ama',
						   due_date='2026-12-20')['action']
		quiet = cap.nudge(action_id=a['id'])
		assert quiet['notified'] is False and published == []
		loud = cap.nudge(action_id=a['id'], notify='true')
		assert loud['notified'] is True and loud['reminded_count'] == 2
		assert len(published) == 1
		assert published[0]['event'] == 'followthrough_nudge'
		assert 'Ama' in published[0]['body']
		assert published[0]['data']['action_id'] == a['id']

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_action(text='x', due_date='Friday')['status'] == 'error'
		assert cap.nudge(action_id='nope')['status'] == 'error'
		assert cap.complete_action(action_id='nope')['status'] == 'error'
		a = cap.add_action(text='Real task', meeting='M')['action']
		assert cap.complete_action(action_id=a['id'],
								   status='pending')['status'] == 'error'
