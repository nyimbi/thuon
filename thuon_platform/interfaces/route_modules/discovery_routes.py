# interfaces/route_modules/discovery_routes.py
"""Agent discoverability endpoints: llms.txt, agent-skills index, MCP
server-card and RFC 9727 API catalog. Generated live from the
registry + skill manifests so they can never drift from the code.
"""

from flask import Blueprint, Response, jsonify, request

discovery_bp = Blueprint('discovery', __name__)


@discovery_bp.route('/llms.txt')
def llms_txt():
	from core.registry import CAPABILITY_REGISTRY

	categories: dict[str, int] = {}
	for entry in CAPABILITY_REGISTRY.values():
		cat = str(entry.get('category') or 'other')
		categories[cat] = categories.get(cat, 0) + 1
	lines = [
		'# Thuon',
		'',
		f'> Local-first personal automation platform: {len(CAPABILITY_REGISTRY)} capabilities '
		'(typed manifest-declared JSON APIs), YAML pipelines, agent terminals, '
		'KB-grounded notebook, connectors.',
		'',
		'## Entry points',
		'- REST capabilities: POST /api/<capability> (JSON body; see /api/capabilities)',
		'- MCP server: POST /mcp (tools/list, tools/call) — effects-gated like REST',
		'- Workflows: POST /api/workflow/run; webhooks: POST /api/webhooks/<pipeline>',
		'- Health: GET /health',
		'',
		'## Capabilities by category',
	]
	for cat in sorted(categories):
		lines.append(f'- {cat}: {categories[cat]}')
	names = ', '.join(sorted(CAPABILITY_REGISTRY)[:40])
	lines += ['', f'Sample capabilities: {names}…', 'Full list: GET /api/capabilities',
			  'Skills index: GET /.well-known/agent-skills/index.json']
	return Response('\n'.join(lines) + '\n', mimetype='text/plain')


@discovery_bp.route('/.well-known/agent-skills/index.json')
def agent_skills_index():
	from core.skill_registry import SkillRegistry

	skills = []
	for m in SkillRegistry.get_instance().all():
		skills.append({
			'name': m.name,
			'description': m.description,
			'category': m.category,
			'type': 'capability' if m.module else 'prompt_skill',
			'endpoint': f'/api/{m.name}' if m.module else '/api/skills_run',
			'model_tier': m.model_tier,
		})
	return jsonify({'skills': skills, 'count': len(skills)})


@discovery_bp.route('/.well-known/mcp/server-card.json')
def mcp_server_card():
	from core.registry import CAPABILITY_REGISTRY

	return jsonify({
		'name': 'thuon',
		'description': 'Thuon capability server (effects-gated MCP tools)',
		'endpoint': '/mcp',
		'transport': 'http',
		'version': '1',
		'tools': len(CAPABILITY_REGISTRY),
		'auth': 'optional shared token (X-API-Token/Bearer) when configured',
		'discovery': ['/llms.txt', '/.well-known/agent-skills/index.json',
					  '/.well-known/api-catalog'],
	})


@discovery_bp.route('/.well-known/api-catalog')
def api_catalog():
	base = request.host_url.rstrip('/')
	return jsonify({'linkset': [{
		'anchor': f'{base}/api/capabilities',
		'service-doc': {'href': f'{base}/llms.txt', 'type': 'text/plain'},
		'mcp': {'href': f'{base}/mcp', 'type': 'application/json'},
		'health': {'href': f'{base}/health', 'type': 'application/json'},
		'agent-skills': {'href': f'{base}/.well-known/agent-skills/index.json',
						 'type': 'application/json'},
	}]})
