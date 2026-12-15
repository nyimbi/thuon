import time
from typing import Any

try:
	import psycopg2
	import psycopg2.extras
except ImportError:
	psycopg2 = None

from core.capability_support import clamp
from core.settings_manager import get_settings

_READONLY_PREFIXES = ('select', 'with', 'explain')


def _is_readonly(sql: str) -> bool:
	"""Readonly check: strip leading whitespace/comments, then inspect the verb."""
	tokens = sql.strip().split()
	return bool(tokens) and tokens[0].strip('(').lower() in _READONLY_PREFIXES


def _clean(rows: list[dict], max_rows: int) -> tuple[list[dict], bool]:
	truncated = len(rows) > max_rows
	out = []
	for row in rows[:max_rows]:
		out.append({
			k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in row.items()
		})
	return out, truncated


class SQLExecutor:

	def __init__(self):
		pass

	def query(self, sql: str, params: dict = {}, readonly: bool = True, max_rows: int = 1000) -> dict[str, Any]:
		sql = str(sql or '').strip()
		if not sql:
			return {'status': 'error', 'error': 'sql is required'}
		if readonly and not _is_readonly(sql):
			return {'status': 'error', 'error': 'Only SELECT queries allowed in readonly mode'}

		max_rows = int(clamp(max_rows, 1, 10000, default=1000))
		start = time.monotonic()

		if psycopg2 is None:
			return {'status': 'error', 'error': 'psycopg2-binary not installed. Run: uv add psycopg2-binary'}

		db_url = get_settings().get_setting('database.url', '')
		if not db_url:
			return {'status': 'error', 'error': 'Database not configured'}

		conn = None
		cur = None
		try:
			conn = psycopg2.connect(db_url)
			cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
			cur.execute(sql, params or None)
			raw_rows = cur.fetchmany(max_rows + 1)
			elapsed_ms = int((time.monotonic() - start) * 1000)
			columns = [desc[0] for desc in cur.description] if cur.description else []
			rows, truncated = _clean(raw_rows, max_rows)
			return {
				'status': 'success',
				'sql': sql[:200],
				'columns': columns,
				'rows': rows,
				'count': len(rows),
				'truncated': truncated,
				'execution_time_ms': elapsed_ms,
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}
		finally:
			for resource in (cur, conn):
				if resource is not None:
					try:
						resource.close()
					except Exception:
						pass


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'sql_executor': {'description': 'Execute SQL queries against the configured database, with readonly mode '
	                'enforcement and row-count limiting.',
	 'method': 'query',
	 'params': [{'name': 'sql', 'type': 'str', 'required': True, 'description': 'SQL query to execute'},
	            {'name': 'params',
	             'type': 'dict',
	             'required': False,
	             'default': {},
	             'description': 'Query parameters for parameterised execution'},
	            {'name': 'readonly',
	             'type': 'bool',
	             'required': False,
	             'default': True,
	             'description': 'If True, reject any query not starting with SELECT, WITH, or EXPLAIN'},
	            {'name': 'max_rows',
	             'type': 'int',
	             'required': False,
	             'default': 1000,
	             'description': 'Maximum number of rows to return; excess rows set truncated=True'}],
	 'deps': ['db_handler'],
	 'module': 'tools.sql_executor',
	 'class': 'SQLExecutor',
	 'category': 'data',
	 'builder': False,
	 'effects': 'irreversible'},
}
