import csv
import os
from typing import Any

try:
	import openpyxl
except ImportError:
	openpyxl = None

from core.capability_support import clamp


def _clean_headers(raw) -> list[str]:
	"""Make header names non-empty and unique so rows keep every column."""
	out: list[str] = []
	counts: dict[str, int] = {}
	for i, value in enumerate(raw):
		base = str(value).strip() if value not in (None, '') else f'column_{i + 1}'
		counts[base] = counts.get(base, 0) + 1
		out.append(base if counts[base] == 1 else f'{base}_{counts[base]}')
	return out


def _clean_row(row: dict, headers: list[str]) -> dict:
	clean: dict = {}
	for idx, (key, value) in enumerate(row.items()):
		if key is None:
			extras = value if isinstance(value, list) else [value]
			for j, extra in enumerate(extras):
				clean[f'extra_{j + 1}'] = extra
		else:
			clean[headers[idx] if idx < len(headers) else str(key)] = value
	return clean


class ExcelReader:

	def read(self, file_path: str, sheet_name: str = '', max_rows: int = 500) -> dict[str, Any]:
		try:
			if not os.path.exists(file_path):
				return {'status': 'error', 'error': f'File not found: {file_path}'}

			max_rows = int(clamp(max_rows, 1, 10000, default=500))
			ext = os.path.splitext(file_path)[1].lower()

			if ext == '.csv':
				return self._read_csv(file_path, max_rows)
			elif ext == '.xlsx':
				return self._read_xlsx(file_path, sheet_name, max_rows)
			else:
				return {'status': 'error', 'error': f'Unsupported file type: {ext}. Supported: .xlsx, .csv'}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def _read_csv(self, file_path: str, max_rows: int) -> dict[str, Any]:
		try:
			with open(file_path, newline='', encoding='utf-8-sig') as f:
				reader = csv.DictReader(f)
				headers = _clean_headers(reader.fieldnames or [])
				rows: list[dict] = []
				truncated = False
				for i, row in enumerate(reader):
					if i >= max_rows:
						truncated = True
						break
					rows.append(_clean_row(row, headers))

			sheet = {
				'name': os.path.basename(file_path),
				'headers': headers,
				'rows': rows,
				'row_count': len(rows),
				'col_count': len(headers),
			}
			return {
				'status': 'success',
				'file_path': file_path,
				'sheets': [sheet],
				'sheet_count': 1,
				'truncated': truncated,
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def _read_xlsx(self, file_path: str, sheet_name: str, max_rows: int) -> dict[str, Any]:
		try:
			if openpyxl is None:
				return {'status': 'error', 'error': 'Package openpyxl not installed. Run: uv add openpyxl'}

			wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
			sheet_names = [sheet_name] if sheet_name else wb.sheetnames
			sheets: list[dict] = []
			truncated = False

			for name in sheet_names:
				if name not in wb.sheetnames:
					return {'status': 'error', 'error': f'Sheet not found: {name}'}

				ws = wb[name]
				rows_iter = ws.iter_rows(values_only=True)

				# first row is headers
				try:
					header_row = next(rows_iter)
				except StopIteration:
					sheets.append({'name': name, 'headers': [], 'rows': [], 'row_count': 0, 'col_count': 0})
					continue

				headers = _clean_headers(list(header_row))
				rows: list[dict] = []

				for i, row in enumerate(rows_iter):
					if i >= max_rows:
						truncated = True
						break
					# strict=False: a short row keeps its named columns instead of
					# raising; openpyxl pads ragged rows to the sheet width.
					rows.append(dict(zip(headers, [str(v) if v is not None else '' for v in row],
										strict=False)))

				sheets.append({
					'name': name,
					'headers': headers,
					'rows': rows,
					'row_count': len(rows),
					'col_count': len(headers),
				})

			wb.close()
			return {
				'status': 'success',
				'file_path': file_path,
				'sheets': sheets,
				'sheet_count': len(sheets),
				'truncated': truncated,
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'excel_reader': {'description': 'Read .xlsx and .csv files, returning headers and row data per sheet with optional '
	                'sheet filtering and row limit.',
	 'method': 'read',
	 'params': [{'name': 'file_path',
	             'type': 'str',
	             'required': True,
	             'description': 'Absolute or relative path to the .xlsx or .csv file.'},
	            {'name': 'sheet_name',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Sheet name to read (xlsx only). Empty string reads all sheets.'},
	            {'name': 'max_rows',
	             'type': 'int',
	             'required': False,
	             'default': 500,
	             'description': 'Maximum rows to return per sheet.'}],
	 'deps': [],
	 'module': 'tools.excel_reader',
	 'class': 'ExcelReader',
	 'category': 'data',
	 'builder': False,
	 'effects': 'write'},
}
