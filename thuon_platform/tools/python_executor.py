import sys
import subprocess
import tempfile
import os
import time
from typing import Any

from core.capability_support import clamp, require_text

_MAX_CODE_CHARS = 100_000
_MAX_OUTPUT_CHARS = 10_000


class PythonExecutor:

	def execute(self, code: str, timeout: int = 30) -> dict[str, Any]:
		try:
			require_text(code=code)
			if len(code) > _MAX_CODE_CHARS:
				return {
					'status': 'error',
					'error': f'code exceeds {_MAX_CODE_CHARS} characters',
				}
			timeout = int(clamp(timeout, 1, 120, default=30))
			tmp_path = None
			start = time.monotonic()
			try:
				with tempfile.NamedTemporaryFile(suffix='.py', delete=False, mode='w') as tmp:
					tmp.write(code)
					tmp_path = tmp.name

				result = subprocess.run(
					[sys.executable, tmp_path],
					capture_output=True,
					text=True,
					timeout=timeout,
				)

				elapsed_ms = int((time.monotonic() - start) * 1000)
				stdout = (result.stdout or '')[:_MAX_OUTPUT_CHARS]
				stderr = (result.stderr or '')[:_MAX_OUTPUT_CHARS]
				truncated = (
					len(result.stdout or '') > _MAX_OUTPUT_CHARS
					or len(result.stderr or '') > _MAX_OUTPUT_CHARS
				)

				return {
					'status': 'success' if result.returncode == 0 else 'error',
					'stdout': stdout,
					'stderr': stderr,
					'returncode': result.returncode,
					'execution_time_ms': elapsed_ms,
					'truncated': truncated,
				}

			except subprocess.TimeoutExpired:
				elapsed_ms = int((time.monotonic() - start) * 1000)
				return {
					'status': 'error',
					'error': f'execution timed out after {timeout}s',
					'stdout': '',
					'stderr': '',
					'returncode': -1,
					'execution_time_ms': elapsed_ms,
					'truncated': False,
				}

			finally:
				if tmp_path and os.path.exists(tmp_path):
					os.unlink(tmp_path)

		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'python_executor': {'description': 'Execute arbitrary Python code in an isolated subprocess and return stdout, '
	                'stderr, returncode, and timing.',
	 'method': 'execute',
	 'params': [{'name': 'code',
	             'type': 'str',
	             'required': True,
	             'description': 'Python source code to execute'},
	            {'name': 'timeout',
	             'type': 'int',
	             'required': False,
	             'default': 30,
	             'description': 'Max execution time in seconds before killing the subprocess'}],
	 'deps': [],
	 'module': 'tools.python_executor',
	 'class': 'PythonExecutor',
	 'category': 'dev',
	 'builder': False,
	 'effects': 'irreversible'},
}
