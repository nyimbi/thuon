# capabilities/action_extract.py
"""Action compiler: free text (transcripts, notes, chat) -> structured
actions, decisions and commitments. LLM extraction when an engine is
available; deterministic line heuristics otherwise (offline-safe).
"""

import json
import re

from core.capability_support import require_text, text_engine

_DATE_RE = re.compile(r'\b\d{4}-\d{2}-\d{2}\b|\btomorrow\b|\bend of (?:day|week)\b|\bnext week\b', re.I)
_OWNER_RE = re.compile(r'@(\w+)|\b([A-Z][a-z]+) will\b|\bI will\b')


def _extract_json_obj(text: str):
	raw = str(text or '').strip()
	try:
		parsed = json.loads(raw)
		return parsed if isinstance(parsed, dict) else None
	except Exception:
		pass
	m = re.search(r'\{.*\}', raw, re.S)
	if m:
		try:
			parsed = json.loads(m.group(0))
			return parsed if isinstance(parsed, dict) else None
		except Exception:
			return None
	return None


def _clean_items(items, fields) -> list[dict]:
	out = []
	for item in items or []:
		if not isinstance(item, dict):
			continue
		text = str(item.get('text') or '').strip()
		if not text:
			continue
		row = {'text': text}
		for f in fields:
			if f != 'text':
				row[f] = str(item.get(f) or '')
		out.append(row)
	return out


def heuristic_extract(text: str) -> dict:
	actions: list[dict] = []
	decisions: list[dict] = []
	commitments: list[dict] = []
	for raw_line in str(text or '').splitlines():
		line = re.sub(r'^[-*•>]+\s*', '', raw_line.strip()).strip()
		if line.startswith(('[ ]', '[]', '- [ ]')):
			line = re.sub(r'^\[\s*\]\s*', '', line).strip()
		if len(line) < 4:
			continue
		low = line.lower()
		due_m = _DATE_RE.search(line)
		due = due_m.group(0) if due_m else ''
		owner_m = _OWNER_RE.search(line)
		owner = ''
		if owner_m:
			owner = owner_m.group(1) or owner_m.group(2) or 'me'
		if any(k in low for k in ('decided', 'decide:', 'agreed', 'chose', 'decision:')):
			decisions.append({'text': line, 'context': ''})
		elif any(k in low for k in ('i will', 'we will', 'commit', 'promise')):
			commitments.append({'text': line, 'owner': owner or 'me', 'due': due})
		else:
			actions.append({'text': line, 'owner': owner, 'due': due})
	return {'actions': actions, 'decisions': decisions, 'commitments': commitments}


class ActionExtractCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def extract(self, text: str = '', assignees: str = '') -> dict:
		require_text(text=text)
		if self.ai_engine is not None:
			prompt = (
				'Extract structured commitments from this text. Reply ONLY JSON: '
				'{"actions":[{"text":"...","owner":"...","due":"..."}],'
				'"decisions":[{"text":"...","context":"..."}],'
				'"commitments":[{"text":"...","owner":"...","due":"..."}]}\n'
				f'Known assignees: {assignees or "(none given)"}\n\n{text}'
			)
			try:
				data = _extract_json_obj(text_engine(self.ai_engine).generate_text(prompt))
			except Exception:
				data = None
			if isinstance(data, dict):
				return {
					'status': 'success', 'source': 'llm',
					'actions': _clean_items(data.get('actions'), ('text', 'owner', 'due')),
					'decisions': _clean_items(data.get('decisions'), ('text', 'context')),
					'commitments': _clean_items(data.get('commitments'), ('text', 'owner', 'due')),
				}
		heuristic = heuristic_extract(str(text))
		return {'status': 'success', 'source': 'heuristic', **heuristic}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'action_extract': {'description': 'Action compiler: extract structured actions, decisions and commitments from free '
	                'text (LLM when available, deterministic heuristics offline).',
	 'method': 'extract',
	 'params': [{'name': 'text',
	             'type': 'textarea',
	             'required': True,
	             'default': '',
	             'description': 'Transcript or notes text'},
	            {'name': 'assignees',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Known assignee names (comma-separated)'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.action_extract',
	 'class': 'ActionExtractCap',
	 'category': 'content',
	 'builder': True,
	 'effects': 'write'},
}
