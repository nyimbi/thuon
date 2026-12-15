# capabilities/social_media_manager.py

from core.ai_engine import AIModel
from core.capability_support import require_list, string_list, structured_call
from core.search_engine import SearchEngine

_SENTIMENTS = ('positive', 'negative', 'neutral', 'mixed')
_ENGAGEMENT = ('low', 'medium', 'high')


def _hashtags(value) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	for item in string_list(value):
		tag = item.lstrip('#')
		if tag and tag.lower() not in seen:
			seen.add(tag.lower())
			out.append(tag)
	return out


def _platform_item(value) -> dict:
	item = value if isinstance(value, dict) else {}
	sentiment = str(item.get('sentiment') or 'neutral').lower()
	engagement = str(item.get('engagement_level') or 'medium').lower()
	return {
		'sentiment': sentiment if sentiment in _SENTIMENTS else 'neutral',
		'top_topics': string_list(item.get('top_topics')),
		'engagement_level': engagement if engagement in _ENGAGEMENT else 'medium',
		'recommended_content_types': string_list(item.get('recommended_content_types')),
	}


class SocialMediaManager:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def analyze_social_trends(self, keywords: list, platforms: list = ['Twitter', 'Facebook', 'Instagram', 'LinkedIn']) -> dict:
		require_list('keywords', keywords)
		kws = string_list(keywords)[:10]
		platform_list = string_list(platforms) or ['Twitter']
		warnings: list[str] = []

		context = ''
		try:
			results = self.search_engine.search(
				f"social media trends {' '.join(kws)} {' '.join(platform_list[:2])}", num_results=5,
			)
			context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:250]}" for r in results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		prompt = (
			f"You are a social media analyst. Analyze social media trends for the following keywords across platforms.\n\n"
			f"Keywords: {kws}\n"
			f"Platforms: {platform_list}\n\n"
			f"Research context:\n{context}\n\n"
			f"Return JSON with keys: trend_summary, platform_breakdown (object per platform with: "
			f"sentiment (positive/negative/neutral/mixed), top_topics (list), engagement_level "
			f"(low/medium/high), recommended_content_types (list)), trending_hashtags (list), "
			f"audience_insights, content_recommendations (list), posting_schedule."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['platform_breakdown'],
			optional_keys=['trend_summary', 'trending_hashtags', 'content_recommendations',
			               'posting_schedule'],
		)
		warnings += list(result.get('warnings') or [])

		raw = result.get('platform_breakdown') if isinstance(result.get('platform_breakdown'), dict) else {}
		lower_raw = {str(k).lower(): (k, v) for k, v in raw.items()}
		breakdown = {}
		used: set = set()
		for platform in platform_list:
			match = lower_raw.get(platform.lower())
			if match:
				key, item = match
				used.add(key)
				breakdown[platform] = _platform_item(item)
			else:
				breakdown[platform] = _platform_item(None)
				warnings.append(f'platform {platform!r} was requested but not analysed')
		for extra, item in raw.items():
			if extra not in used and str(extra) not in breakdown:
				breakdown[str(extra)] = _platform_item(item)

		out: dict = {
			'keywords': kws,
			'platforms': platform_list,
			'trend_summary': str(result.get('trend_summary') or ''),
			'platform_breakdown': breakdown,
			'trending_hashtags': _hashtags(result.get('trending_hashtags')),
			'audience_insights': result.get('audience_insights') or '',
			'content_recommendations': string_list(result.get('content_recommendations')),
			'posting_schedule': result.get('posting_schedule') or {},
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
	'social_media_manager': {'description': 'Analyzes social media trends and generates platform-specific content strategies.',
	 'method': 'analyze_social_trends',
	 'params': [{'name': 'keywords', 'type': 'list', 'required': True},
	            {'name': 'platforms',
	             'type': 'list',
	             'required': False,
	             'default': ['Twitter', 'Facebook', 'Instagram', 'LinkedIn']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.social_media_manager',
	 'class': 'SocialMediaManager',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
