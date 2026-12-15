# capabilities/extract_to_table.py
"""General text -> structured rows -> spreadsheet extraction.

The missing middle between ingest (clip/import/message query) and
analysis: deterministic parsers for M-Pesa SMS and key/value or tabular
text, LLM extraction when an engine is available, then CSV/XLSX output
under data/exports/. Compose in pipelines:
imessage.query -> extract_to_table.from_messages -> spreadsheet.
"""

import csv
import io
import json
import re
import time
from pathlib import Path

from core.capability_support import parse_items_value, require_text, text_engine

_CODE_RE = re.compile(r'\b([A-Z][A-Z0-9]{9})\b')
_AMOUNT_RE = re.compile(r'KSh\s*([\d,]+(?:\.\d{2})?)', re.I)
_BALANCE_RE = re.compile(r'balance is KSh\s*([\d,]+(?:\.\d{2})?)', re.I)
_PHONE_RE = re.compile(r'\b(0\d{9}|254\d{9})\b')
_ACCOUNT_RE = re.compile(r'\baccount\s+([\w-]+)', re.I)
_DATE_RE = re.compile(r'\bon\s+(\d{2})/(\d{2})/(\d{2})\b')
_FROM_RE = re.compile(r'\bfrom\s+(.+?)(?:\s+\d{9,}|\.|$)', re.S)
_TO_RE = re.compile(r'\bsent to\s+(.+?)(?:\s+\d{9,}| for account|\.| on \d|$)', re.S)
_WITHDRAW_RE = re.compile(r'\bwithdrawn\b.*?\bfrom\s+(.+?)(?:\.|$)', re.S)


def _money(text: str) -> float:
	try:
		return float(str(text).replace(',', ''))
	except (TypeError, ValueError):
		return 0.0


def _mpesa_type(low: str) -> str:
	if 'withdrawn' in low:
		return 'withdrawal'
	if 'airtime' in low:
		return 'airtime'
	if 'received' in low or 'you have received' in low:
		return 'received'
	if 'sent to' in low:
		return 'sent'
	if 'deposit' in low:
		return 'deposit'
	if 'paid' in low:
		return 'payment'
	return 'unknown'


def parse_mpesa_message(text: str, date: str = '', handle: str = '') -> dict | None:
	raw = str(text or '')
	amounts = _AMOUNT_RE.findall(raw)
	if not amounts:
		return None
	low = raw.lower()
	amount = _money(amounts[0])
	code_m = _CODE_RE.search(raw)
	bal_m = _BALANCE_RE.search(raw)
	phone_m = _PHONE_RE.search(raw)
	acct_m = _ACCOUNT_RE.search(raw)
	counterparty = ''
	for pattern in (_FROM_RE, _TO_RE, _WITHDRAW_RE):
		m = pattern.search(raw)
		if m:
			counterparty = re.sub(r'\s+', ' ', m.group(1)).strip(' .')[:80]
			break
	msg_date = str(date or '')[:10]
	if not msg_date:
		dm = _DATE_RE.search(raw)
		if dm:
			msg_date = f'20{dm.group(3)}-{dm.group(2)}-{dm.group(1)}'
	return {
		'code': code_m.group(1) if code_m else '',
		'type': _mpesa_type(low),
		'amount': amount,
		'currency': 'KES',
		'counterparty': counterparty,
		'phone': phone_m.group(1) if phone_m else '',
		'account': acct_m.group(1) if acct_m else '',
		'balance': _money(bal_m.group(1)) if bal_m else None,
		'date': msg_date,
		'handle': str(handle or ''),
		'raw_text': raw[:500],
	}


def _kv_blocks(text: str) -> list[dict]:
	rows: list[dict] = []
	current: dict = {}
	for line in str(text or '').splitlines():
		stripped = line.strip()
		if not stripped:
			if current:
				rows.append(current)
				current = {}
			continue
		m = re.match(r'^([^:]{1,40}):\s*(.*)$', stripped)
		if m:
			current[m.group(1).strip().lower().replace(' ', '_')] = m.group(2).strip()
	if current:
		rows.append(current)
	return rows


