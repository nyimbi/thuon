# capabilities/skill_bundle.py
"""Skill bundles: export/import shareable sets of skills as one zip
(OpenWork-style setup sharing, Thuon-native)."""

from pathlib import Path

from core.capability_support import require_text
from core.skill_bundles import export_bundle, import_bundle, list_bundles


class SkillBundleCap:
	def __init__(self, registry=None):
		self._registry = registry  # SkillRegistry instance; lazy default below

	def _manifests(self):
		if self._registry is not None:
			return self._registry.all()
		from core.skill_registry import SkillRegistry

		return SkillRegistry.get_instance().all()

	def export_bundle(self, names: str = '') -> dict:
		"""Export skills (comma-separated names; empty = all) to a zip
		under data/exports/skill-bundles/."""
		wanted = {n.strip().lower() for n in str(names or '').split(',') if n.strip()}
		manifests = [m for m in self._manifests()
					 if not wanted or m.name.lower() in wanted]
		if wanted:
			found = {m.name.lower() for m in manifests}
			missing = sorted(wanted - found)
			if missing:
				return {'status': 'error', 'error': f'unknown skills: {missing}'}
		if not manifests:
			return {'status': 'error', 'error': 'no skills to export'}
		out = export_bundle(manifests)
		return {'status': 'success', **out}

	def import_bundle(self, zip_path: str = '') -> dict:
		"""Import a skill-bundle zip into data/skills/ and re-discover."""
		require_text(zip_path=zip_path)
		try:
			out = import_bundle(Path(str(zip_path)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		# Re-bootstrap so SkillRegistry picks up the imported SKILL.md files
		try:
			from core.registry import CAPABILITY_REGISTRY, CATEGORY_MAP
			from core.skill_registry import SkillRegistry

			SkillRegistry.get_instance().bootstrap(CAPABILITY_REGISTRY, CATEGORY_MAP)
		except Exception:
			pass  # imported files still land on disk for the next restart
		return {'status': 'success', **out}

	def list_bundles(self) -> dict:
		bundles = list_bundles()
		return {'status': 'success', 'count': len(bundles), 'bundles': bundles}


CAPABILITIES: dict[str, dict] = {
	'skill_bundle': {'description': 'Shareable skill bundles: export sets of skills (SKILL.md + manifest) as one zip under data/exports/skill-bundles/, import bundles back into data/skills/ with traversal guards, list exported bundles.',
	 'method': 'export_bundle',
	 'params': [{'name': 'names',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Comma-separated skill names; empty exports all'}],
	 'deps': [],
	 'module': 'capabilities.skill_bundle',
	 'class': 'SkillBundleCap',
	 'category': 'other',
	 'builder': True,
	 'effects': 'write'},
}
