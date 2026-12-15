# capabilities/psychographic_profile_generator_analyzer.py

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list, structured_call
from core.search_engine import SearchEngine


class PsychographicProfileGeneratorAnalyzer:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def generate_customer_psychographic_profile(self, target_segment_description: str, profile_dimensions: list = ['values', 'interests', 'lifestyle', 'personality']) -> dict:
		require_text(target_segment_description=target_segment_description)
		dimensions = string_list(profile_dimensions) or ['values']
		warnings: list[str] = []

		context = ''
		try:
			results = self.search_engine.search(
				f"psychographic profile {target_segment_description} consumer behavior", num_results=3,
			)
			context = '\n'.join(f"- {r.get('body', '')[:250]}" for r in results)
		except Exception as exc:
			warnings.append(f'search unavailable: {exc}')

		dimensions_str = ', '.join(dimensions)
		prompt = (
			f"You are a consumer psychologist and market researcher. Generate a psychographic profile.\n\n"
			f"Target Segment: {target_segment_description}\nProfile Dimensions: {dimensions_str}\n\n"
			f"Research context:\n{context}\n\n"
			f"Return JSON with keys: segment_name, segment_summary, "
			f"psychographic_profile (object with one key per dimension containing a detailed "
			f"description), motivators (list), pain_points (list), decision_making_style, "
			f"brand_affinities (list), media_consumption_habits (list), "
			f"messaging_recommendations (list), product_feature_priorities (list), "
			f"persona_name, persona_quote."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['psychographic_profile'],
			optional_keys=['motivators', 'pain_points', 'brand_affinities',
			               'media_consumption_habits', 'messaging_recommendations',
			               'product_feature_priorities'],
		)
		warnings += list(result.get('warnings') or [])

		raw = result.get('psychographic_profile') if isinstance(result.get('psychographic_profile'), dict) else {}
		profile = {}
		for dimension in dimensions:
			value = raw.get(dimension)
			if value is None:
				warnings.append(f'dimension {dimension!r} was requested but not profiled')
				profile[dimension] = ''
			else:
				profile[dimension] = str(value)
		for extra, value in raw.items():
			if extra not in profile:
				profile[str(extra)] = str(value)

		out: dict = {
			'segment_name': str(result.get('segment_name') or ''),
			'segment_summary': str(result.get('segment_summary') or ''),
			'dimensions': dimensions,
			'psychographic_profile': profile,
			'motivators': string_list(result.get('motivators')),
			'pain_points': string_list(result.get('pain_points')),
			'decision_making_style': result.get('decision_making_style') or '',
			'brand_affinities': string_list(result.get('brand_affinities')),
			'media_consumption_habits': string_list(result.get('media_consumption_habits')),
			'messaging_recommendations': string_list(result.get('messaging_recommendations')),
			'product_feature_priorities': string_list(result.get('product_feature_priorities')),
			'persona_name': str(result.get('persona_name') or ''),
			'persona_quote': str(result.get('persona_quote') or ''),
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
	'psychographic_profile_generator_analyzer': {'description': 'Generates detailed psychographic profiles for customer segments.',
	 'method': 'generate_customer_psychographic_profile',
	 'params': [{'name': 'target_segment_description', 'type': 'str', 'required': True},
	            {'name': 'profile_dimensions',
	             'type': 'list',
	             'required': False,
	             'default': ['values', 'interests', 'lifestyle', 'personality']}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.psychographic_profile_generator_analyzer',
	 'class': 'PsychographicProfileGeneratorAnalyzer',
	 'category': 'research',
	 'builder': False,
	 'effects': 'write'},
}
