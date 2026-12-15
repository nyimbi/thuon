# capabilities/connectors.py
"""Two-way app connectors as Thuon capabilities.

Thin wrappers over core.connectors (Google Workspace, Microsoft Graph,
Slack). Credentials come only from the environment; unconfigured calls
return a clear setup error instead of raising.
"""

from typing import Any

from core.capability_support import clamp, require_text
from core.connectors import GoogleWorkspace, MicrosoftGraph, SlackApi, ZoomClient


class GoogleWorkspaceCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine
		self._client = GoogleWorkspace()

	def status(self) -> dict:
		return {'status': 'success', **self._client.status()}

	def gmail_list(self, query: str = '', max_results: int = 20, include_spam_trash: bool = False) -> dict:
		return self._client.gmail_list(query=query, max_results=int(clamp(max_results, 1, 100, default=20)),
		                                include_spam_trash=bool(include_spam_trash))

	def gmail_get(self, message_id: str, format: str = 'full') -> dict:
		require_text(message_id=message_id)
		return self._client.gmail_get(message_id, fmt=format)

	def gmail_send(self, to: str, subject: str, body: str = '', cc: str = '') -> dict:
		require_text(to=to, subject=subject)
		return self._client.gmail_send(to, subject, body=body, cc=cc)

	def gmail_modify(self, message_id: str, add_labels: str = '', remove_labels: str = '') -> dict:
		require_text(message_id=message_id)
		return self._client.gmail_modify(message_id, add_labels=add_labels, remove_labels=remove_labels)

	def gmail_trash(self, message_id: str) -> dict:
		require_text(message_id=message_id)
		return self._client.gmail_trash(message_id)

	def calendar_list(self, calendar_id: str = 'primary', time_min: str = '', time_max: str = '',
	                  max_results: int = 50) -> dict:
		return self._client.calendar_list_events(calendar_id=calendar_id, time_min=time_min,
		                                         time_max=time_max, max_results=int(clamp(max_results, 1, 250, default=50)))

	def calendar_create(self, summary: str, start: str, end: str, calendar_id: str = 'primary',
	                    description: str = '') -> dict:
		require_text(summary=summary, start=start, end=end)
		return self._client.calendar_create_event(summary, start, end, calendar_id=calendar_id, description=description)

	def calendar_update(self, event_id: str, calendar_id: str = 'primary', summary: str = '',
	                    start: str = '', end: str = '', description: str = '') -> dict:
		require_text(event_id=event_id)
		return self._client.calendar_update_event(event_id, calendar_id=calendar_id, summary=summary,
		                                          start=start, end=end, description=description)

	def calendar_create_meeting(self, summary: str, start: str, end: str, calendar_id: str = 'primary',
	                            description: str = '') -> dict:
		require_text(summary=summary, start=start, end=end)
		return self._client.calendar_create_meeting(summary, start, end, calendar_id=calendar_id, description=description)

	def calendar_list_meetings(self, time_min: str = '', time_max: str = '', max_results: int = 50) -> dict:
		return self._client.calendar_list_meetings(time_min=time_min, time_max=time_max,
		                                           max_results=int(clamp(max_results, 1, 250, default=50)))

	def calendar_delete(self, event_id: str, calendar_id: str = 'primary') -> dict:
		require_text(event_id=event_id)
		return self._client.calendar_delete_event(event_id, calendar_id=calendar_id)


class MicrosoftGraphCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine
		self._client = MicrosoftGraph()

	def status(self) -> dict:
		return {'status': 'success', **self._client.status()}

	def mail_list(self, folder: str = 'inbox', top: int = 20, query: str = '') -> dict:
		return self._client.mail_list(folder=folder, top=int(clamp(top, 1, 100, default=20)), query=query)

	def mail_get(self, message_id: str) -> dict:
		require_text(message_id=message_id)
		return self._client.mail_get(message_id)

	def mail_send(self, to: str, subject: str, body: str = '') -> dict:
		require_text(to=to, subject=subject)
		return self._client.mail_send(to, subject, body=body)

	def mail_mark_read(self, message_id: str, is_read: bool = True) -> dict:
		require_text(message_id=message_id)
		return self._client.mail_mark_read(message_id, is_read=bool(is_read))

	def calendar_list(self, top: int = 50, start: str = '', end: str = '') -> dict:
		return self._client.calendar_list_events(top=int(clamp(top, 1, 250, default=50)), start=start, end=end)

	def calendar_create(self, subject: str, start: str, end: str, body: str = '') -> dict:
		require_text(subject=subject, start=start, end=end)
		return self._client.calendar_create_event(subject, start, end, body=body)

	def calendar_delete(self, event_id: str) -> dict:
		require_text(event_id=event_id)
		return self._client.calendar_delete_event(event_id)

	def online_meeting_create(self, subject: str, start: str, end: str, attendees: str = '') -> dict:
		require_text(subject=subject, start=start, end=end)
		return self._client.online_meeting_create(subject, start, end, attendees=attendees)

	def online_meetings_list(self, top: int = 25) -> dict:
		return self._client.online_meetings_list(top=int(clamp(top, 1, 100, default=25)))

	def teams_list(self, top: int = 50) -> dict:
		return self._client.teams_list(top=int(clamp(top, 1, 250, default=50)))


class SlackApiCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine
		self._client = SlackApi()

	def status(self) -> dict:
		return {'status': 'success', **self._client.status()}

	def channels_list(self, types: str = 'public_channel,private_channel', limit: int = 100) -> dict:
		return self._client.channels_list(types=types, limit=int(clamp(limit, 1, 1000, default=100)))

	def channel_history(self, channel_id: str, limit: int = 20) -> dict:
		require_text(channel_id=channel_id)
		return self._client.channel_history(channel_id, limit=int(clamp(limit, 1, 200, default=20)))


class ZoomCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine
		self._client = ZoomClient()

	def status(self) -> dict:
		return {'status': 'success', **self._client.status()}

	def list_meetings(self, user_id: str = 'me', type: str = 'scheduled', page_size: int = 30) -> dict:
		return self._client.list_meetings(user_id=user_id, type=type,
		                                  page_size=int(clamp(page_size, 1, 300, default=30)))

	def create_meeting(self, topic: str, start_time: str = '', duration_min: int = 60,
	                   user_id: str = 'me', agenda: str = '') -> dict:
		require_text(topic=topic)
		return self._client.create_meeting(topic, start_time=start_time,
		                                   duration_min=int(clamp(duration_min, 1, 1440, default=60)),
		                                   user_id=user_id, agenda=agenda)

	def get_meeting(self, meeting_id: str) -> dict:
		require_text(meeting_id=meeting_id)
		return self._client.get_meeting(meeting_id)

	def delete_meeting(self, meeting_id: str) -> dict:
		require_text(meeting_id=meeting_id)
		return self._client.delete_meeting(meeting_id)

	def list_recordings(self, from_date: str = '', to_date: str = '', user_id: str = 'me') -> dict:
		return self._client.list_recordings(from_date=from_date, to_date=to_date, user_id=user_id)


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'zoom_meetings': {'description': 'Two-way Zoom connector: list/create/get/delete meetings (join_url returned) and '
	                'list cloud recordings, via server-to-server OAuth '
	                '(THUON_ZOOM_ACCOUNT_ID/CLIENT_ID/CLIENT_SECRET) or a preset access token.',
	 'method': 'list_meetings',
	 'params': [{'name': 'user_id',
	             'type': 'str',
	             'required': False,
	             'default': 'me',
	             'description': 'Zoom user id (me = token owner)'},
	            {'name': 'type',
	             'type': 'str',
	             'required': False,
	             'default': 'scheduled',
	             'description': 'scheduled|live|upcoming'},
	            {'name': 'page_size',
	             'type': 'int',
	             'required': False,
	             'default': 30,
	             'description': 'Page size (1-300)'}],
	 'deps': [],
	 'connector': {'substrate': 'vendor-api', 'apps': ['zoom-meetings']},
	 'module': 'capabilities.connectors',
	 'class': 'ZoomCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'read',
	 'method_effects': {'delete_meeting': 'irreversible', 'create_meeting': 'write'}},
	'google_workspace': {'description': 'Two-way Google Workspace connector: Gmail list/get/send/modify/trash and Google '
	                'Calendar list/create/update/delete via env OAuth '
	                '(THUON_GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN). Quota-aware (429 + Retry-After '
	                'surfaced).',
	 'method': 'gmail_list',
	 'params': [{'name': 'query',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Gmail search query, e.g. "invoices after:2026/12/01"'},
	            {'name': 'max_results',
	             'type': 'int',
	             'required': False,
	             'default': 20,
	             'description': 'Max messages (1-100)'},
	            {'name': 'include_spam_trash', 'type': 'bool', 'required': False, 'default': False}],
	 'deps': [],
	 'connector': {'substrate': 'vendor-api', 'apps': ['gmail', 'google-calendar', 'google-meet']},
	 'module': 'capabilities.connectors',
	 'class': 'GoogleWorkspaceCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'read',
	 'method_effects': {'gmail_send': 'irreversible',
	                    'gmail_trash': 'irreversible',
	                    'calendar_delete': 'irreversible',
	                    'gmail_modify': 'write',
	                    'calendar_create': 'write',
	                    'calendar_update': 'write',
	                    'calendar_create_meeting': 'write'}},
	'microsoft_graph': {'description': 'Two-way Microsoft Graph connector: Outlook mail list/get/send/mark-read, calendar '
	                'list/create/delete, Teams list. App-only (client credentials) or preset user '
	                'token via THUON_MS_* env; 429 throttling surfaced with Retry-After.',
	 'method': 'mail_list',
	 'params': [{'name': 'folder',
	             'type': 'str',
	             'required': False,
	             'default': 'inbox',
	             'description': 'Mail folder (inbox, sentitems, drafts...)'},
	            {'name': 'top',
	             'type': 'int',
	             'required': False,
	             'default': 20,
	             'description': 'Max messages (1-100)'},
	            {'name': 'query',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'KQL search text'}],
	 'deps': [],
	 'connector': {'substrate': 'vendor-api',
	               'apps': ['microsoft-graph-mail',
	                        'microsoft-graph-calendar',
	                        'microsoft-teams',
	                        'microsoft-teams-meetings']},
	 'module': 'capabilities.connectors',
	 'class': 'MicrosoftGraphCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'read',
	 'method_effects': {'mail_send': 'irreversible',
	                    'calendar_delete': 'irreversible',
	                    'mail_mark_read': 'write',
	                    'calendar_create': 'write',
	                    'online_meeting_create': 'write'}},
	'slack_api': {'description': 'Slack API read connector (bot token THUON_SLACK_BOT_TOKEN): list channels and '
	                'read channel history. Sending remains the builtin webhook tool.',
	 'method': 'channels_list',
	 'params': [{'name': 'types',
	             'type': 'str',
	             'required': False,
	             'default': 'public_channel,private_channel',
	             'description': 'Conversation types to list'},
	            {'name': 'limit',
	             'type': 'int',
	             'required': False,
	             'default': 100,
	             'description': 'Max channels (1-1000)'}],
	 'deps': [],
	 'connector': {'substrate': 'vendor-api', 'apps': ['slack-api']},
	 'module': 'capabilities.connectors',
	 'class': 'SlackApiCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'read'},
}
