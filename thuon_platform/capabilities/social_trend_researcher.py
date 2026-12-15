# capabilities/social_trend_researcher.py
"""
Atomic capability: research trending context for a social media post idea.
"""

import json

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call
from core.search_engine import SearchEngine

_ENGAGEMENT = ('educational', 'inspirational', 'controversial', 'humorous')


def _hashtags(value) -> list[str]:
	if isinstance(value, str):
		value = value.replace(',', ' ').split()
	out: list[str] = []
	seen: set[str] = set()
	for tag in string_list(value):
		tag = tag.lstrip('#')
		if tag and tag.lower() not in seen:
			seen.add(tag.lower())
			out.append(tag)
	return out


def _trend_item(value) -> dict:
	item = value if isinstance(value, dict) else {}
	engagement = str(item.get('engagement_type') or '').lower()
	return {
		'platform': str(item.get('platform') or '').lower(),
		'trending_angle': str(item.get('trending_angle') or ''),
		'hashtags': _hashtags(item.get('hashtags')),
		'best_post_time': str(item.get('best_post_time') or ''),
		'engagement_type': engagement if engagement in _ENGAGEMENT else 'educational',
	}


class SocialTrendResearcher:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def research(
		self,
		idea: str,
		platforms: list | str = '',
	) -> dict:
		"""
		Research the trending context for a social post idea.

		Returns:
			{context_summary, trends, hashtag_suggestions, best_time_to_post,
			 audience_insights, content_angles, status, warnings}
		"""
		require_text(idea=idea)
		if isinstance(platforms, str):
			platform_list = [
				p.strip().lower()
				for p in platforms.replace(',', ' ').split()
				if p.strip()
			]
		else:
			platform_list = [p.lower() for p in string_list(platforms)]
		platform_list = platform_list or ['linkedin', 'twitter']

		warnings: list[str] = []
		context = ''
		try:
			results = self.search_engine.search(f'{idea} trending news', num_results=5)
			context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:200]}" for r in results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		prompt = (
			f'You are a social media strategist researching a post idea.\n\n'
			f'Idea: {idea}\n'
			f'Target platforms: {json.dumps(platform_list)}\n\n'
			f'Recent context:\n{context}\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- context_summary (str): 2-3 sentences summarizing the current landscape\n'
			'- trends (list): each with {platform, trending_angle, hashtags: list, '
			'best_post_time: str, engagement_type: educational|inspirational|controversial|humorous}\n'
			'- hashtag_suggestions (object): {linkedin: [list], twitter: [list]} - 5-10 each\n'
			'- audience_insights (str): who cares about this topic and why\n'
			'- content_angles (list of str): 3-5 distinct angles\n'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['trends'],
			optional_keys=['hashtag_suggestions', 'audience_insights', 'content_angles'],
		)
		warnings += list(result.get('warnings') or [])

		raw_suggestions = (
			result.get('hashtag_suggestions')
			if isinstance(result.get('hashtag_suggestions'), dict) else {}
		)
		suggestions = {platform: _hashtags(raw_suggestions.get(platform)) for platform in platform_list}
		for extra, value in raw_suggestions.items():
			if extra not in suggestions:
				suggestions[str(extra)] = _hashtags(value)

		trends = [
			_trend_item(item)
			for item in (result.get('trends') if isinstance(result.get('trends'), list) else [])
		]

		out: dict = {
			'idea': idea,
			'platforms': platform_list,
			'context_summary': str(result.get('context_summary') or ''),
			'trends': trends,
			'hashtag_suggestions': suggestions,
			'best_time_to_post': next(
				(t['best_post_time'] for t in trends if t['best_post_time']), '',
			),
			'audience_insights': result.get('audience_insights') or '',
			'content_angles': string_list(result.get('content_angles')),
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'social_trend_researcher': {'description': 'Research trending context for a social media post idea across platforms.',
	 'method': 'research',
	 'params': [{'name': 'idea', 'type': 'str', 'required': True},
	            {'name': 'platforms',
	             'type': 'list',
	             'required': False,
	             'default': ['linkedin', 'twitter']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.social_trend_researcher',
	 'class': 'SocialTrendResearcher',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
