# tests/ci/test_recording_to_notes.py
"""Recording-to-notes cap: transcribe→extract→file follow-ups glue."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))

_TRANSCRIPT = (
	'Weekly sync notes.\n'
	'- Platini will send the Q3 numbers tomorrow\n'
	'Ama will book the venue for the offsite end of week\n'
	'We decided to ship the beta on Friday\n'
	'I will draft the launch announcement by end of day\n'
	'Random background chatter about lunch plans today'
)


def _cap(tmp_path, transcriber=None):
	from capabilities.recording_to_notes import RecordingToNotesCap
	from core.meeting_followthrough import MeetingFollowthroughStore
	from core.recording_to_notes import RecordingNotesStore

	return RecordingToNotesCap(
		store=RecordingNotesStore(db_path=tmp_path / 'recordings.db'),
		transcriber=transcriber or (lambda p: _TRANSCRIPT),
		followthrough_store=MeetingFollowthroughStore(
			db_path=tmp_path / 'ft.db'))


class TestRecordingToNotesCap:
	def test_process_text_files_followups(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.process_text(transcript=_TRANSCRIPT, title='Weekly sync')
		assert out['status'] == 'success'
		assert out['tasks_filed'] >= 2
		assert out['decisions'] and 'ship the beta' in out['decisions'][0]['text']
		ft = cap._followthrough()
		actions = ft.actions(status='open')
		texts = [a['text'] for a in actions]
		assert any('Q3 numbers' in t for t in texts)
		# Relative due 'tomorrow' resolves to an ISO date.
		q3 = next(a for a in actions if 'Q3 numbers' in a['text'])
		expect = (_dt.date.today() + _dt.timedelta(days=1)).isoformat()
		assert q3['due_date'] == expect
		assert q3['meeting_title'] == 'Weekly sync'

	def test_process_recording_with_fake_transcriber(self, tmp_path):
		cap = _cap(tmp_path)
		audio = tmp_path / 'meeting.wav'
		audio.write_bytes(b'RIFFfake')
		out = cap.process_recording(audio_path=str(audio), title='Sync')
		assert out['status'] == 'success' and out['recording_id']
		rec = cap.get_recording(recording_id=out['recording_id'])
		assert rec['recording']['transcript'] == _TRANSCRIPT

	def test_create_tasks_false_keeps_extraction_only(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.process_text(transcript=_TRANSCRIPT, title='Sync',
							   create_tasks='false')
		assert out['tasks_filed'] == 0 and out['meeting_id'] == ''
		assert cap._followthrough().actions(status='open') == []

	def test_errors(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.process_recording(audio_path=str(tmp_path / 'nope.wav'))[
			'status'] == 'error'
		boom = _cap(tmp_path, transcriber=lambda p: (_ for _ in ()).throw(
			RuntimeError('model unavailable')))
		audio = tmp_path / 'a.wav'
		audio.write_bytes(b'x')
		assert boom.process_recording(audio_path=str(audio))['status'] == 'error'
		empty = _cap(tmp_path, transcriber=lambda p: '  ')
		assert empty.process_recording(audio_path=str(audio))['status'] == 'error'
		assert cap.get_recording(recording_id='nope')['status'] == 'error'
