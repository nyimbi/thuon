# core/chat_store.py
"""
Server-side chat organisation: projects, conversations, attachments.

A project groups conversations and uploaded files and carries standing
instructions that are injected into the chat system prompt. Attachment
text (txt/md/csv/json, PDF, DOCX, XLSX, PPTX) is extracted at upload time
and injected as context (budgeted) on subsequent chat turns.

Storage: SQLite at data/chat_store.db (or $THUON_CHAT_DATA_DIR), files
under data/chat_attachments/<project_id>/.
"""

import hashlib
import io
import json
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

_LOCK = threading.RLock()  # reentrant: append_message holds it across _modify
_TEXT_SUFFIXES = {'.txt', '.md', '.csv', '.json', '.xml', '.html', '.htm',
                  '.py', '.yaml', '.yml', '.log', '.ini', '.toml'}
_MAX_EXTRACT_CHARS = 120_000


def data_dir() -> Path:
	import os
	env = os.environ.get('THUON_CHAT_DATA_DIR', '').strip()
	if env:
		return Path(env).expanduser()
	return Path(__file__).resolve().parent.parent / 'data'


def _new_id(prefix: str) -> str:
	return f'{prefix}-{uuid.uuid4().hex[:12]}'


def extract_text(filename: str, blob: bytes) -> tuple[str, bool]:
	"""Return (text, extracted_ok). Best-effort extraction by file type."""
	suffix = Path(filename or '').suffix.lower()
	try:
		if suffix in _TEXT_SUFFIXES:
			return blob.decode('utf-8', errors='replace')[:_MAX_EXTRACT_CHARS], True
		if suffix == '.pdf':
			from pypdf import PdfReader
			reader = PdfReader(io.BytesIO(blob))
			text = '\n\n'.join((page.extract_text() or '') for page in reader.pages)
			return text[:_MAX_EXTRACT_CHARS], True
		if suffix == '.docx':
			from docx import Document
			doc = Document(io.BytesIO(blob))
			parts = [p.text for p in doc.paragraphs if p.text.strip()]
			for table in doc.tables:
				for row in table.rows:
					parts.append(' | '.join(cell.text.strip() for cell in row.cells))
			return '\n\n'.join(parts)[:_MAX_EXTRACT_CHARS], True
		if suffix == '.xlsx':
			from openpyxl import load_workbook
			wb = load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
			parts: list[str] = []
			for ws in wb.worksheets[:10]:
				parts.append(f'## Sheet: {ws.title}')
				for row in ws.iter_rows(max_row=200, values_only=True):
					cells = ['' if c is None else str(c) for c in row]
					if any(cells):
						parts.append(' | '.join(cells))
			return '\n\n'.join(parts)[:_MAX_EXTRACT_CHARS], True
		if suffix == '.pptx':
			from pptx import Presentation
			prs = Presentation(io.BytesIO(blob))
			parts: list[str] = []
			for slide in prs.slides:
				for shape in slide.shapes:
					frame = getattr(shape, 'text_frame', None)
					if frame is not None and frame.text.strip():
						parts.append(frame.text.strip())
			return '\n\n'.join(parts)[:_MAX_EXTRACT_CHARS], True
	except Exception:
		return '', False
	return '', False


