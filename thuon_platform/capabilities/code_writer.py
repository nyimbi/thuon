# capabilities/code_writer.py
# AI-powered code writing and execution capability.
# Uses an agent loop: write → execute → fix → confirm → return.

import json
import re

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call, text_engine

_LANGUAGES = {'python', 'javascript', 'typescript', 'bash', 'go', 'rust', 'java', 'sql'}


class CodeWriter:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def _run_agent(self, prompt: str) -> dict:
		"""Run the code agent and normalise its result envelope."""
		from core.agent_loop import code_agent
		result = code_agent().run(prompt)
		if not isinstance(result, dict):
			return {'answer': str(result or ''), 'status': 'degraded', 'warnings': ['agent returned a non-dict result']}
		result.setdefault('status', 'success')
		result.setdefault('warnings', [])
		return result

	def write_and_run(
		self,
		task_description: str,
		language: str = 'python',
		output_file: str = '',
		auto_install: bool = True,
	) -> dict:
		"""
		Write code to solve task_description, execute it, verify output, fix bugs.
		With auto_install=True, detects required packages and installs missing ones
		before execution via pip.

		Returns dict with keys: answer, code, output, iterations, tool_calls, status,
		  packages_installed (list).
		"""
		require_text(task_description=task_description)
		language = str(language or 'python').strip().lower()
		if language not in _LANGUAGES:
			raise ValueError(
				f'unsupported language {language!r}; expected one of {sorted(_LANGUAGES)}'
			)
		from core.agent_loop import code_agent

		install_note = (
			'If any import fails due to a missing package, use `pip install <package>` '
			'to install it before re-running. ' if auto_install else ''
		)
		prompt = (
			f"Task: {task_description}\n"
			f"Language: {language}\n"
			f"{'Save the result to: ' + output_file if output_file else ''}\n\n"
			f"Write correct, well-structured code. {install_note}"
			f"Execute it. Fix any errors. "
			f"Return the final verified code and its output."
		)
		result = self._run_agent(prompt)

		code = self._extract_code(result.get('answer', ''), language)
		result['code'] = code
		result['task'] = task_description

		# Detect and install packages if auto_install is on
		if auto_install and language == 'python' and code:
			installed = self._ensure_packages(code)
			if installed:
				result['packages_installed'] = installed

		return result

	@staticmethod
	def _extract_required_packages(code: str) -> list[str]:
		"""Parse top-level import statements and return unique package names."""
		packages: list[str] = []
		for line in (code or '').splitlines():
			line = line.strip()
			tokens = line.split()
			if line.startswith('import ') and len(tokens) >= 2:
				pkg = tokens[1].split('.')[0].split(',')[0].strip()
				if pkg.isidentifier():
					packages.append(pkg)
			elif line.startswith('from ') and len(tokens) >= 2:
				# Relative imports ("from . import x") have no installable package
				pkg = tokens[1].split('.')[0].strip()
				if pkg.isidentifier():
					packages.append(pkg)
		# Remove stdlib + builtins — only external packages need installing
		_stdlib = {
			'os', 'sys', 'json', 're', 'math', 'time', 'datetime', 'collections',
			'itertools', 'functools', 'pathlib', 'io', 'abc', 'typing', 'dataclasses',
			'enum', 'logging', 'subprocess', 'threading', 'multiprocessing', 'socket',
			'http', 'urllib', 'email', 'html', 'xml', 'csv', 'sqlite3', 'hashlib',
			'hmac', 'secrets', 'random', 'statistics', 'copy', 'string', 'textwrap',
			'traceback', 'warnings', 'contextlib', 'inspect', 'ast', 'dis', 'gc',
			'tempfile', 'shutil', 'glob', 'fnmatch', 'struct', 'base64', 'binascii',
			'codecs', 'unicodedata', 'locale', 'gettext', 'argparse', 'configparser',
			'platform', 'signal', 'queue', 'heapq', 'bisect', 'array', 'weakref',
			'operator', 'pprint', 'reprlib', 'numbers', 'decimal', 'fractions',
		}
		return list(dict.fromkeys(p for p in packages if p not in _stdlib))

	def _ensure_packages(self, code: str) -> list[str]:
		"""Install any packages imported in code that are not already importable."""
		import importlib
		import subprocess
		import sys as _sys
		sys_exe = _sys.executable or 'python3'
		packages = self._extract_required_packages(code)
		installed: list[str] = []
		for pkg in packages:
			# Map common import names to PyPI names
			pypi_name = {
				'cv2': 'opencv-python', 'PIL': 'Pillow', 'sklearn': 'scikit-learn',
				'bs4': 'beautifulsoup4', 'yaml': 'pyyaml', 'dotenv': 'python-dotenv',
			}.get(pkg, pkg)
			try:
				importlib.import_module(pkg)
			except Exception:
				try:
					subprocess.run(
						[sys_exe, '-m', 'pip', 'install', '--quiet', pypi_name],
						check=True, capture_output=True, timeout=180,
					)
					installed.append(pypi_name)
				except Exception:
					pass
		return installed

	def explain_code(self, code: str, detail_level: str = 'medium') -> dict:
		"""Explain what a piece of code does, its complexity, and potential issues."""
		require_text(code=code)
		prompt = (
			f"You are a senior software engineer. Explain the following code.\n\n"
			f"Detail level: {detail_level}\n\n"
			f"```\n{code}\n```\n\n"
			f"Return JSON with keys: summary, line_by_line (list of {{line_range, explanation}}), "
			f"time_complexity, space_complexity, potential_bugs (list), "
			f"improvement_suggestions (list), dependencies (list)."
		)
		result = structured_call(
			text_engine(self.ai_engine), prompt,
			required_keys=['summary'],
			optional_keys=['time_complexity', 'space_complexity', 'potential_bugs',
			               'improvement_suggestions', 'dependencies'],
		)
		line_by_line = []
		for item in result.get('line_by_line') if isinstance(result.get('line_by_line'), list) else []:
			if isinstance(item, dict) and item.get('line_range'):
				line_by_line.append({
					'line_range': str(item['line_range']),
					'explanation': str(item.get('explanation') or ''),
				})
		out: dict = {
			'summary': str(result.get('summary') or ''),
			'line_by_line': line_by_line,
			'time_complexity': str(result.get('time_complexity') or ''),
			'space_complexity': str(result.get('space_complexity') or ''),
			'potential_bugs': string_list(result.get('potential_bugs')),
			'improvement_suggestions': string_list(result.get('improvement_suggestions')),
			'dependencies': string_list(result.get('dependencies')),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': list(result.get('warnings') or []),
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out

	def review_and_fix(self, code: str, error_message: str = '') -> dict:
		"""
		Review code for bugs, fix them, and verify the fix runs correctly.
		Uses the agent loop to execute the fixed code.
		"""
		require_text(code=code)
		from core.agent_loop import code_agent

		prompt = (
			f"Review and fix the following code.\n\n"
			f"{'Error message: ' + error_message if error_message else 'Find and fix any bugs.'}\n\n"
			f"```python\n{code}\n```\n\n"
			f"Fix all issues, run the corrected code to verify it works, then return the fixed version."
		)
		result = self._run_agent(prompt)
		result['original_code'] = code
		result['fixed_code'] = self._extract_code(result.get('answer', ''))
		return result

	def generate_tests(self, code: str, framework: str = 'pytest') -> dict:
		"""Generate a test suite for the given code and run it."""
		require_text(code=code)
		from core.agent_loop import code_agent

		prompt = (
			f"Write a comprehensive {framework} test suite for this code, "
			f"then execute the tests and report results.\n\n"
			f"```python\n{code}\n```\n\n"
			f"Cover: happy path, edge cases, error conditions. Run the tests."
		)
		result = self._run_agent(prompt)
		result['test_code'] = self._extract_code(result.get('answer', ''))
		result['framework'] = framework
		return result

	@staticmethod
	def _extract_code(text: str, language: str = 'python') -> str:
		"""Extract the first code block from a markdown-formatted string."""
		text = text or ''
		pattern = rf'```{language}\s*(.*?)```'
		match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
		if match:
			return match.group(1).strip()
		# Fallback: any code block
		match = re.search(r'```\w*\s*(.*?)```', text, re.DOTALL)
		if match:
			return match.group(1).strip()
		return ''


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'code_writer': {'description': 'Writes, executes, and debugs code using an agent loop. Supports Python code '
	                'generation, test writing, code review, and bug fixing.',
	 'method': 'write_and_run',
	 'params': [{'name': 'task_description', 'type': 'str', 'required': True},
	            {'name': 'language', 'type': 'str', 'required': False, 'default': 'python'},
	            {'name': 'output_file', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'auto_install', 'type': 'bool', 'required': False, 'default': True}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.code_writer',
	 'class': 'CodeWriter',
	 'category': 'dev',
	 'builder': False,
	 'effects': 'write'},
}
