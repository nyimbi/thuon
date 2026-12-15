# capabilities/recording_to_notes.py
"""Recording to notes: audio → transcript → actions → follow-ups.

One-shot glue per the plan: transcribe with the local Cohere model
(core.transcribe, injectable here), extract actions/decisions/
commitments with action_extract, then file actions+commitments as
meeting_followthrough items under a meeting titled after the
recording. `process_text` runs the same pipeline over an existing
transcript (voice note already transcribed, pasted notes).
"""

import datetime as _dt
from pathlib import Path

from core.capability_support import clamp, require_text
from core.recording_to_notes import RecordingNotesStore, resolve_due


def _default_transcribe(path: str) -> str:
	from core.transcribe import transcribe_file

	out = transcribe_file(path)
	if isinstance(out, dict):
		return str(out.get('text') or '')
	return str(out or '')


class RecordingToNotesCap:
	def __init__(self, store: RecordingNotesStore | None = None,
				 transcriber=None, followthrough_store=None, ai_engine=None):
		self._store = store or RecordingNotesStore()
		self._transcriber = transcriber or _default_transcribe
		self._followthrough_store = followthrough_store
		self._ai_engine = ai_engine

	def _followthrough(self):
		if self._followthrough_store is not None:
			return self._followthrough_store
		from core.meeting_followthrough import MeetingFollowthroughStore

		return MeetingFollowthroughStore()

	def _extract(self, text: str) -> dict:
		from capabilities.action_extract import ActionExtractCap

		out = ActionExtractCap(ai_engine=self._ai_engine).extract(text=text)
		return out if isinstance(out, dict) else {}

	def _pipeline(self, title: str, transcript: str, audio_path: str,
				  create_tasks: bool) -> dict:
		extracted = self._extract(transcript)
		actions = extracted.get('actions') or []
		commitments = extracted.get('commitments') or []
		decisions = extracted.get('decisions') or []
		meeting_id = ''
		filed = 0
		if create_tasks and (actions or commitments):
			ft = self._followthrough()
			meeting = ft.add_meeting(title, meeting_date=_dt.date.today().isoformat())
			meeting_id = str(meeting['id'])
			for item in list(actions) + list(commitments):
				ft.add_action(str(item.get('text') or ''),
							  meeting_id=meeting_id,
							  meeting_title=title,
							  owner=str(item.get('owner') or ''),
							  due_date=resolve_due(str(item.get('due') or '')))
				filed += 1
		row = self._store.record_processing(
			title, audio_path, transcript, meeting_id,
			len(actions), len(decisions), len(commitments))
		return {'status': 'success', 'recording_id': row['id'],
				'title': title, 'meeting_id': meeting_id,
				'actions': actions, 'decisions': decisions,
				'commitments': commitments, 'tasks_filed': filed,
				'extraction_source': extracted.get('source', 'heuristic')}

	def process_recording(self, audio_path: str = '', title: str = '',
						  create_tasks: str = 'true') -> dict:
		require_text(audio_path=audio_path)
		path = Path(str(audio_path)).expanduser()
		if not path.is_file():
			return {'status': 'error', 'error': f'audio file not found: {audio_path}'}
		try:
			transcript = str(self._transcriber(str(path)) or '').strip()
		except Exception as exc:
			return {'status': 'error', 'error': f'transcription failed: {exc}'}
		if not transcript:
			return {'status': 'error', 'error': 'transcription returned no text'}
		resolved_title = str(title or path.stem or 'Recording').strip()[:300]
		return self._pipeline(resolved_title, transcript, str(path),
							  str(create_tasks or '').strip().lower()
							  in ('true', '1', 'yes'))

	def process_text(self, transcript: str = '', title: str = 'Voice note',
					 create_tasks: str = 'true') -> dict:
		require_text(transcript=transcript)
		return self._pipeline(str(title or 'Voice note'), str(transcript), '',
							  str(create_tasks or '').strip().lower()
							  in ('true', '1', 'yes'))

	def list_recordings(self, limit: str = '50') -> dict:
		items = self._store.recordings(
			limit=int(clamp(limit, 1, 10000, default=50)))
		return {'status': 'success', 'count': len(items), 'recordings': items}

	def get_recording(self, recording_id: str = '') -> dict:
		require_text(recording_id=recording_id)
		row = self._store.get_recording(recording_id)
		if row is None:
			return {'status': 'error',
					'error': f'unknown recording_id: {recording_id}'}
		return {'status': 'success', 'recording': row}


CAPABILITIES: dict[str, dict] = {
	'recording_to_notes': {
		'description': 'Recording to notes: transcribes audio locally (Cohere Transcribe 2 Nano), extracts actions/decisions/commitments, archives the transcript, and files follow-ups into meeting_followthrough.',
		'method': 'list_recordings',
		'params': [{'name': 'limit', 'type': 'str', 'required': False, 'default': '50'}],
		'deps': [],
		'module': 'capabilities.recording_to_notes',
		'class': 'RecordingToNotesCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'process_recording': 'write', 'process_text': 'write'},
	},
}
