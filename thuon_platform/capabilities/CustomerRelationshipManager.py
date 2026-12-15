# capabilities/CustomerRelationshipManager.py

import datetime as _dt
import json
import re

from core.ai_engine import AIModel
from core.capability_support import (
	clamp,
	persist_record,
	require_mapping,
	require_text,
	stable_id,
	structured_call,
)
from core.data_handler import DatabaseHandler

_STAGES = ('prospect', 'qualified', 'proposal', 'negotiation', 'won', 'lost', 'churned')
_STAGE_PROBABILITY = {
	'prospect': 0.1, 'qualified': 0.25, 'proposal': 0.5,
	'negotiation': 0.75, 'won': 1.0, 'lost': 0.0, 'churned': 0.0,
}


def _as_list(value) -> list:
	if isinstance(value, list):
		return value
	if value in (None, ''):
		return []
	return [value]


def _email_domain(contact: dict) -> str:
	email = str(contact.get('email') or '').strip().lower()
	return email.rsplit('@', 1)[1] if '@' in email else ''


def _contact_warnings(contact: dict) -> list[str]:
	warnings: list[str] = []
	email = str(contact.get('email') or '')
	if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
		warnings.append('contact email looks malformed')
	phone = str(contact.get('phone') or '')
	if phone and len(re.sub(r'\D', '', phone)) < 7:
		warnings.append('contact phone has fewer than 7 digits')
	return warnings


def _next_activities(actions: list) -> list[dict]:
	due = (_dt.date.today() + _dt.timedelta(days=7)).isoformat()
	out = []
	for action in actions[:10]:
		text = action.get('action') if isinstance(action, dict) else action
		if not str(text or '').strip():
			continue
		out.append({'action': str(text), 'owner': 'account_owner', 'due': due, 'due_basis': 'default_7d'})
	return out


def _possible_duplicates(customer_name: str, warnings: list[str]) -> list[dict]:
	try:
		from core.crm_store import get_crm_store
		matches = get_crm_store().search_contacts(organization=customer_name)
	except Exception as exc:
		warnings.append(f'duplicate lookup unavailable: {exc}')
		return []
	return [
		{
			'name': m.get('name', ''),
			'email': m.get('email', ''),
			'organization': m.get('organization', ''),
		}
		for m in (matches or [])[:5]
	]


class CustomerRelationshipManager:
	def __init__(self, ai_engine: AIModel, data_handler: DatabaseHandler | None = None):
		self.ai_engine = ai_engine
		self.data_handler = data_handler

	def create_customer_profile(self, customer_name: str, contact_details: dict, industry: str) -> dict:
		require_text(customer_name=customer_name, industry=industry)
		require_mapping('contact_details', contact_details)

		warnings: list[str] = _contact_warnings(contact_details)
		customer_id = stable_id(customer_name)
		domain = _email_domain(contact_details)
		identity = {
			'normalized_name': re.sub(r'\s+', ' ', customer_name).strip().lower(),
			'email_domain': domain,
			# A shared domain (gmail.com) is a dedupe hint, never an identity.
			'dedupe_key': f'{customer_id}:{domain}' if domain else customer_id,
		}
		possible_duplicates = _possible_duplicates(customer_name, warnings)

		prompt = (
			f'You are a CRM specialist. Create a comprehensive customer profile.\n\n'
			f'Customer Name: {customer_name}\nIndustry: {industry}\n'
			f'Contact Details: {json.dumps(contact_details)[:2000]}\n\n'
			f'Return JSON with keys: company_size_estimate, decision_making_process, '
			f'key_pain_points (list), buying_signals (list), relationship_stage '
			f'(one of {list(_STAGES)}), recommended_next_actions (list), '
			f'communication_preferences, account_health_score (0-100), '
			f'upsell_opportunities (list), opportunity_value (number, estimated deal value).'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['key_pain_points'],
			optional_keys=['buying_signals', 'account_health_score', 'relationship_stage',
			               'opportunity_value'],
		)

		warnings += list(result.get('warnings') or [])
		stage = str(result.get('relationship_stage') or 'prospect').strip().lower()
		if stage not in _STAGES:
			warnings.append(f'unknown relationship_stage {stage!r} replaced with prospect')
			stage = 'prospect'
		probability = _STAGE_PROBABILITY[stage]

		try:
			opportunity_value = max(0.0, float(result.get('opportunity_value') or 0))
		except (TypeError, ValueError):
			opportunity_value = 0.0
			warnings.append('non-numeric opportunity_value reset to 0')

		actions = _as_list(result.get('recommended_next_actions'))
		profile: dict = {
			'customer_id': customer_id,
			'customer_name': customer_name,
			'identity': identity,
			'possible_duplicates': possible_duplicates,
			'industry': industry,
			'contact_details': contact_details,
			'company_size_estimate': result.get('company_size_estimate') or '',
			'decision_making_process': result.get('decision_making_process') or '',
			'key_pain_points': _as_list(result.get('key_pain_points')),
			'buying_signals': _as_list(result.get('buying_signals')),
			'relationship_stage': stage,
			'stage_probability': probability,
			'opportunity_value': opportunity_value,
			'forecast_weighted_value': round(opportunity_value * probability, 2),
			'recommended_next_actions': actions,
			'next_activities': _next_activities(actions),
			'communication_preferences': result.get('communication_preferences') or {},
			'account_health_score': clamp(result.get('account_health_score'), 0, 100, default=50),
			'upsell_opportunities': _as_list(result.get('upsell_opportunities')),
			'status': 'success',
			'warnings': warnings,
		}
		now = _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()
		profile['activity_timeline'] = [{
			'type': 'profile_created',
			'at': now,
			'summary': (
				f'Profile generated for {customer_name} '
				f'({stage}, health {profile["account_health_score"]})'
			),
		}]
		if result.get('status') == 'degraded':
			profile['raw_response'] = result.get('raw_response', '')

		profile['persistence'] = persist_record(
			self.data_handler, 'customers',
			{
				'name': customer_name,
				'industry': industry,
				'contact_details': json.dumps(contact_details),
			},
			context='customer_relationship_manager',
		)
		return profile


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'customer_relationship_manager': {'description': 'Creates and manages customer profiles with CRM intelligence.',
	 'method': 'create_customer_profile',
	 'params': [{'name': 'customer_name', 'type': 'str', 'required': True},
	            {'name': 'contact_details', 'type': 'dict', 'required': True},
	            {'name': 'industry', 'type': 'str', 'required': True}],
	 'deps': ['ai_engine', 'db_handler'],
	 'module': 'capabilities.CustomerRelationshipManager',
	 'class': 'CustomerRelationshipManager',
	 'category': 'data',
	 'builder': False,
	 'effects': 'write'},
}
