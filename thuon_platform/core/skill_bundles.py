# core/skill_bundles.py
"""Shareable skill bundles: export/import sets of skills as one zip.

A bundle is a zip with bundle.json (manifest) plus
skills/<name>/SKILL.md per skill. Skills with a markdown body export
verbatim; capability-backed skills without a body get a generated
SKILL.md from their manifest (name, description, method, params).
Import writes under writable_data_dir()/skills/ with traversal
guards; the caller re-bootstraps SkillRegistry afterwards.
"""

import json
import re
import time
import zipfile
from pathlib import Path

_SLUG = re.compile(r'[^a-z0-9_-]+')


def _slug(name: str) -> str:
	return _SLUG.sub('-', str(name or '').strip().lower()).strip('-') or 'skill'


def _generated_skill_md(manifest) -> str:
	lines = [f'---\nname: {manifest.name}\ndescription: {manifest.description}\n---\n',
			 f'# {manifest.name}\n',
			 str(manifest.description or ''), '']
	if getattr(manifest, 'module', ''):
		lines.append(f'Capability: `{manifest.name}` '
					 f'({manifest.module}.{manifest.class_name}.{manifest.method})')
	params = getattr(manifest, 'params', []) or []
	if params:
		lines.append('\nParameters:')
		for p in params:
			req = 'required' if getattr(p, 'required', False) else 'optional'
			lines.append(f'- {p.name} ({p.type}, {req})')
	return '\n'.join(lines) + '\n'


def export_bundle(manifests: list, dest_dir: Path | None = None) -> dict:
	from core.bundle import writable_data_dir

	out_dir = Path(dest_dir) if dest_dir else writable_data_dir() / 'exports' / 'skill-bundles'
	out_dir.mkdir(parents=True, exist_ok=True)
	stamp = time.strftime('%Y%m%d-%H%M%S')
	zip_path = out_dir / f'skill-bundle-{stamp}.zip'
	entries = []
	with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
		for m in manifests:
			name = _slug(m.name)
			body = getattr(m, 'body', '') or _generated_skill_md(m)
			zf.writestr(f'skills/{name}/SKILL.md', body)
			entries.append({
				'name': m.name,
				'description': getattr(m, 'description', ''),
				'category': getattr(m, 'category', 'general'),
				'keywords': list(getattr(m, 'keywords', []) or []),
				'model_tier': getattr(m, 'model_tier', 'standard'),
				'capability_alias': getattr(m, 'capability_alias', ''),
				'source': getattr(m, 'source', ''),
			})
		zf.writestr('bundle.json', json.dumps(
			{'thuon_bundle_version': 1, 'created': stamp, 'skills': entries}, indent=2))
	return {'path': str(zip_path), 'skills': [e['name'] for e in entries], 'count': len(entries)}


def import_bundle(zip_path: str | Path) -> dict:
	from core.bundle import writable_data_dir

	src = Path(str(zip_path)).expanduser()
	if not src.is_file():
		raise ValueError(f'bundle not found: {zip_path}')
	if src.suffix.lower() != '.zip':
		raise ValueError('bundle must be a .zip file')
	root = (writable_data_dir() / 'skills').resolve()
	imported: list[str] = []
	with zipfile.ZipFile(src) as zf:
		names = zf.namelist()
		skill_files = [n for n in names if n.startswith('skills/') and n.endswith('/SKILL.md')]
		if not skill_files:
			raise ValueError('bundle contains no skills/<name>/SKILL.md entries')
		for entry_name in skill_files:
			parts = Path(entry_name).parts
			if len(parts) != 3 or parts[0] != 'skills' or '..' in parts:
				continue
			slug = _slug(parts[1])
			target_dir = (root / slug).resolve()
			if root not in target_dir.parents and target_dir != root:
				continue  # traversal attempt: skip loudly via caller-visible count
			target_dir.mkdir(parents=True, exist_ok=True)
			(target_dir / 'SKILL.md').write_bytes(zf.read(entry_name))
			imported.append(slug)
	return {'imported': imported, 'count': len(imported),
			'skills_dir': str(root)}


def list_bundles(exports_dir: Path | None = None) -> list[dict]:
	from core.bundle import writable_data_dir

	out_dir = Path(exports_dir) if exports_dir else writable_data_dir() / 'exports' / 'skill-bundles'
	if not out_dir.is_dir():
		return []
	return [{'path': str(p), 'name': p.name, 'size': p.stat().st_size}
			for p in sorted(out_dir.glob('*.zip'))]
