# tests/ci/test_skill_model_tiers.py
"""Model tiers declared in skill packs reach the registry."""

from pathlib import Path

from core.skill_registry import SkillRegistry


SKILLS_DIR = Path(__file__).resolve().parents[2] / 'thuon_platform' / 'skills'
VALID_TIERS = {'fast', 'standard', 'frontier'}


def _write_skill(root: Path, name: str, alias: str, tier: str | None) -> None:
	skill_dir = root / name
	skill_dir.mkdir(parents=True)
	tier_line = f'  model_tier: {tier}\n' if tier else ''
	(skill_dir / 'SKILL.md').write_text(
		'---\n'
		f'name: {name}\n'
		'description: test skill\n'
		'thuon:\n'
		f'  capability: {alias}\n'
		f'{tier_line}'
		'---\n\n# body\n',
		encoding='utf-8',
	)


def _web_entry(tier: str = 'fast') -> dict:
	return {
		'description': 'existing capability',
		'module': 'capabilities.research_assistant',
		'method': 'perform_research',
		'params': [],
		'model_tier': tier,
	}


def test_every_skill_declares_a_valid_tier():
	for skill_md in sorted(SKILLS_DIR.glob('*/SKILL.md')):
		frontmatter = skill_md.read_text(encoding='utf-8').split('---')[1]
		tiers = [
			line.split(':', 1)[1].strip()
			for line in frontmatter.splitlines()
			if line.strip().startswith('model_tier:')
		]
		assert tiers, f'{skill_md.parent.name} declares no model_tier'
		assert set(tiers) <= VALID_TIERS, f'{skill_md.parent.name}: {tiers}'


def test_skill_tier_merges_into_existing_capability(tmp_path, monkeypatch):
	from core import skill_registry as sr

	_write_skill(tmp_path, 'frontier-skill', 'research_assistant', 'frontier')
	monkeypatch.setattr(sr, '_SKILL_DIRS', [tmp_path])
	SkillRegistry.reset()
	try:
		registry = SkillRegistry.get_instance()
		registry.bootstrap({'research_assistant': _web_entry('fast')}, {})
		assert registry.get('research_assistant').model_tier == 'frontier'
	finally:
		SkillRegistry.reset()


def test_default_tier_does_not_override_registry(tmp_path, monkeypatch):
	from core import skill_registry as sr

	_write_skill(tmp_path, 'plain-skill', 'research_assistant', None)
	monkeypatch.setattr(sr, '_SKILL_DIRS', [tmp_path])
	SkillRegistry.reset()
	try:
		registry = SkillRegistry.get_instance()
		registry.bootstrap({'research_assistant': _web_entry('fast')}, {})
		assert registry.get('research_assistant').model_tier == 'fast'
	finally:
		SkillRegistry.reset()
