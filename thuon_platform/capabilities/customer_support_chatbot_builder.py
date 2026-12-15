# capabilities/customer_support_chatbot_builder.py

from core.ai_engine import AIModel
from core.capability_support import require_list, require_text, string_list, structured_call


class CustomerSupportChatbotBuilder:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def design_chatbot_flow(self, support_area: str, common_customer_queries: list, desired_chatbot_persona: str) -> dict:
		require_text(support_area=support_area, desired_chatbot_persona=desired_chatbot_persona)
		require_list('common_customer_queries', common_customer_queries)
		queries = string_list(common_customer_queries)[:10]
		queries_str = '\n'.join(f'- {q}' for q in queries)

		prompt = (
			f"You are a conversational AI designer. Design a customer support chatbot flow.\n\n"
			f"Support Area: {support_area}\nChatbot Persona: {desired_chatbot_persona}\n"
			f"Common Customer Queries:\n{queries_str}\n\n"
			f"Return JSON with keys: chatbot_name, persona_description, "
			f"intents (list, each with: intent_name, example_utterances (list), "
			f"response_template, follow_up_actions (list)), "
			f"conversation_flows (list, each with: trigger, steps (list of: message, user_options)), "
			f"escalation_triggers (list), handoff_to_human_criteria (list), "
			f"fallback_responses (list), success_metrics (list), "
			f"integration_requirements (list), training_data_recommendations."
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['intents'],
			optional_keys=['escalation_triggers', 'handoff_to_human_criteria',
			               'fallback_responses', 'success_metrics',
			               'integration_requirements'],
		)

		intents: list[dict] = []
		seen: set[str] = set()
		for item in result.get('intents') if isinstance(result.get('intents'), list) else []:
			if not isinstance(item, dict):
				continue
			name = str(item.get('intent_name') or '').strip()
			if not name or name.lower() in seen:
				continue
			seen.add(name.lower())
			intents.append({
				'intent_name': name,
				'example_utterances': string_list(item.get('example_utterances')),
				'response_template': str(item.get('response_template') or ''),
				'follow_up_actions': string_list(item.get('follow_up_actions')),
			})

		flows: list[dict] = []
		for item in result.get('conversation_flows') if isinstance(result.get('conversation_flows'), list) else []:
			if not isinstance(item, dict):
				continue
			steps = []
			for step in item.get('steps') if isinstance(item.get('steps'), list) else []:
				if isinstance(step, dict):
					steps.append({
						'message': str(step.get('message') or ''),
						'user_options': string_list(step.get('user_options')),
					})
			flows.append({'trigger': str(item.get('trigger') or ''), 'steps': steps})

		out: dict = {
			'support_area': support_area,
			'chatbot_name': str(result.get('chatbot_name') or ''),
			'persona_description': str(result.get('persona_description') or desired_chatbot_persona),
			'intents': intents,
			'conversation_flows': flows,
			'escalation_triggers': string_list(result.get('escalation_triggers')),
			'handoff_to_human_criteria': string_list(result.get('handoff_to_human_criteria')),
			'fallback_responses': string_list(result.get('fallback_responses')),
			'success_metrics': string_list(result.get('success_metrics')),
			'integration_requirements': string_list(result.get('integration_requirements')),
			'training_data_recommendations': result.get('training_data_recommendations') or '',
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': list(result.get('warnings') or []),
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'customer_support_chatbot_builder': {'description': 'Designs customer support chatbot flows with intents, responses, and escalation '
	                'paths.',
	 'method': 'design_chatbot_flow',
	 'params': [{'name': 'support_area', 'type': 'str', 'required': True},
	            {'name': 'common_customer_queries', 'type': 'list', 'required': True},
	            {'name': 'desired_chatbot_persona', 'type': 'str', 'required': True}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.customer_support_chatbot_builder',
	 'class': 'CustomerSupportChatbotBuilder',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
