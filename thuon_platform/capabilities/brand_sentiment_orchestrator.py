# capabilities/brand_sentiment_orchestrator.py

from core.ai_engine import AIModel
from core.capability_support import clamp, require_text, string_list, structured_call
from core.search_engine import SearchEngine

_SENTIMENTS = ('positive', 'negative', 'neutral', 'mixed')


def _source_item(value) -> dict:
	item = value if isinstance(value, dict) else {}
	sentiment = str(item.get('sentiment') or 'neutral').lower()
	return {
		'sentiment': sentiment if sentiment in _SENTIMENTS else 'neutral',
		'key_themes': string_list(item.get('key_themes')),
		'representative_mentions': string_list(item.get('representative_mentions')),
	}


class BrandSentimentOrchestrator:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def analyze_brand_sentiment(self, brand_name: str, sources: list = ['social_media', 'news_articles', 'customer_reviews']) -> dict:
		require_text(brand_name=brand_name)
		source_list = string_list(sources) or ['social_media']
		warnings: list[str] = []

		context = ''
		try:
			results = self.search_engine.search(
				f"{brand_name} reviews sentiment customer opinion", num_results=6,
			)
			context = '\n'.join(
				f"- {r.get('title', '')}: {r.get('body', '')[:250]}" for r in results
			)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		prompt = (
			f"You are a brand analyst. Analyze the sentiment and perception of {brand_name} across sources.\n\n"
			f"Sources to analyze: {source_list}\n\n"
			f"Research context:\n{context}\n\n"
			f"Return JSON with keys: brand_name, overall_sentiment (positive/negative/neutral/mixed), "
			f"sentiment_score (-1.0 to 1.0), source_breakdown (object per source with: sentiment, "
			f"key_themes (list), representative_mentions (list)), trending_topics (list), "
			f"brand_strengths (list), brand_weaknesses (list), recommendations (list), "
			f"monitoring_keywords (list)."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['overall_sentiment'],
			optional_keys=['sentiment_score', 'source_breakdown', 'trending_topics',
			               'recommendations', 'monitoring_keywords'],
		)
		warnings += list(result.get('warnings') or [])

		sentiment = str(result.get('overall_sentiment') or 'mixed').lower()
		if sentiment not in _SENTIMENTS:
			warnings.append(f'unknown overall_sentiment {sentiment!r} replaced with mixed')
			sentiment = 'mixed'

		raw_breakdown = result.get('source_breakdown') if isinstance(result.get('source_breakdown'), dict) else {}
		breakdown = {source: _source_item(raw_breakdown.get(source)) for source in source_list}
		for source, item in raw_breakdown.items():
			if source not in breakdown:
				breakdown[str(source)] = _source_item(item)
		for source in source_list:
			if source not in raw_breakdown:
				warnings.append(f'source {source!r} was requested but not analysed')

		out: dict = {
			'brand_name': brand_name,
			'sources': source_list,
			'overall_sentiment': sentiment,
			'sentiment_score': clamp(result.get('sentiment_score'), -1.0, 1.0, default=0.0),
			'source_breakdown': breakdown,
			'trending_topics': string_list(result.get('trending_topics')),
			'brand_strengths': string_list(result.get('brand_strengths')),
			'brand_weaknesses': string_list(result.get('brand_weaknesses')),
			'recommendations': string_list(result.get('recommendations')),
			'monitoring_keywords': string_list(result.get('monitoring_keywords')),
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
	'brand_sentiment_orchestrator': {'description': 'Analyzes brand sentiment across channels and generates reputation strategies.',
	 'method': 'analyze_brand_sentiment',
	 'params': [{'name': 'brand_name', 'type': 'str', 'required': True},
	            {'name': 'sources',
	             'type': 'list',
	             'required': False,
	             'default': ['social_media', 'news_articles', 'customer_reviews']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.brand_sentiment_orchestrator',
	 'class': 'BrandSentimentOrchestrator',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