def _tabular(text: str) -> list[dict]:
	lines = [l for l in str(text or '').splitlines() if l.strip()]
	if len(lines) < 2:
		return []
	delim = '\t' if '\t' in lines[0] else ','
	try:
		reader = csv.reader(io.StringIO('\n'.join(lines)), delimiter=delim)
		header = next(reader, None)
		if not header:
			return []
		return [dict(zip(header, [c.strip() for c in row], strict=False))
				for row in reader if any(c.strip() for c in row)]
	except Exception:
		return []


def _llm_rows(ai_engine, text: str, kind: str, schema: str) -> list[dict] | None:
	if ai_engine is None:
		return None
	cols = str(schema or '').strip()
	prompt = (
		'Extract structured records from the text below. Reply ONLY a JSON array of objects'
		+ (f' with keys: {cols}.' if cols else '.')
		+ f'\nKind: {kind or "generic"}\n\n{str(text)[:12000]}'
	)
	try:
		raw = text_engine(ai_engine).generate_text(prompt)
	except Exception:
		return None
	raw = str(raw or '')
	m = re.search(r'\[.*\]', raw, re.S)
	if not m:
		return None
	try:
		parsed = json.loads(m.group(0))
	except Exception:
		return None
	if isinstance(parsed, list):
		return [r for r in parsed if isinstance(r, dict)]
	return None


def _write_spreadsheet(rows: list[dict], filename: str, fmt: str) -> dict:
	from core.bundle import writable_data_dir

	stem = re.sub(r'[^A-Za-z0-9_.-]+', '-', str(filename or 'extract').strip()).strip('-') or 'extract'
	out_dir = writable_data_dir() / 'exports'
	out_dir.mkdir(parents=True, exist_ok=True)
	columns: list[str] = []
	for r in rows:
		for k in r:
			if k not in columns:
				columns.append(k)
	written: dict = {}
	want = str(fmt or 'xlsx').lower()
	stamp = time.strftime('%Y%m%d-%H%M%S')
	if want in ('csv', 'both', 'xlsx', 'xls'):
		csv_path = out_dir / f'{stem}-{stamp}.csv'
		with csv_path.open('w', newline='', encoding='utf-8') as fh:
			writer = csv.DictWriter(fh, fieldnames=columns or ['value'], extrasaction='ignore')
			writer.writeheader()
			for r in rows:
				writer.writerow(r)
		written['csv_path'] = str(csv_path)
	if want in ('xlsx', 'xls', 'both'):
		try:
			from openpyxl import Workbook

			wb = Workbook()
			ws = wb.active
			assert ws is not None  # a fresh Workbook always has an active sheet
			ws.title = stem[:31] or 'extract'
			ws.append(columns or ['value'])
			for r in rows:
				ws.append([r.get(c, '') for c in (columns or ['value'])])
			xlsx_path = out_dir / f'{stem}-{stamp}.xlsx'
			wb.save(str(xlsx_path))
			written['xlsx_path'] = str(xlsx_path)
		except Exception as exc:
			written['xlsx_error'] = str(exc)[:200]
	return written


class ExtractToTableCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def _finish(self, rows: list[dict], kind: str, output: str, filename: str, skipped: int = 0) -> dict:
		result: dict = {'status': 'success', 'kind': kind, 'rows': rows,
						'row_count': len(rows), 'preview': rows[:5], 'skipped': skipped}
		if str(output or '').lower() not in ('', 'none', 'rows'):
			result.update(_write_spreadsheet(rows, filename, output))
		return result

	def extract(self, text: str = '', kind: str = 'generic', schema: str = '',
				output: str = 'xlsx', filename: str = 'extract') -> dict:
		"""Default method: extract rows from free text and write a spreadsheet."""
		require_text(text=text)
		kind = str(kind or 'generic').lower()
		rows: list[dict] = []
		skipped = 0
		if kind == 'mpesa':
			for line in str(text).splitlines():
				if not line.strip():
					continue
				parsed = parse_mpesa_message(line)
				if parsed:
					rows.append(parsed)
				else:
					skipped += 1
		else:
			rows = _llm_rows(self.ai_engine, str(text), kind, schema) or []
			if not rows:
				rows = _kv_blocks(str(text)) or _tabular(str(text))
		return self._finish(rows, kind, output, filename, skipped)

	def from_messages(self, messages: str = '', kind: str = 'mpesa',
					  output: str = 'xlsx', filename: str = 'mpesa_extract') -> dict:
		"""Extract from an imessage.query-style {messages:[{text,date,handle}]} payload."""
		parsed = parse_items_value(messages)
		# parse_items_value wraps a bare dict in a list, so an
		# imessage.query-shaped {"messages": [...]} arrives as [{...}].
		if isinstance(parsed, dict) and isinstance(parsed.get('messages'), list):
			items = parsed['messages']
		elif isinstance(parsed, list) and len(parsed) == 1 and isinstance(parsed[0], dict) \
				and isinstance(parsed[0].get('messages'), list):
			items = parsed[0]['messages']
		else:
			items = parsed
		if not isinstance(items, list):
			return {'status': 'error', 'error': 'messages must be a JSON list or {messages: [...]} from imessage.query'}
		rows: list[dict] = []
		skipped = 0
		for item in items:
			if not isinstance(item, dict):
				skipped += 1
				continue
			text = str(item.get('text') or '')
			if str(kind or 'mpesa').lower() == 'mpesa':
				row = parse_mpesa_message(text, date=str(item.get('date') or ''), handle=str(item.get('handle') or ''))
				if row:
					rows.append(row)
				else:
					skipped += 1
			else:
				rows.extend(_kv_blocks(text))
		return self._finish(rows, str(kind or 'mpesa'), output, filename, skipped)

	def from_file(self, file_path: str = '', kind: str = 'generic', schema: str = '',
				  output: str = 'xlsx', filename: str = 'extract') -> dict:
		"""Extract from a local text/pdf/docx/csv file (same extractors as KB ingestion)."""
		require_text(file_path=file_path)
		path = Path(str(file_path)).expanduser()
		if not path.is_file():
			return {'status': 'error', 'error': f'file not found: {file_path}'}
		suffix = path.suffix.lower()
		try:
			if suffix == '.pdf':
				from core.knowledge_ingestion import _extract_pdf

				text = _extract_pdf(str(path))
			elif suffix in ('.docx', '.doc'):
				from core.knowledge_ingestion import _extract_docx

				text = _extract_docx(str(path))
			else:
				text = path.read_text(encoding='utf-8', errors='replace')
		except Exception as exc:
			return {'status': 'error', 'error': f'could not read {path}: {str(exc)[:200]}'}
		result = self.extract(text=text, kind=kind, schema=schema, output=output,
							  filename=filename or path.stem)
		result['source_file'] = str(path)
		return result

	def status(self) -> dict:
		try:
			import openpyxl  # noqa: F401

			xlsx = True
		except Exception:
			xlsx = False
		return {'status': 'success', 'configured': True, 'xlsx_available': xlsx,
				'llm_available': self.ai_engine is not None}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'extract_to_table': {'description': 'General text -> structured rows -> spreadsheet extraction: M-Pesa SMS parser, '
	                'key/value and CSV/TSV parsers, LLM extraction when an engine is available; writes '
	                'CSV/XLSX under data/exports/. Compose after imessage.query or clip/import '
	                'ingestion.',
	 'method': 'extract',
	 'params': [{'name': 'text',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Free text, M-Pesa messages (one per line), key/value blocks, or '
	                            'CSV/TSV'},
	            {'name': 'kind',
	             'type': 'str',
	             'required': False,
	             'default': 'generic',
	             'description': 'generic | mpesa | receipt'},
	            {'name': 'schema',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional comma-separated output columns for LLM extraction'},
	            {'name': 'output',
	             'type': 'str',
	             'required': False,
	             'default': 'xlsx',
	             'description': 'xlsx | csv | both | none (rows only)'},
	            {'name': 'filename',
	             'type': 'str',
	             'required': False,
	             'default': 'extract',
	             'description': 'Spreadsheet basename (timestamp appended)'}],
	 'deps': [],
	 'module': 'capabilities.extract_to_table',
	 'class': 'ExtractToTableCap',
	 'category': 'analytics',
	 'builder': True,
	 'effects': 'write'},
}
