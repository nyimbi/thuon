# capabilities/system_optimize.py
"""Cross-platform laptop audit + safe optimization planning.

Read-only by default: audit() measures, plan() suggests with sizes,
purge_caches() deletes only allowlisted regenerable cache directories
(dry-run unless explicitly disabled). No service/process killing, no
registry edits, nothing outside the user's home cache dirs.
"""

import os
import platform
import shutil
import subprocess
from pathlib import Path


def _dir_size_mb(path: Path, cap_entries: int = 20000) -> float:
	total = 0
	seen = 0
	try:
		for root, dirs, files in os.walk(path):
			seen += len(dirs) + len(files)
			if seen > cap_entries:
				break
			for name in files:
				try:
					total += (Path(root) / name).stat().st_size
				except OSError:
					continue
	except OSError:
		pass
	return round(total / (1024 * 1024), 1)


def _memory() -> dict | None:
	system = platform.system()
	try:
		if system == 'Linux':
			info = {}
			for line in Path('/proc/meminfo').read_text().splitlines():
				parts = line.split()
				if len(parts) >= 2:
					info[parts[0].rstrip(':')] = int(parts[1])
			total = info.get('MemTotal', 0)
			avail = info.get('MemAvailable', 0)
			if total:
				return {'total_mb': round(total / 1024), 'available_mb': round(avail / 1024),
						'used_pct': round(100.0 * (total - avail) / total, 1)}
		elif system == 'Darwin':
			out = subprocess.run(['vm_stat'], capture_output=True, text=True, timeout=10).stdout or ''
			page = 16384
			pages = {}
			for line in out.splitlines():
				if 'page size of' in line:
					for tok in line.replace('.', ' ').split():
						if tok.isdigit():
							page = int(tok)
				for key in ('free', 'active', 'inactive', 'wired down', 'compressor'):
					if line.strip().lower().startswith(key):
						val = line.split(':')[-1].strip().rstrip('.')
						if val.isdigit():
							pages[key] = int(val)
			free = pages.get('free', 0) + pages.get('inactive', 0)
			total_pages = sum(pages.values())
			if total_pages:
				total_mb = total_pages * page / (1024 * 1024)
				return {'total_mb': round(total_mb), 'available_mb': round(free * page / (1024 * 1024)),
						'used_pct': round(100.0 * (total_pages - free) / total_pages, 1)}
		elif system == 'Windows':
			import ctypes

			class _MS(ctypes.Structure):
				_fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
							('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
							('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
							('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
							('ullAvailExtendedVirtual', ctypes.c_ulonglong)]

			ms = _MS()
			ms.dwLength = ctypes.sizeof(ms)
			if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):  # pyrefly: ignore[missing-attribute]  # Windows-only attr
				return {'total_mb': round(ms.ullTotalPhys / (1024 * 1024)),
						'available_mb': round(ms.ullAvailPhys / (1024 * 1024)),
						'used_pct': float(ms.dwMemoryLoad)}
	except Exception:
		return None
	return None


def _battery_pct() -> int | None:
	try:
		if platform.system() == 'Darwin':
			out = subprocess.run(['pmset', '-g', 'batt'], capture_output=True, text=True, timeout=10).stdout or ''
			for tok in out.replace(';', ' ').split():
				if tok.endswith('%') and tok[:-1].isdigit():
					return int(tok[:-1])
		elif platform.system() == 'Linux':
			for bat in sorted(Path('/sys/class/power_supply').glob('BAT*')):
				cap = bat / 'capacity'
				if cap.exists():
					return int(cap.read_text().strip())
	except Exception:
		return None
	return None


def _top_processes(count: int = 8) -> list[dict]:
	if platform.system() == 'Windows':
		return []
	try:
		out = subprocess.run(['ps', '-eo', 'pcpu,pmem,comm', '-r'], capture_output=True, text=True, timeout=10).stdout or ''
	except Exception:
		return []
	procs = []
	for line in out.splitlines()[1:]:
		parts = line.split(None, 2)
		if len(parts) < 3:
			continue
		try:
			procs.append({'cpu_pct': float(parts[0]), 'mem_pct': float(parts[1]), 'name': parts[2].strip()})
		except ValueError:
			continue
		if len(procs) >= count:
			break
	return procs


def _cache_dirs() -> list[tuple[str, Path]]:
	home = Path.home()
	out = [('user-cache', home / '.cache')]
	if platform.system() == 'Darwin':
		out.append(('macos-caches', home / 'Library' / 'Caches'))
	return [(label, p) for label, p in out]


class SystemOptimizeCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def audit(self) -> dict:
		errors: list[dict] = []
		home = Path.home()
		try:
			usage = shutil.disk_usage(home)
			disk = {'home_total_gb': round(usage.total / 1e9, 1), 'home_free_gb': round(usage.free / 1e9, 1),
					'used_pct': round(100.0 * usage.used / usage.total, 1) if usage.total else None}
		except Exception as exc:
			disk = {}
			errors.append({'source': 'disk', 'error': str(exc)[:200]})
		caches = []
		for label, path in _cache_dirs():
			if path.exists():
				caches.append({'label': label, 'path': str(path), 'size_mb': _dir_size_mb(path)})
		try:
			load = [round(v, 2) for v in os.getloadavg()]
		except (AttributeError, OSError):
			load = None
		return {'status': 'success', 'platform': platform.system(), 'machine': platform.machine(),
				'cpu_count': os.cpu_count(), 'load_avg_1m_5m_15m': load,
				'memory': _memory(), 'disk': disk, 'battery_pct': _battery_pct(),
				'top_processes': _top_processes(), 'caches': caches, 'sources_errors': errors}

	def plan(self) -> dict:
		report = self.audit()
		suggestions: list[dict] = []
		for cache in report.get('caches') or []:
			if cache.get('size_mb', 0) >= 200:
				suggestions.append({'action': 'purge_caches', 'detail': f"{cache['label']} cache at {cache['path']}",
									'est_savings_mb': cache['size_mb']})
		disk = report.get('disk') or {}
		if (disk.get('used_pct') or 0) >= 90:
			suggestions.append({'action': 'free_disk_space', 'detail': f"Home volume is {disk['used_pct']}% used",
								'est_savings_mb': 0})
		mem = report.get('memory') or {}
		if (mem.get('used_pct') or 0) >= 90:
			suggestions.append({'action': 'memory_pressure', 'detail': f"Memory is {mem['used_pct']}% used — quit heavy apps or restart",
								'est_savings_mb': 0})
		for proc in (report.get('top_processes') or [])[:3]:
			if proc.get('cpu_pct', 0) >= 80:
				suggestions.append({'action': 'inspect_process', 'detail': f"{proc['name']} at {proc['cpu_pct']}% CPU",
									'est_savings_mb': 0})
		return {'status': 'success', 'audit': report, 'suggestions': suggestions,
				'note': 'dry-run planning only; purge_caches(dry_run=false) is the sole destructive action and is allowlist-scoped'}

	def purge_caches(self, dry_run: str = 'true') -> dict:
		dry = str(dry_run or 'true').strip().lower() not in ('false', '0', 'no')
		allowed = {str(p.resolve()) for _label, p in _cache_dirs()}
		purged: list[dict] = []
		for label, path in _cache_dirs():
			resolved = str(path.resolve())
			if resolved not in allowed or not path.exists():
				continue
			size_before = _dir_size_mb(path)
			removed = 0
			if not dry:
				for child in path.iterdir():
					try:
						if child.is_dir() and not child.is_symlink():
							shutil.rmtree(child, ignore_errors=True)
						elif child.is_symlink() or child.is_file():
							child.unlink(missing_ok=True)
						removed += 1
					except OSError:
						continue
			purged.append({'label': label, 'path': str(path), 'size_mb_before': size_before,
						   'entries_removed': removed if not dry else 0, 'dry_run': dry})
		return {'status': 'success', 'dry_run': dry, 'purged': purged}

	def status(self) -> dict:
		return {'status': 'success', 'configured': True, 'platform': platform.system()}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'system_optimize': {'description': 'Cross-platform laptop audit (memory, disk, battery, top processes, cache sizes) '
	                'and safe optimization planning; purge_caches is dry-run by default and '
	                'allowlist-scoped to regenerable cache dirs.',
	 'method': 'audit',
	 'params': [],
	 'deps': [],
	 'module': 'capabilities.system_optimize',
	 'class': 'SystemOptimizeCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'write'},
}
