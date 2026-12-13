"""Autonomous app demo: explore/moat/plan determinism + scriptable surfaces."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

ROOT = os.path.join(os.path.dirname(__file__), '..', '..')


def _fixture_repo(tmp_path):
    (tmp_path / 'thuon_platform' / 'capabilities').mkdir(parents=True)
    (tmp_path / 'thuon_platform' / 'capabilities' / 'agent_terminal.py').write_text(
        '"""Manage coding-agent terminal sessions with supervisor autopilot."""\nclass X: pass\n')
    (tmp_path / 'thuon_platform' / 'capabilities' / 'deep_researcher.py').write_text(
        '"""Multi-level deep research engine with PFCT provenance."""\nclass Y: pass\n')
    skill = tmp_path / 'thuon_platform' / 'skills' / 'demo'
    skill.mkdir(parents=True)
    (skill / 'SKILL.md').write_text(
        '---\nname: demo\ndescription: |\n  Record demos.\nthuon:\n  model_tier: fast\n---\n')
    (tmp_path / 'thuon_platform' / 'interfaces' / 'templates').mkdir(parents=True)
    (tmp_path / 'thuon_platform' / 'interfaces' / 'templates' / 'index.html').write_text('<html></html>')
    (tmp_path / 'thuon_platform' / 'data' / 'pipelines').mkdir(parents=True)
    (tmp_path / 'thuon_platform' / 'data' / 'pipelines' / 'blog.yaml').write_text('name: blog\n')
    (tmp_path / 'thuon_platform' / 'data' / 'connectors.json').write_text(
        json.dumps([{'id': 'gmail', 'name': 'Gmail', 'thuon_status': 'available'}]))
    (tmp_path / 'docs' / 'research' / 'topic1').mkdir(parents=True)
    (tmp_path / 'docs' / 'research' / 'topic1' / 'README.md').write_text('# t')
    return tmp_path


class TestExploreAndMoat:
    def test_explore_fixture_repo(self, tmp_path):
        from capabilities.app_demo import explore

        inv = explore(str(_fixture_repo(tmp_path)))
        assert inv['capability_count'] == 2
        assert inv['skill_count'] == 1
        assert inv['connector_count'] == 1
        assert inv['research_topics'] == 1
        assert 'index' in inv['pages']

    def test_moat_ranking_prefers_supervisor_embedding(self, tmp_path):
        from capabilities.app_demo import explore, identify_moat

        moat = identify_moat(explore(str(_fixture_repo(tmp_path))))
        labels = [m['moat'] for m in moat['moat']]
        assert any('supervisor' in x.lower() or 'supervision' in x.lower() for x in labels)
        assert moat['headline']


class TestPlan:
    def test_plan_scenes_shape(self, tmp_path):
        from capabilities.app_demo import explore, identify_moat, plan_demo

        inv = explore(str(_fixture_repo(tmp_path)))
        plan = plan_demo(inv, identify_moat(inv), base_url='http://127.0.0.1:9999', max_scenes=4)
        assert plan['status'] == 'success'
        assert plan['scene_count'] == 4
        assert plan['scenes'][0]['url'] == 'http://127.0.0.1:9999/'
        assert plan['scenes'][-1]['url'].endswith('/connectors')
        for s in plan['scenes']:
            assert s['voiceover'] and s['caption'] and s['actions']


class TestScriptableSurfaces:
    def test_pipeline_yaml_parses_and_references_capability(self):
        import yaml

        spec = yaml.safe_load(open(os.path.join(ROOT, 'thuon_platform', 'data', 'pipelines', 'app_demo.yaml')))
        assert spec['name'] == 'app_demo'
        assert spec['steps'][0]['capability'] == 'app_demo'
        assert '{input.goal}' in spec['steps'][0]['params']['goal']

    def test_cli_plan_only(self):
        proc = subprocess.run(
            ['uv', 'run', 'python', 'scripts/app_demo.py', '--plan-only', '--max-scenes', '2',
             '--base-url', 'http://127.0.0.1:5111'],
            cwd=ROOT, capture_output=True, text=True, timeout=240)
        assert proc.returncode == 0, proc.stderr[-500:]
        out = json.loads(proc.stdout)
        assert out['status'] == 'success'
        assert out['scene_count'] == 2
        assert out['moat']['moat']
