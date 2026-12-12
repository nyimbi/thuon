# tests/ci/test_skills_and_builder.py
"""SkillHub lists/runs the real SKILL.md corpus; Capability Builder designs."""

import ast
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from capabilities.capability_builder import CapabilityBuilder
from capabilities.skill_hub import SkillHub


class _AI:
	def __init__(self, payload=None, text='fake answer'):
		self.payload = payload
		self.text = text
		self.prompts = []

	def generate_text(self, prompt, generation_parameters=None):
		self.prompts.append(prompt)
		if self.payload is not None:
			return json.dumps(self.payload)
		return self.text


class TestSkillHubList:
	def test_lists_actual_skill_corpus(self):
		out = SkillHub(_AI()).list_skills()
		assert isinstance(out, dict)
		assert out['count'] >= 20
		names = {s['name'] for s in out['skills']}
		assert {'executive-summary', 'api-caller', 'daily_brief'} <= names
		daily = next(s for s in out['skills'] if s['name'] == 'daily_brief')
		assert daily['kind'] == 'python'
		assert daily['capability_alias'] == 'daily_brief'
		assert daily['module'] == 'capabilities.daily_brief'

	def test_query_filter(self):
		out = SkillHub(_AI()).list_skills(query='executive')
		assert out['count'] >= 1
		assert all('executive' in (s['name'] + s['description']).lower() or 'executive' in ' '.join(s['keywords']).lower()
		           for s in out['skills'])


class TestSkillHubRun:
	def test_ready_when_no_instruction(self):
		out = SkillHub(_AI()).run_skill('executive-summary')
		assert out['status'] == 'ready'
		assert 'Executive Summary' in out['body']

	def test_prompt_skill_runs_through_model(self):
		ai = _AI(text='Board-ready summary here.')
		out = SkillHub(ai).run_skill('executive-summary', instruction='Summarise Q3 risk for the board')
		assert out['status'] == 'success'
		assert out['result'] == 'Board-ready summary here.'
		assert ai.prompts and 'Summarise Q3 risk' in ai.prompts[0]

	def test_unknown_skill_errors(self):
		out = SkillHub(_AI()).run_skill('no-such-skill', instruction='hello')
		assert out['status'] == 'error'


_VALID_CODE = (
	'# capabilities/lead_scorer.py\n'
	'from core.ai_engine import AIModel\n'
	'from core.capability_support import require_text, structured_call\n'
	'\n\n'
	'class LeadScorer:\n'
	'\tdef __init__(self, ai_engine: AIModel):\n'
	'\t\tself.ai_engine = ai_engine\n'
	'\n'
	'\tdef score(self, topic: str) -> dict:\n'
	'\t\trequire_text(topic=topic)\n'
	"\t\treturn {'topic': topic, 'score': 1}\n"
)


class TestCapabilityBuilderForm:
	def test_param_order_and_types(self):
		from interfaces.web_app import CAPABILITY_REGISTRY
		params = CAPABILITY_REGISTRY['capability_builder']['params']
		assert [p['name'] for p in params] == ['capability_name', 'description', 'write_files']
		assert next(p for p in params if p['name'] == 'description')['type'] == 'textarea'
		write_hint = next(p for p in params if p['name'] == 'write_files')['description']
		assert 'never overwrites' in write_hint

	def test_form_renders_name_first_multiline_description_and_hint(self):
		from unittest.mock import MagicMock, patch
		with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
		     patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
		     patch('interfaces.web_app.DatabaseHandler'), \
		     patch('interfaces.web_app.KnowledgeGraphManager'), \
		     patch('interfaces.web_app.RAGEngine'), \
		     patch('interfaces.web_app.TemplateManager'):
			from interfaces.web_app import create_app
			app = create_app()
			app.config['TESTING'] = True
		html = app.test_client().get('/capability/capability_builder').get_data(as_text=True)
		assert html.index('name="capability_name"') < html.index('name="description"')
		assert '<textarea' in html and 'name="description"' in html
		assert 'never overwrites' in html


class TestCapabilityBuilder:
	def test_existing_analog_short_circuits(self):
		ai = _AI(payload={
			'analog_found': True, 'analog_name': 'lead_discovery', 'analog_similarity': 0.92,
			'gaps': 'No explicit ICP weighting.', 'recommendation': 'use_existing',
			'capability_name': 'lead_scorer', 'method_name': 'score', 'params': [], 'code': '',
		})
		out = CapabilityBuilder(ai).build('Find and rank prospect clinics for our invoicing software')
		assert out['recommendation'] == 'use_existing'
		assert out['analog']['found'] is True
		assert out['analog']['name'] == 'lead_discovery'
		assert out['written_files'] == []

	def test_new_capability_design_validated(self):
		ai = _AI(payload={
			'analog_found': False, 'analog_name': '', 'analog_similarity': 0.2,
			'recommendation': 'build_new', 'capability_name': 'lead_scorer',
			'method_name': 'score', 'description': 'Score inbound leads',
			'params': [{'name': 'topic', 'type': 'str', 'required': True, 'description': 'Lead to score'}],
			'code': _VALID_CODE, 'skill_md': '---\nname: lead_scorer\n---\nBody', 'test_code': 'def test_x(): pass',
		})
		out = CapabilityBuilder(ai).build('Score inbound leads against our ICP')
		assert out['status'] == 'success'
		assert out['code_valid'] is True
		ast.parse(out['code'])
		assert out['capability']['name'] == 'lead_scorer'
		assert out['capability']['class'] == 'LeadScorer'
		assert "'lead_scorer': {" in out['registry_snippets']['web_app_registry']

	def test_invalid_code_degraded(self):
		ai = _AI(payload={
			'analog_found': False, 'recommendation': 'build_new',
			'capability_name': 'broken_cap', 'method_name': 'run',
			'params': [], 'code': 'def broken(:\n\tpass',
		})
		out = CapabilityBuilder(ai).build('Do a broken thing')
		assert out['status'] == 'degraded'
		assert out['code_valid'] is False

	def test_write_files(self, tmp_path):
		ai = _AI(payload={
			'analog_found': False, 'recommendation': 'build_new',
			'capability_name': 'lead_scorer', 'method_name': 'score',
			'description': 'Score inbound leads',
			'params': [{'name': 'topic', 'type': 'str', 'required': True}],
			'code': _VALID_CODE, 'skill_md': '---\nname: lead_scorer\n---\nBody',
		})
		builder = CapabilityBuilder(ai)
		builder.capabilities_dir = tmp_path / 'capabilities'
		builder.skills_dir = tmp_path / 'skills'
		builder.capabilities_dir.mkdir(parents=True)
		out = builder.build('Score inbound leads', write_files=True)
		assert len(out['written_files']) == 2
		assert (tmp_path / 'capabilities' / 'lead_scorer.py').exists()
		assert (tmp_path / 'skills' / 'lead_scorer' / 'SKILL.md').exists()
