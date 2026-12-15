from datetime import datetime, timedelta, timezone
from typing import Any

try:
	from ddgs import DDGS
except ImportError:
	DDGS = None

from core.capability_support import clamp, require_text
from core.settings_manager import get_settings


def _parse_date(value) -> datetime | None:
	if not value:
		return None
	try:
		parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
	except ValueError:
		return None
	return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _normalise_articles(raw, cutoff: datetime) -> list[dict[str, Any]]:
	articles: list[dict[str, Any]] = []
	seen: set[str] = set()
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		url = str(item.get('url') or '').strip()
		title = str(item.get('title') or '').strip()
		if not url or not title or url in seen:
			continue
		published = str(item.get('date') or '')
		published_at = _parse_date(published)
		if published_at and published_at < cutoff:
			continue
		seen.add(url)
		articles.append({
			'title': title,
			'url': url,
			'summary': str(item.get('body') or '')[:1000],
			'published': published,
			'published_at': published_at.isoformat() if published_at else '',
			'source': str(item.get('source') or ''),
		})
	dated = [a for a in articles if a['published_at']]
	undated = [a for a in articles if not a['published_at']]
	dated.sort(key=lambda a: a['published_at'], reverse=True)
	return dated + undated


class NewsSearcher:

	def search(self, query: str, max_results: int | None = None, days_back: int | None = None) -> dict:
		require_text(query=query)
		if DDGS is None:
			return {'status': 'error', 'error': 'Package ddgs not installed. Run: uv add ddgs'}

		try:
			settings = get_settings()
			max_results = int(clamp(
				max_results if max_results is not None else settings.get_setting('news.max_results', 10),
				1, 50, default=10,
			))
			days_back = int(clamp(
				days_back if days_back is not None else settings.get_setting('news.days_back', 7),
				0, 365, default=7,
			))
			cutoff = datetime.now(tz=timezone.utc) - timedelta(days=days_back)

			raw = list(DDGS().news(query, max_results=max_results))
			articles = _normalise_articles(raw, cutoff)

			return {
				'status': 'success',
				'query': query,
				'articles': articles,
				'count': len(articles),
				'filters': {'max_results': max_results, 'days_back': days_back},
				'dropped': max(0, len(raw) - len(articles)),
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'news_searcher': {'description': 'Search recent news articles via DuckDuckGo, filtered to a rolling time window.',
	 'method': 'search',
	 'params': [{'name': 'query',
	             'type': 'str',
	             'required': True,
	             'description': 'News search query string'},
	            {'name': 'max_results',
	             'type': 'int',
	             'required': False,
	             'default': 10,
	             'description': 'Maximum number of raw results to fetch from DuckDuckGo'},
	            {'name': 'days_back',
	             'type': 'int',
	             'required': False,
	             'default': 7,
	             'description': 'Only return articles published within this many days'}],
	 'deps': [],
	 'module': 'tools.news_search',
	 'class': 'NewsSearcher',
	 'category': 'research',
	 'builder': False,
	 'effects': 'read'},
}
