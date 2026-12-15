# interfaces/route_modules/kb_routes.py
"""KB / notebook / personal / iMessage / document-import routes.

Extracted from interfaces/web_app.py (architecture principle 2:
route groups as blueprint modules; web_app registers blueprints and
keeps app-factory wiring only for these groups).
"""

import time

from flask import Blueprint, jsonify, render_template, request

from .common import arg_int

kb_bp = Blueprint('kb', __name__)


@kb_bp.route('/api/imessage/messages')
def imessage_messages():
	"""Query iMessages (params: query, handle, from_me, since, order, limit, offset)."""
	from capabilities.imessage import query as _im_query

	return jsonify(_im_query(
		query=str(request.args.get('query') or ''), handle=str(request.args.get('handle') or ''),
		from_me=str(request.args.get('from_me') or ''), since=str(request.args.get('since') or ''),
		order=str(request.args.get('order') or 'date_desc'),
		limit=arg_int('limit', 50), offset=arg_int('offset', 0)))

@kb_bp.route('/api/imessage/conversations')
def imessage_conversations():
	"""Arrange iMessages by contact, latest activity first (params: limit, offset)."""
	from capabilities.imessage import conversations as _im_convs

	return jsonify(_im_convs(limit=arg_int('limit', 20), offset=arg_int('offset', 0)))

@kb_bp.route('/api/import', methods=['POST'])
def document_import():
	"""General document import into the local store + KB. JSON forms:
	{title, url, text} (same as /api/clip) or {filename, content_base64}
	for a file (txt/csv/md/pdf/docx; <=10MB decoded). The file is kept
	under data/imports/, its extracted text ingested via CompanyProfile
	(searchable via hybrid_search / company context afterwards).
	Accepts the scoped clip token or the full API token."""
	import base64 as _b64

	body = request.get_json(force=True, silent=True)
	if not isinstance(body, dict):
		return jsonify({'error': 'JSON object body required'}), 400
	for field in ('text', 'url', 'title', 'filename', 'content_base64'):
		if field in body and body[field] is not None and not isinstance(body[field], str):
			return jsonify({'error': f'{field} must be a string'}), 400
	from core.bundle import writable_data_dir as _wdd
	from core.company_profile import get_company_profile

	imports_dir = _wdd() / 'imports'
	imports_dir.mkdir(parents=True, exist_ok=True)
	stamp = time.strftime('%Y%m%d-%H%M%S')
	filename = str(body.get('filename') or '').strip()
	if body.get('content_base64'):
		try:
			raw = _b64.b64decode(str(body['content_base64']), validate=True)
		except Exception:
			return jsonify({'error': 'content_base64 is not valid base64'}), 400
		if len(raw) > 10_000_000:
			return jsonify({'error': 'file too large (max 10MB)'}), 413
		import re as _re_imp

		safe_name = _re_imp.sub(r'[^A-Za-z0-9_.-]+', '-', filename).strip('-') or 'import.bin'
		stored = imports_dir / f'{stamp}-{safe_name}'
		stored.write_bytes(raw)
		suffix = stored.suffix.lower()
		try:
			if suffix == '.pdf':
				from core.knowledge_ingestion import _extract_pdf

				text = _extract_pdf(str(stored))
			elif suffix in ('.docx', '.doc'):
				from core.knowledge_ingestion import _extract_docx

				text = _extract_docx(str(stored))
			else:
				text = raw.decode('utf-8', errors='replace')
		except Exception as exc:
			return jsonify({'error': f'could not extract text from file: {exc}'}), 422
		title = str(body.get('title') or stored.name).strip()[:200]
	else:
		text = str(body.get('text') or '').strip()
		if not text:
			return jsonify({'error': 'text or content_base64 is required'}), 400
		url = str(body.get('url') or '').strip()
		if url and not url.startswith(('http://', 'https://')):
			return jsonify({'error': 'url must be http(s)'}), 400
		title = str(body.get('title') or 'Import').strip()[:200] or 'Import'
		stored = imports_dir / f"{stamp}-{(title[:40] or 'import')}.md"
		stored.write_text(text[:200000], encoding='utf-8')
	truncated = len(text) > 200_000
	result = get_company_profile().ingest_clip(title, str(body.get('url') or ''), text[:200000])
	return jsonify({'status': 'success', 'import_file': stored.name,
		'clip_file': result.get('clip_file'), 'chunks_added': result.get('chunks_added', 0),
		'chars': len(text), 'truncated': truncated})

@kb_bp.route('/notebook')
def notebook_page():
	return render_template('notebook.html')

@kb_bp.route('/personal')
def personal_page():
	return render_template('personal.html')

@kb_bp.route('/api/kb/search')
def kb_search():
	"""KB chunk search: ?query=&source=&order=relevance|source|newest|oldest&mode=hybrid|bm25|vector&limit=&offset="""
	from capabilities.kb_query import KbQueryCap

	return jsonify(KbQueryCap().search(
		query=str(request.args.get('query') or ''), source=str(request.args.get('source') or ''),
		order=str(request.args.get('order') or 'relevance'), mode=str(request.args.get('mode') or 'hybrid'),
		limit=arg_int('limit', 20), offset=arg_int('offset', 0)))

@kb_bp.route('/api/kb/documents')
def kb_documents():
	"""KB document listing: ?order=newest|oldest|name|chunks_desc&limit=&offset="""
	from capabilities.kb_query import KbQueryCap

	return jsonify(KbQueryCap().documents(
		order=str(request.args.get('order') or 'newest'),
		limit=arg_int('limit', 50), offset=arg_int('offset', 0)))

@kb_bp.route('/api/kb/stats')
def kb_stats():
	"""KB totals: chunks, documents, by-area (company/bookmarks/imports), vectors indexed."""
	from capabilities.kb_query import KbQueryCap

	return jsonify(KbQueryCap().stats())
