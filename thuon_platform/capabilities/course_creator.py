# capabilities/course_creator.py

import json

from core.ai_engine import AIModel
from core.capability_support import clamp, require_list, require_text, structured_call
from core.llm_utils import extract_json_array


def _normalise_modules(raw) -> list[dict]:
	modules: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		title = str(item.get('title') or '').strip()
		if not title:
			continue
		try:
			hours = max(0.0, float(item.get('duration_hours') or 0))
		except (TypeError, ValueError):
			hours = 0.0
		modules.append({
			**item,
			'module_number': len(modules) + 1,
			'title': title,
			'duration_hours': hours,
			'topics': [str(t) for t in item.get('topics')] if isinstance(item.get('topics'), list) else [],
			'activities': item.get('activities') if isinstance(item.get('activities'), list) else [],
			'assessment_type': str(item.get('assessment_type') or ''),
		})
	return modules


class CourseCreator:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def design_course_outline(
		self,
		topic: str,
		learning_objectives: list,
		target_audience: str,
		duration_hours: int = 10,
	) -> dict:
		require_text(topic=topic, target_audience=target_audience)
		require_list('learning_objectives', learning_objectives)
		duration_hours = int(clamp(duration_hours, 1, 200, default=10))
		modules_count = max(3, min(20, duration_hours // 2))
		objectives_str = '\n'.join(f'- {o}' for o in learning_objectives)

		# Pass 1: course structure + modules
		outline_prompt = (
			f'You are an expert instructional designer. Design a comprehensive course outline.\n\n'
			f'Topic: {topic}\n'
			f'Target Audience: {target_audience}\n'
			f'Duration: {duration_hours} hours\n'
			f'Learning Objectives:\n{objectives_str}\n\n'
			f'Create {modules_count} course modules. Return JSON with keys: '
			f'course_title, description, prerequisites, modules (list, each with: module_number, '
			f'title, duration_hours, topics (list), activities (list), assessment_type), '
			f'assessment_strategy, resources (list), certification_criteria.'
		)
		outline = structured_call(
			self.ai_engine, outline_prompt,
			required_keys=['modules'],
			optional_keys=['course_title', 'description', 'prerequisites',
			               'assessment_strategy', 'resources', 'certification_criteria'],
		)
		warnings = list(outline.get('warnings') or [])
		modules = _normalise_modules(outline.get('modules'))

		if not modules:
			return {
				'result': str(outline.get('raw_response') or ''),
				'topic': topic,
				'target_audience': target_audience,
				'duration_hours': duration_hours,
				'status': 'degraded',
				'warnings': warnings,
			}

		# Pass 2: concrete assessments per module
		modules_summary = json.dumps([
			{'number': m['module_number'], 'title': m['title'], 'topics': m['topics']}
			for m in modules
		], indent=2)
		assessment_prompt = (
			f'You are an instructional designer. Generate specific assessments for each course module.\n\n'
			f'Course: {outline.get("course_title", topic)}\n'
			f'Target Audience: {target_audience}\n\n'
			f'Modules:\n{modules_summary}\n\n'
			f'For each module, create 2-3 concrete assessment items. '
			f'Return a JSON list, each item: module_number, module_title, '
			f'assessments (list with: type (quiz/project/practical), question_or_task, '
			f'correct_answer_or_rubric, points).'
		)
		assessments = extract_json_array(self.ai_engine.generate_text(assessment_prompt)) or []
		if not assessments:
			warnings.append('module assessments could not be parsed')

		total_hours = round(sum(m['duration_hours'] for m in modules), 1)
		return {
			'course_title':           str(outline.get('course_title') or topic),
			'description':            str(outline.get('description') or ''),
			'prerequisites':          outline.get('prerequisites') or [],
			'modules':                modules,
			'total_duration_hours':   total_hours or float(duration_hours),
			'assessment_strategy':    str(outline.get('assessment_strategy') or ''),
			'resources':              outline.get('resources') or [],
			'certification_criteria': outline.get('certification_criteria') or [],
			'module_assessments':     [a for a in assessments if isinstance(a, dict)],
			'topic':                  topic,
			'target_audience':        target_audience,
			'duration_hours':         duration_hours,
			'status':                 'success' if outline.get('status') == 'success' else 'degraded',
			'warnings':               warnings,
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'course_creator': {'description': 'Designs comprehensive course outlines with learning objectives and assessments.',
	 'method': 'design_course_outline',
	 'params': [{'name': 'topic', 'type': 'str', 'required': True},
	            {'name': 'learning_objectives', 'type': 'list', 'required': True},
	            {'name': 'target_audience', 'type': 'str', 'required': True},
	            {'name': 'duration_hours', 'type': 'int', 'required': False, 'default': 10}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.course_creator',
	 'class': 'CourseCreator',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