class ChatStore:
	"""Chat/projects/runs store. Dual-backend: embedded PG by default
	in production (no explicit db_path, PG available, no data-dir env
	override) with native PG SQL; SQLite for explicit paths."""

	def __init__(self, db_path: Path | None = None, attachments_dir: Path | None = None,
				 pg_uri: str | None = None, runtime=None):
		root = data_dir()
		self.db_path = Path(db_path) if db_path else root / 'chat_store.db'
		self.attachments_dir = Path(attachments_dir) if attachments_dir else root / 'chat_attachments'
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self.attachments_dir.mkdir(parents=True, exist_ok=True)
		self._pg_uri = pg_uri
		self._runtime = runtime
		if pg_uri is None and runtime is None and db_path is None:
			import os as _os

			if (not _os.environ.get('THUON_DATA_DIR')
					and not _os.environ.get('THUON_CHAT_DATA_DIR')):
				from core.pg_runtime import get_pg_runtime, pg_enabled

				if pg_enabled():
					self._runtime = get_pg_runtime()
		self._pg = self._pg_uri is not None or self._runtime is not None
		self._is_default_pg = self._pg and pg_uri is None and db_path is None
		if self._pg:
			self._init_pg_schema()
			if self._is_default_pg:
				self._import_legacy_sqlite()
		else:
			self._init_schema()

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('ChatStore: PG mode without uri/runtime')
		return psycopg.connect(uri)

	def _import_legacy_sqlite(self) -> int:
		"""One-time copy of all tables from legacy chat_store.db when
		the PG projects table is empty (attachment files stay put)."""
		if not self.db_path.exists():
			return 0
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute('SELECT COUNT(*) FROM projects')
			row = cur.fetchone()
			if row and int(row[0]) > 0:
				return 0
		sconn = sqlite3.connect(str(self.db_path))
		sconn.row_factory = sqlite3.Row
		total = 0
		try:
			with self._pg_connect() as conn, conn.cursor() as cur:
				for table in ('projects', 'conversations', 'attachments', 'artifacts',
							  'capability_runs', 'ollama_usage_events'):
					try:
						rows = [dict(r) for r in sconn.execute(f'SELECT * FROM {table}').fetchall()]
					except sqlite3.Error:
						continue
					for d in rows:
						from typing import Any, cast

						cols = list(d.keys())
						placeholders = ', '.join(['%s'] * len(cols))
						cur.execute(
							cast(Any, f'INSERT INTO {table} ({", ".join(cols)}) VALUES ({placeholders}) '
							'ON CONFLICT (id) DO NOTHING'),
							tuple(d[c] for c in cols))
						total += 1
				conn.commit()
		finally:
			sconn.close()
		return total

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	# -- backend helpers (native SQL per backend; no translation) ----------

	def _query(self, sqlite_sql: str, pg_sql: str, params=()) -> list[dict]:
		if self._pg:
			from typing import Any, cast

			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				cur.execute(cast(Any, pg_sql), params)
				return [dict(r) for r in cur.fetchall()]
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(sqlite_sql, params).fetchall()]

	def _query_one(self, sqlite_sql: str, pg_sql: str, params=()) -> dict | None:
		rows = self._query(sqlite_sql, pg_sql, params)
		return rows[0] if rows else None

	def _modify(self, sqlite_sql: str, pg_sql: str, params=()) -> int:
		if self._pg:
			from typing import Any, cast

			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(cast(Any, pg_sql), params)
				affected = cur.rowcount
				conn.commit()
			return affected
		with _LOCK, self._connect() as conn:
			cur = conn.execute(sqlite_sql, params)
			return cur.rowcount

	def _init_pg_schema(self) -> None:
		with self._pg_connect() as conn, conn.cursor() as cur:
			for stmt in (
				'CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, '
				'instructions TEXT NOT NULL DEFAULT \'\', created_at DOUBLE PRECISION NOT NULL, '
				'updated_at DOUBLE PRECISION NOT NULL)',
				'CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, '
				'title TEXT NOT NULL DEFAULT \'\', messages TEXT NOT NULL DEFAULT \'[]\', '
				'created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL)',
				'CREATE INDEX IF NOT EXISTS idx_conv_project ON conversations(project_id, updated_at DESC)',
				'CREATE TABLE IF NOT EXISTS attachments (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, '
				'filename TEXT NOT NULL, mime TEXT NOT NULL DEFAULT \'\', size INTEGER NOT NULL, '
				'sha256 TEXT NOT NULL, stored_path TEXT NOT NULL, extracted_text TEXT NOT NULL DEFAULT \'\', '
				'extracted INTEGER NOT NULL DEFAULT 0, created_at DOUBLE PRECISION NOT NULL)',
				'CREATE INDEX IF NOT EXISTS idx_att_project ON attachments(project_id, created_at)',
				'CREATE TABLE IF NOT EXISTS artifacts (id TEXT PRIMARY KEY, project_id TEXT NOT NULL, '
				'kind TEXT NOT NULL DEFAULT \'document\', title TEXT NOT NULL, content TEXT NOT NULL DEFAULT \'\', '
				'metadata TEXT NOT NULL DEFAULT \'{}\', created_at DOUBLE PRECISION NOT NULL)',
				'CREATE INDEX IF NOT EXISTS idx_art_project ON artifacts(project_id, created_at DESC)',
				'CREATE TABLE IF NOT EXISTS capability_runs ('
				'seq BIGINT GENERATED ALWAYS AS IDENTITY, id TEXT PRIMARY KEY, capability TEXT NOT NULL, '
				'params TEXT NOT NULL DEFAULT \'{}\', result TEXT NOT NULL DEFAULT \'{}\', '
				'status TEXT NOT NULL DEFAULT \'success\', elapsed DOUBLE PRECISION, '
				'http_status INTEGER, project_id TEXT NOT NULL DEFAULT \'\', '
				'created_at DOUBLE PRECISION NOT NULL, '
				'chain_hash TEXT NOT NULL DEFAULT \'\', prev_hash TEXT NOT NULL DEFAULT \'\')',
				'CREATE INDEX IF NOT EXISTS idx_capruns ON capability_runs(capability, created_at DESC)',
				'CREATE TABLE IF NOT EXISTS ollama_usage_events (id TEXT PRIMARY KEY, '
				'ts DOUBLE PRECISION NOT NULL, model TEXT NOT NULL DEFAULT \'\', '
				'cloud INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT \'\', '
				'prompt_eval_count INTEGER NOT NULL DEFAULT 0, prompt_eval_cached_count INTEGER NOT NULL DEFAULT 0, '
				'eval_count INTEGER NOT NULL DEFAULT 0, total_duration_ns BIGINT NOT NULL DEFAULT 0, '
				'load_duration_ns BIGINT NOT NULL DEFAULT 0, prompt_eval_duration_ns BIGINT NOT NULL DEFAULT 0, '
				'eval_duration_ns BIGINT NOT NULL DEFAULT 0)',
				'CREATE INDEX IF NOT EXISTS idx_ollama_usage_ts ON ollama_usage_events(ts DESC)',
				'CREATE INDEX IF NOT EXISTS idx_ollama_usage_model ON ollama_usage_events(model, ts DESC)',
			):
				cur.execute(stmt)
			conn.commit()

	def _init_schema(self) -> None:
		with _LOCK, self._connect() as conn:
			conn.executescript(
				"""
				CREATE TABLE IF NOT EXISTS projects (
					id TEXT PRIMARY KEY, name TEXT NOT NULL, instructions TEXT NOT NULL DEFAULT '',
					created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS conversations (
					id TEXT PRIMARY KEY, project_id TEXT NOT NULL,
					title TEXT NOT NULL DEFAULT '', messages TEXT NOT NULL DEFAULT '[]',
					created_at REAL NOT NULL, updated_at REAL NOT NULL
				);
				CREATE INDEX IF NOT EXISTS idx_conv_project ON conversations(project_id, updated_at DESC);
				CREATE TABLE IF NOT EXISTS attachments (
					id TEXT PRIMARY KEY, project_id TEXT NOT NULL, filename TEXT NOT NULL,
					mime TEXT NOT NULL DEFAULT '', size INTEGER NOT NULL, sha256 TEXT NOT NULL,
					stored_path TEXT NOT NULL, extracted_text TEXT NOT NULL DEFAULT '',
					extracted INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL
				);
				CREATE INDEX IF NOT EXISTS idx_att_project ON attachments(project_id, created_at);
				CREATE TABLE IF NOT EXISTS artifacts (
					id TEXT PRIMARY KEY, project_id TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'document',
					title TEXT NOT NULL, content TEXT NOT NULL DEFAULT '',
					metadata TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL
				);
				CREATE INDEX IF NOT EXISTS idx_art_project ON artifacts(project_id, created_at DESC);
				CREATE TABLE IF NOT EXISTS capability_runs (
					id TEXT PRIMARY KEY, capability TEXT NOT NULL,
					params TEXT NOT NULL DEFAULT '{}', result TEXT NOT NULL DEFAULT '{}',
					status TEXT NOT NULL DEFAULT 'success', elapsed REAL,
					http_status INTEGER, project_id TEXT NOT NULL DEFAULT '',
					created_at REAL NOT NULL
				);
				CREATE INDEX IF NOT EXISTS idx_capruns ON capability_runs(capability, created_at DESC);
				CREATE TABLE IF NOT EXISTS ollama_usage_events (
					id TEXT PRIMARY KEY, ts REAL NOT NULL, model TEXT NOT NULL DEFAULT '',
					cloud INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '',
					prompt_eval_count INTEGER NOT NULL DEFAULT 0,
					prompt_eval_cached_count INTEGER NOT NULL DEFAULT 0,
					eval_count INTEGER NOT NULL DEFAULT 0,
					total_duration_ns INTEGER NOT NULL DEFAULT 0,
					load_duration_ns INTEGER NOT NULL DEFAULT 0,
					prompt_eval_duration_ns INTEGER NOT NULL DEFAULT 0,
					eval_duration_ns INTEGER NOT NULL DEFAULT 0
				);
				CREATE INDEX IF NOT EXISTS idx_ollama_usage_ts ON ollama_usage_events(ts DESC);
				CREATE INDEX IF NOT EXISTS idx_ollama_usage_model ON ollama_usage_events(model, ts DESC);
				"""
			)
			# Audit chain columns (hash-chained capability runs).
			cols = {r[1] for r in conn.execute('PRAGMA table_info(capability_runs)').fetchall()}
			if 'chain_hash' not in cols:
				conn.execute("ALTER TABLE capability_runs ADD COLUMN chain_hash TEXT NOT NULL DEFAULT ''")
			if 'prev_hash' not in cols:
				conn.execute("ALTER TABLE capability_runs ADD COLUMN prev_hash TEXT NOT NULL DEFAULT ''")

	# ── Projects ──────────────────────────────────────────────────────────

	def create_project(self, name: str, instructions: str = '') -> dict:
		pid = _new_id('p')
		now = time.time()
		self._modify(
			'INSERT INTO projects (id, name, instructions, created_at, updated_at) VALUES (?, ?, ?, ?, ?)',
			'INSERT INTO projects (id, name, instructions, created_at, updated_at) VALUES (%s, %s, %s, %s, %s)',
			(pid, (name or 'Untitled project').strip()[:200], instructions or '', now, now),
		)
		return self.get_project(pid) or {}

	def list_projects(self) -> list[dict]:
		sql = (
			'SELECT p.*, (SELECT COUNT(*) FROM conversations c WHERE c.project_id = p.id) AS conversation_count, '
			'(SELECT COUNT(*) FROM attachments a WHERE a.project_id = p.id) AS attachment_count, '
			'(SELECT COUNT(*) FROM artifacts t WHERE t.project_id = p.id) AS artifact_count '
			'FROM projects p ORDER BY p.updated_at DESC'
		)
		return self._query(sql, sql)

	def get_project(self, project_id: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM projects WHERE id = ?', 'SELECT * FROM projects WHERE id = %s',
			(project_id,))

	def update_project(self, project_id: str, name: str | None = None, instructions: str | None = None) -> dict | None:
		project = self.get_project(project_id)
		if project is None:
			return None
		name = project['name'] if name is None else (name.strip()[:200] or project['name'])
		instructions = project['instructions'] if instructions is None else instructions
		self._modify(
			'UPDATE projects SET name = ?, instructions = ?, updated_at = ? WHERE id = ?',
			'UPDATE projects SET name = %s, instructions = %s, updated_at = %s WHERE id = %s',
			(name, instructions, time.time(), project_id),
		)
		return self.get_project(project_id)

	def delete_project(self, project_id: str) -> bool:
		files = [a['stored_path'] for a in self.list_attachments(project_id)]
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('DELETE FROM conversations WHERE project_id = %s', (project_id,))
				cur.execute('DELETE FROM attachments WHERE project_id = %s', (project_id,))
				cur.execute('DELETE FROM artifacts WHERE project_id = %s', (project_id,))
				cur.execute('DELETE FROM projects WHERE id = %s', (project_id,))
				deleted = cur.rowcount > 0
				conn.commit()
		else:
			with _LOCK, self._connect() as conn:
				conn.execute('DELETE FROM conversations WHERE project_id = ?', (project_id,))
				conn.execute('DELETE FROM attachments WHERE project_id = ?', (project_id,))
				conn.execute('DELETE FROM artifacts WHERE project_id = ?', (project_id,))
				cur = conn.execute('DELETE FROM projects WHERE id = ?', (project_id,))
				deleted = cur.rowcount > 0
		for f in files:
			Path(f).unlink(missing_ok=True)
		return deleted

	# ── Conversations ─────────────────────────────────────────────────────

	def create_conversation(self, project_id: str, title: str = '') -> dict | None:
		if self.get_project(project_id) is None:
			return None
		cid = _new_id('c')
		now = time.time()
		self._modify(
			'INSERT INTO conversations (id, project_id, title, messages, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)',
			'INSERT INTO conversations (id, project_id, title, messages, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s)',
			(cid, project_id, (title or '').strip()[:120], '[]', now, now),
		)
		return self.get_conversation(cid)

	def list_conversations(self, project_id: str | None = None) -> list[dict]:
		if project_id:
			return self._query(
				'SELECT id, project_id, title, created_at, updated_at FROM conversations WHERE project_id = ? ORDER BY updated_at DESC',
				'SELECT id, project_id, title, created_at, updated_at FROM conversations WHERE project_id = %s ORDER BY updated_at DESC',
				(project_id,))
		sql = 'SELECT id, project_id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC'
		return self._query(sql, sql)

	def get_conversation(self, conversation_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM conversations WHERE id = ?', 'SELECT * FROM conversations WHERE id = %s',
			(conversation_id,))
		if d is None:
			return None
		try:
			d['messages'] = json.loads(d.get('messages') or '[]')
		except Exception:
			d['messages'] = []
		return d

	def append_message(self, conversation_id: str, role: str, content: str, tool_calls: list | None = None) -> dict | None:
		# Read-modify-write under ONE lock acquisition: the previous shape
		# (get outside, UPDATE inside) lost concurrent appends.
		with _LOCK:
			conv = self.get_conversation(conversation_id)
			if conv is None:
				return None
			return self._append_message_locked(conv, role, content, tool_calls)

	def _append_message_locked(self, conv: dict, role: str, content: str, tool_calls: list | None = None) -> dict | None:
		conversation_id = conv['id']
		messages = conv['messages']
		entry: dict = {'role': role, 'content': content, 'ts': time.time()}
		if tool_calls:
			stored_calls = []
			for call in tool_calls:
				c = dict(call)
				encoded = json.dumps(c.get('result'), default=str)
				if len(encoded) > 20_000:
					c['result'] = {'_truncated': True, 'preview': encoded[:2000]}
				stored_calls.append(c)
			entry['tool_calls'] = stored_calls
		messages.append(entry)
		title = conv.get('title') or ''
		if not title and role == 'user' and content.strip():
			title = re.sub(r'\s+', ' ', content.strip())[:80]
		self._modify(
			'UPDATE conversations SET messages = ?, title = ?, updated_at = ? WHERE id = ?',
			'UPDATE conversations SET messages = %s, title = %s, updated_at = %s WHERE id = %s',
			(json.dumps(messages, default=str), title, time.time(), conversation_id),
		)
		return self.get_conversation(conversation_id)

	def rename_conversation(self, conversation_id: str, title: str) -> dict | None:
		conv = self.get_conversation(conversation_id)
		if conv is None:
			return None
		clean = re.sub(r'\s+', ' ', (title or '').strip())[:120]
		if not clean:
			return conv
		self._modify(
			'UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?',
			'UPDATE conversations SET title = %s, updated_at = %s WHERE id = %s',
			(clean, time.time(), conversation_id))
		return self.get_conversation(conversation_id)

	def duplicate_conversation(self, conversation_id: str, title: str = '') -> dict | None:
		conv = self.get_conversation(conversation_id)
		if conv is None:
			return None
		new_title = (title or '').strip()[:120] or ((conv.get('title') or 'Conversation') + ' copy')[:120]
		cid = _new_id('c')
		now = time.time()
		self._modify(
			'INSERT INTO conversations (id, project_id, title, messages, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)',
			'INSERT INTO conversations (id, project_id, title, messages, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s)',
			(cid, conv['project_id'], new_title,
			 json.dumps(conv.get('messages') or [], default=str), now, now),
		)
		return self.get_conversation(cid)

	def delete_conversation(self, conversation_id: str) -> bool:
		return self._modify(
			'DELETE FROM conversations WHERE id = ?', 'DELETE FROM conversations WHERE id = %s',
			(conversation_id,)) > 0

	# ── Attachments ───────────────────────────────────────────────────────

	def add_attachment(self, project_id: str, filename: str, mime: str, blob: bytes) -> dict | None:
		if self.get_project(project_id) is None:
			return None
		digest = hashlib.sha256(blob).hexdigest()
		row = self._query_one(
			'SELECT * FROM attachments WHERE project_id = ? AND sha256 = ?',
			'SELECT * FROM attachments WHERE project_id = %s AND sha256 = %s',
			(project_id, digest))
		if row is not None:
			row['duplicate'] = True
			return row
		att_id = _new_id('a')
		safe_name = re.sub(r'[^A-Za-z0-9._-]', '_', Path(filename or 'file').name)[:120] or 'file'
		target_dir = self.attachments_dir / project_id
		target_dir.mkdir(parents=True, exist_ok=True)
		target = target_dir / f'{att_id}-{safe_name}'
		target.write_bytes(blob)
		text, ok = extract_text(safe_name, blob)
		self._modify(
			'INSERT INTO attachments (id, project_id, filename, mime, size, sha256, stored_path, extracted_text, extracted, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
			'INSERT INTO attachments (id, project_id, filename, mime, size, sha256, stored_path, extracted_text, extracted, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
			(att_id, project_id, safe_name, mime or '', len(blob), digest, str(target), text, 1 if ok else 0, time.time()),
		)
		d = self.get_attachment(att_id) or {}
		d['duplicate'] = False
		return d

	def list_attachments(self, project_id: str | None = None) -> list[dict]:
		if project_id:
			rows = self._query(
				'SELECT * FROM attachments WHERE project_id = ? ORDER BY created_at',
				'SELECT * FROM attachments WHERE project_id = %s ORDER BY created_at',
				(project_id,))
		else:
			sql = 'SELECT * FROM attachments ORDER BY created_at'
			rows = self._query(sql, sql)
		out = []
		for d in rows:
			text = d.pop('extracted_text', '') or ''
			d['text_preview'] = text[:500]
			d['text_length'] = len(text)
			out.append(d)
		return out

	def get_attachment(self, attachment_id: str, include_text: bool = False) -> dict | None:
		d = self._query_one(
			'SELECT * FROM attachments WHERE id = ?', 'SELECT * FROM attachments WHERE id = %s',
			(attachment_id,))
		if d is None:
			return None
		if not include_text:
			text = d.pop('extracted_text', '') or ''
			d['text_preview'] = text[:500]
			d['text_length'] = len(text)
		return d

	def project_context_text(self, project_id: str, per_file_chars: int = 8000, total_chars: int = 30_000) -> str:
		"""Attachment extracts for one project, budgeted for prompt injection."""
		parts: list[str] = []
		used = 0
		for att in self.list_attachments(project_id):
			full = self.get_attachment(att['id'], include_text=True)
			if not full:
				continue
			text = (full.get('extracted_text') or '').strip()
			if not text:
				parts.append(f"### Attachment: {full['filename']} (stored; no text extracted)")
				continue
			chunk = text[:per_file_chars]
			if used + len(chunk) > total_chars:
				chunk = chunk[:max(0, total_chars - used)]
			if chunk:
				parts.append(f"### Attachment: {full['filename']}\n{chunk}")
				used += len(chunk)
			if used >= total_chars:
				break
		return '\n\n'.join(parts)

	def delete_attachment(self, attachment_id: str) -> bool:
		att = self.get_attachment(attachment_id, include_text=True)
		if att is None:
			return False
		deleted = self._modify(
			'DELETE FROM attachments WHERE id = ?', 'DELETE FROM attachments WHERE id = %s',
			(attachment_id,)) > 0
		if deleted:
			Path(att['stored_path']).unlink(missing_ok=True)
		return deleted


	# ── Artifacts (documents, pipeline output, saved answers) ─────────────

	def add_artifact(self, project_id: str, kind: str, title: str, content: str, metadata: dict | None = None) -> dict | None:
		if self.get_project(project_id) is None:
			return None
		art_id = _new_id('art')
		self._modify(
			'INSERT INTO artifacts (id, project_id, kind, title, content, metadata, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
			'INSERT INTO artifacts (id, project_id, kind, title, content, metadata, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)',
			(
				art_id, project_id, (kind or 'document')[:40],
				(title or 'Untitled').strip()[:200],
				(content or '')[:1_000_000],
				json.dumps(metadata or {}, default=str), time.time(),
			),
		)
		return self.get_artifact(art_id)

	def list_artifacts(self, project_id: str) -> list[dict]:
		rows = self._query(
			'SELECT * FROM artifacts WHERE project_id = ? ORDER BY created_at DESC',
			'SELECT * FROM artifacts WHERE project_id = %s ORDER BY created_at DESC',
			(project_id,))
		out = []
		for d in rows:
			content = d.pop('content', '') or ''
			d['content_length'] = len(content)
			d['preview'] = content[:300]
			try:
				d['metadata'] = json.loads(d.get('metadata') or '{}')
			except Exception:
				d['metadata'] = {}
			out.append(d)
		return out

	def get_artifact(self, artifact_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM artifacts WHERE id = ?', 'SELECT * FROM artifacts WHERE id = %s',
			(artifact_id,))
		if d is None:
			return None
		try:
			d['metadata'] = json.loads(d.get('metadata') or '{}')
		except Exception:
			d['metadata'] = {}
		return d

	def delete_artifact(self, artifact_id: str) -> bool:
		return self._modify(
			'DELETE FROM artifacts WHERE id = ?', 'DELETE FROM artifacts WHERE id = %s',
			(artifact_id,)) > 0


	# ── Capability run history (restore stacks, export all) ───────────────

	def record_ollama_usage(self, usage: dict) -> dict | None:
		"""Persist one Ollama call's usage metrics (docs.ollama.com/api/usage)."""
		if not usage:
			return None
		row_id = _new_id('usage')
		now = time.time()
		self._modify(
			'INSERT INTO ollama_usage_events (id, ts, model, cloud, source, prompt_eval_count, '
			'prompt_eval_cached_count, eval_count, total_duration_ns, load_duration_ns, '
			'prompt_eval_duration_ns, eval_duration_ns) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
			'INSERT INTO ollama_usage_events (id, ts, model, cloud, source, prompt_eval_count, '
			'prompt_eval_cached_count, eval_count, total_duration_ns, load_duration_ns, '
			'prompt_eval_duration_ns, eval_duration_ns) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
			(row_id, now, str(usage.get('model') or '')[:200], 1 if usage.get('cloud') else 0,
			 str(usage.get('source') or '')[:80],
			 int(usage.get('prompt_eval_count') or 0), int(usage.get('prompt_eval_cached_count') or 0),
			 int(usage.get('eval_count') or 0), int(usage.get('total_duration') or 0),
			 int(usage.get('load_duration') or 0), int(usage.get('prompt_eval_duration') or 0),
			 int(usage.get('eval_duration') or 0)),
		)
		return {'id': row_id, 'ts': now, **usage}

	def ollama_usage_stats(self, days: int | None = None) -> dict:
		"""Aggregates over recorded Ollama usage events (local + cloud split).

		`days` optionally restricts every aggregate (except today's) to the
		last N days.
		"""
		empty = {
			'events': 0, 'prompt_tokens': 0, 'cached_tokens': 0, 'output_tokens': 0,
			'total_tokens': 0, 'total_duration_s': 0.0, 'eval_duration_s': 0.0,
			'avg_output_tok_per_sec': 0.0, 'cache_hit_ratio': 0.0,
			'cloud_events': 0, 'cloud_prompt_tokens': 0, 'cloud_output_tokens': 0,
			'local_events': 0, 'local_prompt_tokens': 0, 'local_output_tokens': 0,
			'today_events': 0, 'today_tokens': 0, 'by_model': [], 'by_source': [], 'last_event': None,
		}
		try:
			ph = '%s' if self._pg else '?'

			def agg(where_s='', where_p='', params=()):
				base = (
					'SELECT COUNT(*) AS events, COALESCE(SUM(prompt_eval_count), 0) AS prompt_tokens, '
					'COALESCE(SUM(prompt_eval_cached_count), 0) AS cached_tokens, '
					'COALESCE(SUM(eval_count), 0) AS output_tokens, '
					'COALESCE(SUM(total_duration_ns), 0) AS total_ns, '
					'COALESCE(SUM(eval_duration_ns), 0) AS eval_ns FROM ollama_usage_events '
				)
				return self._query_one(base + where_s, base + where_p, params) or {}

			_base_s = ''
			_base_p = ''
			_base_params: tuple = ()
			if days:
				_base_s = f'WHERE ts >= {ph}'
				_base_p = _base_s
				_base_params = (time.time() - int(days) * 86400,)
			row = agg(_base_s, _base_p, _base_params)
			if not row or not row.get('events'):
				return empty
			events = int(row['events'] or 0)
			prompt = int(row['prompt_tokens'] or 0)
			cached = int(row['cached_tokens'] or 0)
			output = int(row['output_tokens'] or 0)
			total_ns = int(row['total_ns'] or 0)
			eval_ns = int(row['eval_ns'] or 0)
			cloud = agg((_base_s + ' AND cloud = 1') if _base_s else 'WHERE cloud = 1',
						(_base_p + ' AND cloud = 1') if _base_p else 'WHERE cloud = 1', _base_params)
			local = agg((_base_s + ' AND cloud = 0') if _base_s else 'WHERE cloud = 0',
						(_base_p + ' AND cloud = 0') if _base_p else 'WHERE cloud = 0', _base_params)
			start_of_day = time.time() - (time.time() % 86400)
			today = agg(f'WHERE ts >= {ph}', f'WHERE ts >= {ph}', (start_of_day,))
			by_model_sql = (
				'SELECT model, cloud, COUNT(*) AS events, '
				'COALESCE(SUM(prompt_eval_count), 0) AS prompt_tokens, '
				'COALESCE(SUM(prompt_eval_cached_count), 0) AS cached_tokens, '
				'COALESCE(SUM(eval_count), 0) AS output_tokens, '
				'COALESCE(SUM(total_duration_ns), 0) AS total_ns, '
				'COALESCE(SUM(eval_duration_ns), 0) AS eval_ns FROM ollama_usage_events '
			)
			by_model = self._query(
				by_model_sql + _base_s + ' GROUP BY model, cloud ORDER BY (COALESCE(SUM(prompt_eval_count), 0) + COALESCE(SUM(eval_count), 0)) DESC LIMIT 12',
				by_model_sql + _base_p + ' GROUP BY model, cloud ORDER BY (COALESCE(SUM(prompt_eval_count), 0) + COALESCE(SUM(eval_count), 0)) DESC LIMIT 12',
				_base_params)
			by_source = self._query(
				f'SELECT source, COUNT(*) AS events FROM ollama_usage_events {_base_s} GROUP BY source ORDER BY events DESC',
				f'SELECT source, COUNT(*) AS events FROM ollama_usage_events {_base_p} GROUP BY source ORDER BY events DESC',
				_base_params)
			last_sql = 'SELECT * FROM ollama_usage_events ORDER BY ts DESC LIMIT 1'
			last = self._query_one(last_sql, last_sql)

			def _tps(tokens, ns, total_ns=0):
				effective = ns or total_ns
				return round(tokens / (effective / 1e9), 2) if effective else 0.0

			return {
				'events': events, 'prompt_tokens': prompt, 'cached_tokens': cached,
				'output_tokens': output, 'total_tokens': prompt + output,
				'total_duration_s': round(total_ns / 1e9, 3), 'eval_duration_s': round(eval_ns / 1e9, 3),
				'avg_output_tok_per_sec': _tps(output, eval_ns, total_ns),
				'cache_hit_ratio': round(cached / prompt, 4) if prompt else 0.0,
				'cloud_events': int(cloud.get('events') or 0),
				'cloud_prompt_tokens': int(cloud.get('prompt_tokens') or 0),
				'cloud_output_tokens': int(cloud.get('output_tokens') or 0),
				'local_events': int(local.get('events') or 0),
				'local_prompt_tokens': int(local.get('prompt_tokens') or 0),
				'local_output_tokens': int(local.get('output_tokens') or 0),
				'today_events': int(today.get('events') or 0),
				'today_tokens': int(today.get('prompt_tokens') or 0) + int(today.get('output_tokens') or 0),
				'by_model': [{
					'model': r['model'], 'cloud': bool(r['cloud']), 'events': int(r['events']),
					'prompt_tokens': int(r['prompt_tokens']), 'cached_tokens': int(r['cached_tokens']),
					'output_tokens': int(r['output_tokens']),
					'total_tokens': int(r['prompt_tokens']) + int(r['output_tokens']),
					'total_duration_s': round(int(r['total_ns']) / 1e9, 3),
					'output_tok_per_sec': _tps(int(r['output_tokens']), int(r['eval_ns']), int(r['total_ns'])),
				} for r in by_model],
				'by_source': [{'source': r['source'], 'events': int(r['events'])} for r in by_source],
				'last_event': dict(last) if last else None,
			}
		except Exception:
			return empty

	def usage_stats(self) -> dict:
		"""Aggregate counts for the Settings → Usage view."""
		start_of_day = time.time() - (time.time() % 86400)
		ph = '%s' if self._pg else '?'

		def count(sqlite_sql: str, pg_sql: str, params=()):
			row = self._query_one(sqlite_sql, pg_sql, params)
			if row is None:
				return 0
			return row.get('n') or 0

		top_sql = ('SELECT capability, COUNT(*) AS n FROM capability_runs '
				   'GROUP BY capability ORDER BY n DESC LIMIT 8')
		top = self._query(top_sql, top_sql)
		return {
			'capability_runs_total': count('SELECT COUNT(*) AS n FROM capability_runs',
										   'SELECT COUNT(*) AS n FROM capability_runs'),
			'capability_runs_today': count(
				f'SELECT COUNT(*) AS n FROM capability_runs WHERE created_at >= {ph}',
				f'SELECT COUNT(*) AS n FROM capability_runs WHERE created_at >= {ph}',
				(start_of_day,)),
			'top_capabilities': [{'capability': r['capability'], 'runs': r['n']} for r in top],
			'projects': count('SELECT COUNT(*) AS n FROM projects', 'SELECT COUNT(*) AS n FROM projects'),
			'conversations': count('SELECT COUNT(*) AS n FROM conversations',
								   'SELECT COUNT(*) AS n FROM conversations'),
			'artifacts': count('SELECT COUNT(*) AS n FROM artifacts', 'SELECT COUNT(*) AS n FROM artifacts'),
			'attachments': count('SELECT COUNT(*) AS n FROM attachments',
								  'SELECT COUNT(*) AS n FROM attachments'),
			'attachments_bytes': count('SELECT COALESCE(SUM(size), 0) AS n FROM attachments',
									   'SELECT COALESCE(SUM(size), 0) AS n FROM attachments') or 0,
			'ollama': self.ollama_usage_stats(),
		}

	@staticmethod
	def _chain_hash(prev_hash: str, run_id: str, capability: str, params_json: str,
					result_json: str, status: str, elapsed, http_status,
					project_id: str, created_at: float) -> str:
		import hashlib
		import math

		def _num(v):
			# Normalise across SQLite REAL round-trips: int 2 is stored
			# as 2.0; NaN becomes NULL. Hash the float('2.0') form (or
			# None sentinel) identically at write and verify time.
			if isinstance(v, bool):
				return repr(int(v))
			if isinstance(v, (int, float)):
				f = float(v)
				return repr(f) if math.isfinite(f) else repr(None)
			return repr(v)

		canonical = '|'.join([prev_hash, run_id, str(capability), params_json, result_json,
							  str(status), _num(elapsed), _num(http_status),
							  str(project_id or ''), _num(created_at)])
		return hashlib.sha256(canonical.encode()).hexdigest()[:32]

	def record_capability_run(self, capability: str, params: dict, result, status: str = 'success',
	                          elapsed: float | None = None, http_status: int | None = None,
	                          project_id: str = '') -> dict | None:
		run_id = _new_id('run')
		result_json = json.dumps(result, default=str)
		if len(result_json) > 1_000_000:
			result_json = json.dumps({'_truncated': True, 'preview': result_json[:5000]})
		params_json = json.dumps(params or {}, default=str)
		created_at = time.time()
		if self._pg:
			# Advisory xact lock serialises chain writers across processes:
			# prev-hash read + insert must be one transaction or
			# concurrent processes fork the chain from one prev.
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute("SELECT pg_advisory_xact_lock(hashtext('capability_runs_chain'))")
				cur.execute(
					"SELECT chain_hash FROM capability_runs WHERE chain_hash != '' "
					'ORDER BY seq DESC LIMIT 1')
				row = cur.fetchone()
				prev_hash = str(row[0]) if row else ''
				chain_hash = self._chain_hash(prev_hash, run_id, str(capability), params_json,
											   result_json, str(status), elapsed, http_status,
											   str(project_id or ''), created_at)
				cur.execute(
					'INSERT INTO capability_runs (id, capability, params, result, status, elapsed, '
					'http_status, project_id, created_at, prev_hash, chain_hash) '
					'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
					(run_id, capability, params_json, result_json,
					 status, elapsed, http_status, project_id or '', created_at, prev_hash, chain_hash),
				)
				conn.commit()
			return self.get_capability_run(run_id)
		with _LOCK, self._connect() as conn:
			# BEGIN IMMEDIATE serialises writers across processes too:
			# the prev-hash read + insert must be one write transaction
			# or concurrent processes fork the chain from one prev.
			conn.execute('BEGIN IMMEDIATE')
			row = conn.execute(
				"SELECT chain_hash FROM capability_runs WHERE chain_hash != '' "
				'ORDER BY rowid DESC LIMIT 1').fetchone()
			prev_hash = str(row['chain_hash']) if row else ''
			chain_hash = self._chain_hash(prev_hash, run_id, str(capability), params_json,
										   result_json, str(status), elapsed, http_status,
										   str(project_id or ''), created_at)
			conn.execute(
				"""INSERT INTO capability_runs (id, capability, params, result, status, elapsed, http_status, project_id, created_at, prev_hash, chain_hash)
				   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
				(run_id, capability, params_json, result_json,
				 status, elapsed, http_status, project_id or '', created_at, prev_hash, chain_hash),
			)
		return self.get_capability_run(run_id)

	def verify_run_chain(self, limit: int = 0) -> dict:
		"""Recompute the audit hash chain over capability runs.

		Rows recorded before chaining (empty chain_hash) are skipped
		and counted as unverified legacy; the first hashed row must
		chain from the genesis prev_hash ''. limit=0 scans the whole
		table (the default — a capped oldest-first scan could miss
		the chained segment entirely on mature databases)."""
		if int(limit or 0) > 0:
			rows = self._query(
				'SELECT * FROM capability_runs ORDER BY rowid ASC LIMIT ?',
				'SELECT * FROM capability_runs ORDER BY seq ASC LIMIT %s', (int(limit),))
		else:
			rows = self._query(
				'SELECT * FROM capability_runs ORDER BY rowid ASC',
				'SELECT * FROM capability_runs ORDER BY seq ASC')
		prev = ''
		checked = legacy = 0
		for d in rows:
			stored = str(d.get('chain_hash') or '')
			if not stored:
				legacy += 1
				continue
			expected = self._chain_hash(
				prev, str(d.get('id') or ''), str(d.get('capability') or ''),
				str(d.get('params') or '{}'), str(d.get('result') or '{}'),
				str(d.get('status') or ''), d.get('elapsed'), d.get('http_status'),
				str(d.get('project_id') or ''), float(d.get('created_at') or 0))
			if expected != stored or str(d.get('prev_hash') or '') != prev:
				return {'ok': False, 'checked': checked, 'legacy_unverified': legacy,
						'broken_at': str(d.get('id') or ''), 'head_hash': prev}
			prev = stored
			checked += 1
		return {'ok': True, 'checked': checked, 'legacy_unverified': legacy,
				'broken_at': None, 'head_hash': prev}

	def list_capability_runs(self, capability: str | None = None, limit: int = 50) -> list[dict]:
		limit = max(1, min(200, int(limit or 50)))
		if capability:
			rows = self._query(
				'SELECT * FROM capability_runs WHERE capability = ? ORDER BY created_at DESC LIMIT ?',
				'SELECT * FROM capability_runs WHERE capability = %s ORDER BY created_at DESC LIMIT %s',
				(capability, limit))
		else:
			rows = self._query(
				'SELECT * FROM capability_runs ORDER BY created_at DESC LIMIT ?',
				'SELECT * FROM capability_runs ORDER BY created_at DESC LIMIT %s', (limit,))
		out = []
		for d in rows:
			d.pop('seq', None)  # PG identity ordering column, not part of the row shape
			result_text = d.pop('result', '') or ''
			d['result_length'] = len(result_text)
			try:
				d['params'] = json.loads(d.get('params') or '{}')
			except Exception:
				d['params'] = {}
			out.append(d)
		return out

	def capability_runs_since(self, capability: str, since_ts: float, limit: int = 200) -> list[dict]:
		"""Runs for one capability at/after a timestamp, result parsed
		(public accessor for budget accounting)."""
		rows = self._query(
			'SELECT * FROM capability_runs WHERE capability = ? AND created_at >= ? '
			'ORDER BY created_at DESC LIMIT ?',
			'SELECT * FROM capability_runs WHERE capability = %s AND created_at >= %s '
			'ORDER BY created_at DESC LIMIT %s',
			(str(capability), float(since_ts), int(limit)))
		out = []
		for d in rows:
			d.pop('seq', None)
			for key in ('params', 'result'):
				try:
					d[key] = json.loads(d.get(key) or '{}')
				except Exception:
					pass
			out.append(d)
		return out

	def get_capability_run(self, run_id: str) -> dict | None:
		d = self._query_one(
			'SELECT * FROM capability_runs WHERE id = ?', 'SELECT * FROM capability_runs WHERE id = %s',
			(run_id,))
		if d is None:
			return None
		d.pop('seq', None)
		for key in ('params', 'result'):
			try:
				d[key] = json.loads(d.get(key) or '{}')
			except Exception:
				pass
		return d

	def delete_capability_run(self, run_id: str) -> bool:
		"""Delete a run row. NOTE: deleting a hash-chained row breaks
		chain verification at that point (by design — deletion is
		detectable); deleting the tail is only detectable against an
		externally pinned head_hash from verify_run_chain()."""
		return self._modify(
			'DELETE FROM capability_runs WHERE id = ?', 'DELETE FROM capability_runs WHERE id = %s',
			(run_id,)) > 0


def get_chat_store() -> ChatStore:
	return ChatStore()
