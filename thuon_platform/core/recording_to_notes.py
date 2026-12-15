# core/recording_to_notes.py
"""Recording-to-notes store: processed recordings + transcript archive.

The glue (capabilities/recording_to_notes.py) transcribes audio
with the local Cohere model, extracts actions/decisions with
action_extract, and files follow-ups via meeting_followthrough.
This store only archives the processing record: which file, what
transcript, how many actions/decisions/commitments came out.
Dual-backend: embedded PG (recordings schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()


def resolve_due(due_text: str, today: _dt.date | None = None) -> str:
	"""Map extractor due phrases to ISO dates ('' when unresolvable)."""
	today = today or _dt.date.today()
	text = str(due_text or '').strip().lower()
	if not text:
		return ''
	try:
		return _dt.date.fromisoformat(text[:10]).isoformat()
	except ValueError:
		pass
	if 'tomorrow' in text:
		return (today + _dt.timedelta(days=1)).isoformat()
	if 'end of day' in text or text == 'today':
		return today.isoformat()
	if 'next week' in text:
		return (today + _dt.timedelta(days=7)).isoformat()
	if 'end of week' in text:
		friday = today + _dt.timedelta(days=(4 - today.weekday()) % 7)
		return friday.isoformat()
	return ''


class RecordingNotesStore(PgDualMixin):
	_pg_schema = 'recordings'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'recordings.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS processed (id TEXT PRIMARY KEY, '
					"title TEXT NOT NULL, audio_path TEXT NOT NULL DEFAULT '', "
					"transcript TEXT NOT NULL DEFAULT '', meeting_id TEXT NOT NULL DEFAULT '', "
					'actions_count INTEGER NOT NULL DEFAULT 0, '
					'decisions_count INTEGER NOT NULL DEFAULT 0, '
					'commitments_count INTEGER NOT NULL DEFAULT 0, '
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['processed'], 'processed', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS processed (id TEXT PRIMARY KEY, '
					"title TEXT NOT NULL, audio_path TEXT NOT NULL DEFAULT '', "
					"transcript TEXT NOT NULL DEFAULT '', meeting_id TEXT NOT NULL DEFAULT '', "
					'actions_count INTEGER NOT NULL DEFAULT 0, '
					'decisions_count INTEGER NOT NULL DEFAULT 0, '
					'commitments_count INTEGER NOT NULL DEFAULT 0, '
					'created_at REAL NOT NULL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def record_processing(self, title: str, audio_path: str, transcript: str,
						  meeting_id: str, actions: int, decisions: int,
						  commitments: int) -> dict:
		rid = uuid.uuid4().hex[:12]
		row = {'id': rid, 'title': str(title or '')[:300],
			   'audio_path': str(audio_path or '')[:1000],
			   'transcript': str(transcript or '')[:50000],
			   'meeting_id': str(meeting_id or ''),
			   'actions_count': int(actions), 'decisions_count': int(decisions),
			   'commitments_count': int(commitments), 'created_at': time.time()}
		sql = ('INSERT INTO processed (id, title, audio_path, transcript, meeting_id, '
			   'actions_count, decisions_count, commitments_count, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO processed (id, title, audio_path, transcript, meeting_id, '
			   'actions_count, decisions_count, commitments_count, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def recordings(self, limit: int = 50) -> list[dict]:
		ph = '%s' if self._pg else '?'
		return self._query(
			f'SELECT id, title, audio_path, meeting_id, actions_count, '
			f'decisions_count, commitments_count, created_at FROM processed '
			f'ORDER BY created_at DESC LIMIT {ph}',
			f'SELECT id, title, audio_path, meeting_id, actions_count, '
			f'decisions_count, commitments_count, created_at FROM processed '
			f'ORDER BY created_at DESC LIMIT {ph}',
			(int(limit),))

	def get_recording(self, recording_id: str) -> dict | None:
		ph = '%s' if self._pg else '?'
		rows = self._query(f'SELECT * FROM processed WHERE id = {ph}',
						   f'SELECT * FROM processed WHERE id = {ph}',
						   (str(recording_id or ''),))
		return rows[0] if rows else None
