# core/ast_safety.py
"""AST safety validation for generated code (capability_builder).

Generated capability code is parsed and walked before it may be
written to disk. The check is capability-based, not spelling-based:
import aliases are tracked, so `from os import system`, attribute
calls (`builtins.eval`, `importlib.import_module`), getattr with
dangerous literals, and bare dunder names are all caught alongside
the direct spellings. File-write opens and file-removal calls are
warnings (legitimate in generated caps); everything else blocks.
Design adapted from PersonalOS skills/safety validator — clean-room.
"""

import ast

_BANNED_IMPORT_ROOTS = {'subprocess', 'ctypes', 'multiprocessing', 'socket',
						'pty', 'webbrowser', 'importlib', 'builtins'}
_BANNED_IMPORT_MODULES = {'urllib.request', 'http.client'}
_BANNED_CALL_NAMES = {'eval', 'exec', 'compile', '__import__', 'input'}
_BANNED_ATTRS = {'system', 'popen', 'rmtree', 'eval', 'exec', 'compile',
				 'import_module', 'spawnl', 'spawnv', 'execl', 'execv',
				 'execle', 'execve', 'urlopen'}
_DANGEROUS_NAMES = _BANNED_CALL_NAMES | _BANNED_ATTRS | {
	'__class__', '__dict__', '__globals__', '__subclasses__', '__builtins__'}
_DANGEROUS_DUNDER = {'__class__', '__dict__', '__globals__', '__subclasses__',
					 '__builtins__', '__import__'}
_WARN_ATTRS = {'remove', 'unlink', 'rmdir', 'rename'}


def _module_banned(full: str) -> bool:
	root = full.split('.')[0]
	return root in _BANNED_IMPORT_ROOTS or full in _BANNED_IMPORT_MODULES


def validate_python(code: str) -> dict:
	"""Return {ok, violations, warnings}; ok=False iff violations exist."""
	violations: list[dict] = []
	warnings: list[dict] = []
	try:
		tree = ast.parse(str(code or ''))
	except SyntaxError as exc:
		return {'ok': False, 'violations': [{'line': getattr(exc, 'lineno', 0) or 0,
											  'rule': 'syntax_error', 'detail': str(exc)[:300]}],
				'warnings': []}
	# alias -> fully-qualified origin, for indirect-reference detection
	aliases: dict[str, str] = {}
	for node in ast.walk(tree):
		if isinstance(node, ast.Import):
			for alias in node.names:
				if _module_banned(alias.name):
					violations.append({'line': node.lineno, 'rule': 'banned_import',
									   'detail': f'import {alias.name}'})
				aliases[alias.asname or alias.name.split('.')[0]] = alias.name
		elif isinstance(node, ast.ImportFrom):
			mod = str(node.module or '')
			if _module_banned(mod):
				violations.append({'line': node.lineno, 'rule': 'banned_import',
								   'detail': f'from {mod} import ...'})
			for alias in node.names:
				local = alias.asname or alias.name
				aliases[local] = f'{mod}.{alias.name}'
				if alias.name in _DANGEROUS_NAMES or _module_banned(mod):
					violations.append({'line': node.lineno, 'rule': 'banned_import',
									   'detail': f'from {mod} import {alias.name}'})
	for node in ast.walk(tree):
		if isinstance(node, ast.Call):
			fn = node.func
			if isinstance(fn, ast.Name):
				if fn.id in _BANNED_CALL_NAMES or fn.id in _DANGEROUS_NAMES:
					violations.append({'line': node.lineno, 'rule': 'banned_call',
									   'detail': f'{fn.id}()'})
				elif fn.id == 'getattr' and len(node.args) >= 2:
					lit = node.args[1]
					if isinstance(lit, ast.Constant) and str(lit.value) in _DANGEROUS_NAMES:
						violations.append({'line': node.lineno, 'rule': 'getattr_dangerous',
										   'detail': f'getattr(..., {lit.value!r})'})
				elif fn.id == 'open':
					mode = ''
					if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
						mode = str(node.args[1].value)
					for kw in node.keywords:
						if kw.arg == 'mode' and isinstance(kw.value, ast.Constant):
							mode = str(kw.value.value)
					if any(c in mode for c in 'wax+'):
						warnings.append({'line': node.lineno, 'rule': 'file_write',
										   'detail': f'open() with mode {mode!r}'})
			elif isinstance(fn, ast.Attribute):
				origin = aliases.get(fn.value.id) if isinstance(fn.value, ast.Name) else None
				if fn.attr in _BANNED_ATTRS or fn.attr.startswith('exec'):
					violations.append({'line': node.lineno, 'rule': 'banned_call',
									   'detail': f'.{fn.attr}()'})
				elif origin and _module_banned(origin):
					violations.append({'line': node.lineno, 'rule': 'banned_call',
									   'detail': f'{origin}.{fn.attr}()'})
				elif fn.attr in _WARN_ATTRS:
					warnings.append({'line': node.lineno, 'rule': 'file_mutation',
									   'detail': f'.{fn.attr}()'})
		elif isinstance(node, ast.Attribute) and node.attr in _DANGEROUS_DUNDER:
			violations.append({'line': node.lineno, 'rule': 'dunder_access',
							   'detail': f'.{node.attr}'})
		elif isinstance(node, ast.Name) and node.id in _DANGEROUS_DUNDER | {'__builtins__'}:
			violations.append({'line': node.lineno, 'rule': 'dunder_access',
							   'detail': f'name {node.id}'})
	return {'ok': not violations, 'violations': violations, 'warnings': warnings}
