# core/ast_safety.py
"""AST safety validation for generated code (capability_builder).

Generated capability code is parsed and walked before it may be
written to disk: banned imports (subprocess/ctypes/socket/...),
banned calls (eval/exec/__import__/os.system/shutil.rmtree ...),
and dangerous dunder access are violations; file-write opens and
file-removal calls are warnings. Design adapted from PersonalOS
skills/safety validator — clean-room.
"""

import ast

_BANNED_IMPORTS = {'subprocess', 'ctypes', 'multiprocessing', 'socket',
				   'pty', 'webbrowser', 'asyncio.subprocess'}
_BANNED_CALLS = {'eval', 'exec', 'compile', '__import__', 'input'}
_BANNED_ATTRS = {'system', 'popen', 'rmtree'}
_DANGEROUS_DUNDER = {'__class__', '__dict__', '__globals__', '__subclasses__',
					 '__builtins__', '__import__'}
_WARN_ATTRS = {'remove', 'unlink', 'rmdir', 'rename'}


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
	for node in ast.walk(tree):
		if isinstance(node, ast.Import):
			for alias in node.names:
				root = alias.name.split('.')[0]
				full = alias.name
				if root in _BANNED_IMPORTS or full in _BANNED_IMPORTS:
					violations.append({'line': node.lineno, 'rule': 'banned_import',
									   'detail': f'import {alias.name}'})
		elif isinstance(node, ast.ImportFrom):
			mod = str(node.module or '')
			root = mod.split('.')[0]
			if root in _BANNED_IMPORTS or mod in _BANNED_IMPORTS:
				violations.append({'line': node.lineno, 'rule': 'banned_import',
								   'detail': f'from {mod} import ...'})
		elif isinstance(node, ast.Call):
			fn = node.func
			if isinstance(fn, ast.Name) and fn.id in _BANNED_CALLS:
				violations.append({'line': node.lineno, 'rule': 'banned_call',
								   'detail': f'{fn.id}()'})
			elif isinstance(fn, ast.Attribute) and fn.attr in _BANNED_ATTRS:
				violations.append({'line': node.lineno, 'rule': 'banned_call',
								   'detail': f'.{fn.attr}()'})
			elif isinstance(fn, ast.Attribute) and fn.attr in _WARN_ATTRS:
				warnings.append({'line': node.lineno, 'rule': 'file_mutation',
								   'detail': f'.{fn.attr}()'})
			if isinstance(fn, ast.Name) and fn.id == 'open' and node.args:
				mode_node = node.args[1] if len(node.args) > 1 else None
				mode = ''
				if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str):
					mode = mode_node.value
				for kw in node.keywords:
					if kw.arg == 'mode' and isinstance(kw.value, ast.Constant):
						mode = str(kw.value.value)
				if any(c in mode for c in 'wax+'):
					warnings.append({'line': node.lineno, 'rule': 'file_write',
									   'detail': f'open() with mode {mode!r}'})
		elif isinstance(node, ast.Attribute) and node.attr in _DANGEROUS_DUNDER:
			violations.append({'line': node.lineno, 'rule': 'dunder_access',
							   'detail': f'.{node.attr}'})
	return {'ok': not violations, 'violations': violations, 'warnings': warnings}
