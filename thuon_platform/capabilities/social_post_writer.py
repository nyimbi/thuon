# capabilities/social_post_writer.py
"""
Atomic capability: write platform-specific social media posts for a given idea.
"""

import json

from core.ai_engine import AIModel
from core.capability_support import require_text, structured_call

_PLATFORMS = ('linkedin', 'twitter', 'instagram')

_PLATFORM_RULES = {
	'linkedin': (
		'LinkedIn post rules: 1200-1500 chars optimal. Start with a hook line. '
		'Use line breaks for readability. Include 3-5 relevant hashtags at end. '
		'Professional but personal tone. End with a question or CTA. '
		'No em-dashes. Use "I" perspective for thought leadership.'
	),
	'twitter': (
		'Twitter/X post rules: max 280 chars per tweet. '
		'If thread, write 3-5 tweets numbered "1/", "2/", etc. '
		'Punchy, direct. No fluff. 1-3 hashtags max. Strong hook in first tweet. '
		'End thread with clear takeaway.'
	),
	'instagram': (
		'Instagram caption rules: hook in first 2 lines (above fold). '
		'Can be 2200 chars but 125-150 chars is ideal. '
		'30 hashtags in first comment (not caption). '
		'Conversational, visual, emoji-friendly. CTA at end.'
	),
}


def _hashtags(value) -> list[str]:
	if isinstance(value, str):
		value = value.replace(',', ' ').split()
	out: list[str] = []
	seen: set[str] = set()
	for item in value if isinstance(value, list) else []:
		tag = str(item).strip().lstrip('#')
		if tag and tag.lower() not in seen:
			seen.add(tag.lower())
			out.append(tag)
	return out


class SocialPostWriter:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def write(
		self,
		idea: str,
		platform: str = 'linkedin',
		context: str = '',
		tone: str = '',
		company_context: str = '',
		hashtags: list | str = '',
	) -> dict:
		"""
		Write a social media post for a specific platform.

		Returns:
			{post_text, hashtags, character_count, suggested_media_prompt,
			 platform, thread_tweets, status, warnings}
		"""
		require_text(idea=idea)
		warnings: list[str] = []

		platform_lower = str(platform or 'linkedin').strip().lower()
		if platform_lower not in _PLATFORMS:
			warnings.append(f'unknown platform {platform!r}; using linkedin')
			platform_lower = 'linkedin'

		rules        = _PLATFORM_RULES[platform_lower]
		default_tone = 'professional-thought-leader' if platform_lower == 'linkedin' else 'concise-punchy'
		actual_tone  = tone or default_tone
		hashtag_list = _hashtags(hashtags)

		prompt = (
			f'Write a {platform_lower} post about this idea.\n\n'
			f'Idea: {idea}\n'
			f'Tone: {actual_tone}\n'
			f'Trending context: {context[:800]}\n'
			f'Company voice / examples: {company_context[:500]}\n'
			f'Suggested hashtags: {json.dumps(hashtag_list)}\n\n'
			f'Rules: {rules}\n\n'
			'Return ONLY a valid JSON object with:\n'
			'- post_text (str): the complete post ready to publish\n'
			'- hashtags (list of str): hashtags included\n'
			'- suggested_media_prompt (str): image/graphic description to pair with this post\n'
			'- platform (str): the platform this is for\n'
			+ ('- thread_tweets (list of str): individual tweet texts for the thread\n'
			   if platform_lower == 'twitter' else '')
		)

		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['post_text'],
			optional_keys=['hashtags', 'suggested_media_prompt', 'thread_tweets'],
		)
		ok = result.get('status') == 'success'

		post_text = str(result.get('post_text') or '')
		if not ok and not post_text:
			post_text = str(result.get('raw_response') or '')

		thread = result.get('thread_tweets')
		out: dict = {
			'post_text':              post_text,
			'hashtags':               _hashtags(result.get('hashtags')) or hashtag_list,
			'character_count':        len(post_text),
			'suggested_media_prompt': str(result.get('suggested_media_prompt') or ''),
			'platform':               platform_lower,
			'thread_tweets':          [str(t) for t in thread] if isinstance(thread, list) else [],
			'status':                 'success' if ok else 'degraded',
			'warnings':               warnings + list(result.get('warnings') or []),
		}
		if platform_lower == 'twitter' and len(post_text) > 280 and not out['thread_tweets']:
			out['warnings'].append('post exceeds 280 chars and no thread was returned')
		if not ok:
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'social_post_writer': {'description': 'Write a platform-specific social media post (LinkedIn, Twitter/X, Instagram).',
	 'method': 'write',
	 'params': [{'name': 'idea', 'type': 'str', 'required': True},
	            {'name': 'platform', 'type': 'str', 'required': False, 'default': 'linkedin'},
	            {'name': 'context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'tone', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'company_context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'hashtags', 'type': 'str', 'required': False, 'default': ''}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.social_post_writer',
	 'class': 'SocialPostWriter',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
