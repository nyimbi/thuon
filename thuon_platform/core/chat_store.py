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

_LOCK = threading.Lock()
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
					if shape.has_text_frame and shape.text_frame.text.strip():
						parts.append(shape.text_frame.text.strip())
			return '\n\n'.join(parts)[:_MAX_EXTRACT_CHARS], True
	except Exception:
		return '', False
	return '', False


class ChatStore:
	def __init__(self, db_path: Path | None = None, attachments_dir: Path | None = None):
		root = data_dir()
		self.db_path = Path(db_path) if db_path else root / 'chat_store.db'
		self.attachments_dir = Path(attachments_dir) if attachments_dir else root / 'chat_attachments'
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self.attachments_dir.mkdir(parents=True, exist_ok=True)
		self._init_schema()

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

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
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO projects (id, name, instructions, created_at, updated_at) VALUES (?, ?, ?, ?, ?)',
				(pid, (name or 'Untitled project').strip()[:200], instructions or '', now, now),
			)
		return self.get_project(pid) or {}

	def list_projects(self) -> list[dict]:
		with self._connect() as conn:
			rows = conn.execute(
				"""SELECT p.*, (SELECT COUNT(*) FROM conversations c WHERE c.project_id = p.id) AS conversation_count,
				          (SELECT COUNT(*) FROM attachments a WHERE a.project_id = p.id) AS attachment_count,
				          (SELECT COUNT(*) FROM artifacts t WHERE t.project_id = p.id) AS artifact_count
				   FROM projects p ORDER BY p.updated_at DESC"""
			).fetchall()
		return [dict(r) for r in rows]

	def get_project(self, project_id: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM projects WHERE id = ?', (project_id,)).fetchone()
		return dict(row) if row else None

	def update_project(self, project_id: str, name: str | None = None, instructions: str | None = None) -> dict | None:
		project = self.get_project(project_id)
		if project is None:
			return None
		name = project['name'] if name is None else (name.strip()[:200] or project['name'])
		instructions = project['instructions'] if instructions is None else instructions
		with _LOCK, self._connect() as conn:
			conn.execute(
				'UPDATE projects SET name = ?, instructions = ?, updated_at = ? WHERE id = ?',
				(name, instructions, time.time(), project_id),
			)
		return self.get_project(project_id)

	def delete_project(self, project_id: str) -> bool:
		files = [a['stored_path'] for a in self.list_attachments(project_id)]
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
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO conversations (id, project_id, title, messages, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)',
				(cid, project_id, (title or '').strip()[:120], '[]', now, now),
			)
		return self.get_conversation(cid)

	def list_conversations(self, project_id: str | None = None) -> list[dict]:
		with self._connect() as conn:
			if project_id:
				rows = conn.execute(
					'SELECT id, project_id, title, created_at, updated_at FROM conversations WHERE project_id = ? ORDER BY updated_at DESC',
					(project_id,),
				).fetchall()
			else:
				rows = conn.execute(
					'SELECT id, project_id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC'
				).fetchall()
		out = []
		for r in rows:
			d = dict(r)
			out.append(d)
		return out

	def get_conversation(self, conversation_id: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM conversations WHERE id = ?', (conversation_id,)).fetchone()
		if row is None:
			return None
		d = dict(row)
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
		with self._connect() as conn:
			conn.execute(
				'UPDATE conversations SET messages = ?, title = ?, updated_at = ? WHERE id = ?',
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
		with _LOCK, self._connect() as conn:
			conn.execute('UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?',
			             (clean, time.time(), conversation_id))
		return self.get_conversation(conversation_id)

	def duplicate_conversation(self, conversation_id: str, title: str = '') -> dict | None:
		conv = self.get_conversation(conversation_id)
		if conv is None:
			return None
		new_title = (title or '').strip()[:120] or ((conv.get('title') or 'Conversation') + ' copy')[:120]
		cid = _new_id('c')
		now = time.time()
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO conversations (id, project_id, title, messages, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)',
				(cid, conv['project_id'], new_title,
				 json.dumps(conv.get('messages') or [], default=str), now, now),
			)
		return self.get_conversation(cid)

	def delete_conversation(self, conversation_id: str) -> bool:
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM conversations WHERE id = ?', (conversation_id,))
		return cur.rowcount > 0

	# ── Attachments ───────────────────────────────────────────────────────

	def add_attachment(self, project_id: str, filename: str, mime: str, blob: bytes) -> dict | None:
		if self.get_project(project_id) is None:
			return None
		digest = hashlib.sha256(blob).hexdigest()
		with self._connect() as conn:
			row = conn.execute(
				'SELECT * FROM attachments WHERE project_id = ? AND sha256 = ?',
				(project_id, digest),
			).fetchone()
		if row is not None:
			d = dict(row)
			d['duplicate'] = True
			return d
		att_id = _new_id('a')
		safe_name = re.sub(r'[^A-Za-z0-9._-]', '_', Path(filename or 'file').name)[:120] or 'file'
		target_dir = self.attachments_dir / project_id
		target_dir.mkdir(parents=True, exist_ok=True)
		target = target_dir / f'{att_id}-{safe_name}'
		target.write_bytes(blob)
		text, ok = extract_text(safe_name, blob)
		with _LOCK, self._connect() as conn:
			conn.execute(
				"""INSERT INTO attachments (id, project_id, filename, mime, size, sha256, stored_path, extracted_text, extracted, created_at)
				   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
				(att_id, project_id, safe_name, mime or '', len(blob), digest, str(target), text, 1 if ok else 0, time.time()),
			)
		d = self.get_attachment(att_id) or {}
		d['duplicate'] = False
		return d

	def list_attachments(self, project_id: str | None = None) -> list[dict]:
		with self._connect() as conn:
			if project_id:
				rows = conn.execute(
					'SELECT * FROM attachments WHERE project_id = ? ORDER BY created_at',
					(project_id,),
				).fetchall()
			else:
				rows = conn.execute('SELECT * FROM attachments ORDER BY created_at').fetchall()
		out = []
		for r in rows:
			d = dict(r)
			text = d.pop('extracted_text', '') or ''
			d['text_preview'] = text[:500]
			d['text_length'] = len(text)
			out.append(d)
		return out

	def get_attachment(self, attachment_id: str, include_text: bool = False) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM attachments WHERE id = ?', (attachment_id,)).fetchone()
		if row is None:
			return None
		d = dict(row)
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
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM attachments WHERE id = ?', (attachment_id,))
		if cur.rowcount:
			Path(att['stored_path']).unlink(missing_ok=True)
		return cur.rowcount > 0


	# ── Artifacts (documents, pipeline output, saved answers) ─────────────

	def add_artifact(self, project_id: str, kind: str, title: str, content: str, metadata: dict | None = None) -> dict | None:
		if self.get_project(project_id) is None:
			return None
		art_id = _new_id('art')
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO artifacts (id, project_id, kind, title, content, metadata, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
				(
					art_id, project_id, (kind or 'document')[:40],
					(title or 'Untitled').strip()[:200],
					(content or '')[:1_000_000],
					json.dumps(metadata or {}, default=str), time.time(),
				),
			)
		return self.get_artifact(art_id)

	def list_artifacts(self, project_id: str) -> list[dict]:
		with self._connect() as conn:
			rows = conn.execute(
				'SELECT * FROM artifacts WHERE project_id = ? ORDER BY created_at DESC',
				(project_id,),
			).fetchall()
		out = []
		for r in rows:
			d = dict(r)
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
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM artifacts WHERE id = ?', (artifact_id,)).fetchone()
		if row is None:
			return None
		d = dict(row)
		try:
			d['metadata'] = json.loads(d.get('metadata') or '{}')
		except Exception:
			d['metadata'] = {}
		return d

	def delete_artifact(self, artifact_id: str) -> bool:
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM artifacts WHERE id = ?', (artifact_id,))
		return cur.rowcount > 0


	# ── Capability run history (restore stacks, export all) ───────────────

	def record_ollama_usage(self, usage: dict) -> dict | None:
		"""Persist one Ollama call's usage metrics (docs.ollama.com/api/usage)."""
		if not usage:
			return None
		row_id = _new_id('usage')
		now = time.time()
		with _LOCK, self._connect() as conn:
			conn.execute(
				"""INSERT INTO ollama_usage_events
				   (id, ts, model, cloud, source, prompt_eval_count, prompt_eval_cached_count,
				    eval_count, total_duration_ns, load_duration_ns, prompt_eval_duration_ns, eval_duration_ns)
				   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
			with self._connect() as conn:
				def agg(where='', params=()):
					row = conn.execute(
						f"""SELECT COUNT(*), COALESCE(SUM(prompt_eval_count), 0),
						           COALESCE(SUM(prompt_eval_cached_count), 0),
						           COALESCE(SUM(eval_count), 0),
						           COALESCE(SUM(total_duration_ns), 0),
						           COALESCE(SUM(eval_duration_ns), 0)
						    FROM ollama_usage_events {where}""", params).fetchone()
					return row
				_base_where = ''
				_base_params: tuple = ()
				if days:
					_base_where = 'WHERE ts >= ?'
					_base_params = (time.time() - int(days) * 86400,)
				row = agg(_base_where, _base_params)
				if not row or not row[0]:
					return empty
				events, prompt, cached, output, total_ns, eval_ns = (int(x or 0) for x in row)
				cloud = agg((_base_where + ' AND cloud = 1') if _base_where else 'WHERE cloud = 1', _base_params)
				local = agg((_base_where + ' AND cloud = 0') if _base_where else 'WHERE cloud = 0', _base_params)
				start_of_day = time.time() - (time.time() % 86400)
				today = agg('WHERE ts >= ?', (start_of_day,))
				by_model = conn.execute(
					f"""SELECT model, cloud, COUNT(*) AS events,
					          COALESCE(SUM(prompt_eval_count), 0) AS prompt_tokens,
					          COALESCE(SUM(prompt_eval_cached_count), 0) AS cached_tokens,
					          COALESCE(SUM(eval_count), 0) AS output_tokens,
					          COALESCE(SUM(total_duration_ns), 0) AS total_ns,
					          COALESCE(SUM(eval_duration_ns), 0) AS eval_ns
					   FROM ollama_usage_events {_base_where} GROUP BY model, cloud
					   ORDER BY (prompt_tokens + output_tokens) DESC LIMIT 12""", _base_params
				).fetchall()
				by_source = conn.execute(
					f'SELECT source, COUNT(*) AS events FROM ollama_usage_events {_base_where} GROUP BY source ORDER BY events DESC', _base_params
				).fetchall()
				last = conn.execute(
					'SELECT * FROM ollama_usage_events ORDER BY ts DESC LIMIT 1').fetchone()
			def _tps(tokens, ns, total_ns=0):
				effective = ns or total_ns
				return round(tokens / (effective / 1e9), 2) if effective else 0.0
			return {
				'events': events, 'prompt_tokens': prompt, 'cached_tokens': cached,
				'output_tokens': output, 'total_tokens': prompt + output,
				'total_duration_s': round(total_ns / 1e9, 3), 'eval_duration_s': round(eval_ns / 1e9, 3),
				'avg_output_tok_per_sec': _tps(output, eval_ns, total_ns),
				'cache_hit_ratio': round(cached / prompt, 4) if prompt else 0.0,
				'cloud_events': int(cloud[0] or 0), 'cloud_prompt_tokens': int(cloud[1] or 0),
				'cloud_output_tokens': int(cloud[3] or 0),
				'local_events': int(local[0] or 0), 'local_prompt_tokens': int(local[1] or 0),
				'local_output_tokens': int(local[3] or 0),
				'today_events': int(today[0] or 0),
				'today_tokens': int(today[1] or 0) + int(today[3] or 0),
				'by_model': [{
					'model': r[0], 'cloud': bool(r[1]), 'events': int(r[2]), 'prompt_tokens': int(r[3]),
					'cached_tokens': int(r[4]), 'output_tokens': int(r[5]),
					'total_tokens': int(r[3]) + int(r[5]), 'total_duration_s': round(int(r[6]) / 1e9, 3),
					'output_tok_per_sec': _tps(int(r[5]), int(r[7]), int(r[6])),
				} for r in by_model],
				'by_source': [{'source': r[0], 'events': int(r[1])} for r in by_source],
				'last_event': dict(last) if last else None,
			}
		except Exception:
			return empty

	def usage_stats(self) -> dict:
		"""Aggregate counts for the Settings → Usage view."""
		start_of_day = time.time() - (time.time() % 86400)
		with self._connect() as conn:
			def count(sql, params=()):
				row = conn.execute(sql, params).fetchone()
				return row[0] if row else 0
			top = conn.execute(
				'SELECT capability, COUNT(*) AS n FROM capability_runs GROUP BY capability ORDER BY n DESC LIMIT 8'
			).fetchall()
			att_bytes = count('SELECT COALESCE(SUM(size), 0) FROM attachments')
			return {
				'capability_runs_total': count('SELECT COUNT(*) FROM capability_runs'),
				'capability_runs_today': count('SELECT COUNT(*) FROM capability_runs WHERE created_at >= ?', (start_of_day,)),
				'top_capabilities': [{'capability': r[0], 'runs': r[1]} for r in top],
				'projects': count('SELECT COUNT(*) FROM projects'),
				'conversations': count('SELECT COUNT(*) FROM conversations'),
				'artifacts': count('SELECT COUNT(*) FROM artifacts'),
				'attachments': count('SELECT COUNT(*) FROM attachments'),
				'attachments_bytes': att_bytes or 0,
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
		with self._connect() as conn:
			if int(limit or 0) > 0:
				rows = conn.execute(
					'SELECT * FROM capability_runs ORDER BY rowid ASC LIMIT ?', (int(limit),)).fetchall()
			else:
				rows = conn.execute(
					'SELECT * FROM capability_runs ORDER BY rowid ASC').fetchall()
		prev = ''
		checked = legacy = 0
		for r in rows:
			d = dict(r)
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
		with self._connect() as conn:
			if capability:
				rows = conn.execute(
					'SELECT * FROM capability_runs WHERE capability = ? ORDER BY created_at DESC LIMIT ?',
					(capability, limit),
				).fetchall()
			else:
				rows = conn.execute(
					'SELECT * FROM capability_runs ORDER BY created_at DESC LIMIT ?', (limit,),
				).fetchall()
		out = []
		for r in rows:
			d = dict(r)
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
		with self._connect() as conn:
			rows = conn.execute(
				'SELECT * FROM capability_runs WHERE capability = ? AND created_at >= ? '
				'ORDER BY created_at DESC LIMIT ?',
				(str(capability), float(since_ts), int(limit))).fetchall()
		out = []
		for r in rows:
			d = dict(r)
			for key in ('params', 'result'):
				try:
					d[key] = json.loads(d.get(key) or '{}')
				except Exception:
					pass
			out.append(d)
		return out

	def get_capability_run(self, run_id: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM capability_runs WHERE id = ?', (run_id,)).fetchone()
		if row is None:
			return None
		d = dict(row)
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
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM capability_runs WHERE id = ?', (run_id,))
		return cur.rowcount > 0


def get_chat_store() -> ChatStore:
	return ChatStore()
