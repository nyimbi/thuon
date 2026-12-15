from pathlib import Path
from typing import Any

from core.capability_support import clamp, require_text

_WRITE_MODES = ('w', 'a', 'x')
_MAX_LIST = 2000
_PROTECTED = {Path('/'), Path.home().resolve(), Path.cwd().resolve()}


class FileWriter:

	def write(self, file_path: str, content: str, mode: str = 'w', create_dirs: bool = True) -> dict[str, Any]:
		try:
			require_text(file_path=file_path)
			if not isinstance(content, str):
				return {'status': 'error', 'error': 'content must be a string'}
			if mode not in _WRITE_MODES:
				return {'status': 'error', 'error': f'mode must be one of {_WRITE_MODES}, got {mode!r}'}
			path = Path(file_path)
			if path.is_dir():
				return {'status': 'error', 'error': f'{file_path} is a directory'}
			if create_dirs:
				path.parent.mkdir(parents=True, exist_ok=True)
			with open(path, mode, encoding='utf-8') as f:
				f.write(content)
			return {
				'status': 'success',
				'path': str(path.resolve()),
				'size_bytes': path.stat().st_size,
				'mode': mode,
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def read_file(self, file_path: str, max_chars: int = 50000) -> dict[str, Any]:
		try:
			path = Path(file_path)
			max_chars = int(clamp(max_chars, 1, 1_000_000, default=50000))
			size_bytes = path.stat().st_size
			with open(path, 'r', encoding='utf-8') as f:
				content = f.read(max_chars)
			truncated = len(content) == max_chars and size_bytes > max_chars
			return {
				'status': 'success',
				'path': str(path.resolve()),
				'content': content,
				'size_bytes': size_bytes,
				'truncated': truncated,
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def list_files(self, directory: str, pattern: str = '*', recursive: bool = False) -> dict[str, Any]:
		try:
			path = Path(directory)
			if not path.is_dir():
				return {'status': 'error', 'error': f'Not a directory: {directory}'}
			glob_fn = path.rglob if recursive else path.glob
			files = []
			for item in glob_fn(pattern):
				try:
					size = item.stat().st_size if item.exists() else 0
				except OSError:
					size = 0
				files.append({
					'name': item.name,
					'path': str(item.resolve()),
					'size_bytes': size,
					'is_dir': item.is_dir(),
				})
				if len(files) >= _MAX_LIST:
					break
			return {
				'status': 'success',
				'directory': str(path.resolve()),
				'files': files,
				'count': len(files),
				'truncated': len(files) >= _MAX_LIST,
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def delete_file(self, file_path: str) -> dict[str, Any]:
		try:
			path = Path(file_path)
			resolved = path.resolve()
			if resolved in _PROTECTED:
				return {'status': 'error', 'error': f'refusing to delete protected path {resolved}'}
			if not path.exists() and not path.is_symlink():
				return {'status': 'error', 'error': f'File not found: {file_path}'}
			if path.is_dir() and not path.is_symlink():
				return {'status': 'error', 'error': f'{file_path} is a directory; delete_file removes files only'}
			path.unlink()
			return {'status': 'success', 'path': str(resolved), 'deleted': True}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'file_writer': {'description': 'Read, write, list, and delete files on the local filesystem using stdlib pathlib '
	                'only.',
	 'method': 'write',
	 'params': [{'name': 'file_path',
	             'type': 'str',
	             'required': True,
	             'description': 'Destination file path to write.'},
	            {'name': 'content',
	             'type': 'str',
	             'required': True,
	             'description': 'Text content to write to the file.'},
	            {'name': 'mode',
	             'type': 'str',
	             'required': False,
	             'default': 'w',
	             'description': "File open mode: 'w' (overwrite) or 'a' (append)."},
	            {'name': 'create_dirs',
	             'type': 'bool',
	             'required': False,
	             'default': True,
	             'description': 'Create parent directories if they do not exist.'}],
	 'deps': [],
	 'module': 'tools.file_writer',
	 'class': 'FileWriter',
	 'category': 'data',
	 'builder': False,
	 'effects': 'write'},
}
