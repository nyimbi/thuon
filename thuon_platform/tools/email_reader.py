import imaplib
import email
import email.header
import email.message  # `import email` alone does not bind the submodule
import html
import os
import re
from email.utils import parsedate_to_datetime
from typing import Any

from core.capability_support import clamp
from core.settings_manager import get_settings

_MAX_BODY = 20000


class EmailReader:

	def read_inbox(self, folder: str = 'INBOX', max_messages: int = 20, search_filter: str = 'UNSEEN', mark_read: bool = False) -> dict[str, Any]:
		try:
			folder = str(folder or 'INBOX').strip() or 'INBOX'
			search_filter = str(search_filter or 'UNSEEN')
			if any(ch in folder for ch in '\r\n') or any(ch in search_filter for ch in '\r\n'):
				return {'status': 'error', 'error': 'folder and search_filter must not contain CR/LF'}
			max_messages = int(clamp(max_messages, 1, 200, default=20))

			settings = get_settings()
			imap_host = settings.get_setting('tools.email.imap_host', '')
			port = int(settings.get_setting('tools.email.imap_port', 993))
			username = settings.get_setting('tools.email.username', '')
			# Credentials from the environment win; config is the fallback.
			password = os.environ.get('THUON_IMAP_PASSWORD') or settings.get_setting('tools.email.password', '')

			if not imap_host:
				return {'status': 'error', 'error': 'Email not configured. Set tools.email.* in config.yaml'}

			mail = imaplib.IMAP4_SSL(imap_host, port)
			mail.login(username, password)
			mail.select(folder)

			status, data = mail.search(None, search_filter)
			if status != 'OK':
				return {'status': 'error', 'error': f'Search failed: {status}'}

			all_uids = data[0].split()
			uids = all_uids[-max_messages:]

			messages: list[dict[str, Any]] = []
			skipped = 0
			for uid in uids:
				try:
					_, msg_data = mail.fetch(uid, '(RFC822)')
					if not msg_data or not isinstance(msg_data[0], tuple):
						continue
					raw = msg_data[0][1]
					msg = email.message_from_bytes(raw if isinstance(raw, bytes) else bytes(raw))

					from_addr = self._decode_header(msg.get('From', ''))
					to_addr = self._decode_header(msg.get('To', ''))
					subject = self._decode_header(msg.get('Subject', ''))
					date = msg.get('Date', '')

					body, has_attachments = self._extract_body(msg)

					if mark_read:
						mail.store(uid, '+FLAGS', '\\Seen')

					messages.append({
						'uid': uid.decode(),
						'from': from_addr,
						'to': to_addr,
						'subject': subject,
						'date': date,
						'date_iso': self._parse_date(date),
						'body': body[:_MAX_BODY],
						'has_attachments': has_attachments,
					})
				except Exception:
					# Skip malformed messages, but count them so the loss is visible.
					skipped += 1
					continue

			mail.logout()

			return {
				'status': 'success',
				'folder': folder,
				'messages': messages,
				'count': len(messages),
				'skipped': skipped,
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def _decode_header(self, value: str) -> str:
		parts = email.header.decode_header(value)
		decoded = []
		for part, charset in parts:
			if isinstance(part, bytes):
				decoded.append(part.decode(charset or 'utf-8', errors='replace'))
			else:
				decoded.append(part)
		return ''.join(decoded)

	def _extract_body(self, msg: email.message.Message) -> tuple[str, bool]:
		plain = ''
		html = ''
		has_attachments = False

		if msg.is_multipart():
			for part in msg.walk():
				ct = part.get_content_type()
				cd = str(part.get('Content-Disposition', ''))
				# count inline attachments too
				if 'attachment' in cd:
					has_attachments = True
					continue
				if ct == 'text/plain' and not plain:
					payload = part.get_payload(decode=True)
					# decode=True yields bytes; the stub also admits the
					# undecoded Message when decoding is not possible.
					if isinstance(payload, bytes):
						plain = payload.decode(part.get_content_charset() or 'utf-8', errors='replace')
				elif ct == 'text/html' and not html:
					payload = part.get_payload(decode=True)
					if isinstance(payload, bytes):
						html = payload.decode(part.get_content_charset() or 'utf-8', errors='replace')
		else:
			ct = msg.get_content_type()
			payload = msg.get_payload(decode=True)
			if isinstance(payload, bytes):
				text = payload.decode(msg.get_content_charset() or 'utf-8', errors='replace')
				if ct == 'text/plain':
					plain = text
				elif ct == 'text/html':
					html = text

		if plain:
			return plain.strip(), has_attachments
		if html:
			return self._strip_tags(html).strip(), has_attachments
		return '', has_attachments

	def _strip_tags(self, html_text: str) -> str:
		return html.unescape(re.sub(r'<[^>]+>', '', html_text))

	@staticmethod
	def _parse_date(value: str) -> str:
		"""RFC 2822 header date -> ISO 8601, or '' when unparseable."""
		try:
			return parsedate_to_datetime(value).isoformat()
		except (TypeError, ValueError):
			return ''


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'email_reader': {'description': 'Read emails from an IMAP mailbox. Returns messages with from, to, subject, date, '
	                'body (plain text preferred, HTML stripped as fallback), and attachment flag.',
	 'method': 'read_inbox',
	 'params': [{'name': 'folder',
	             'type': 'str',
	             'required': False,
	             'default': 'INBOX',
	             'description': 'IMAP folder to read from'},
	            {'name': 'max_messages',
	             'type': 'int',
	             'required': False,
	             'default': 20,
	             'description': 'Maximum number of messages to fetch (latest N matching the filter)'},
	            {'name': 'search_filter',
	             'type': 'str',
	             'required': False,
	             'default': 'UNSEEN',
	             'description': 'IMAP search filter (e.g. UNSEEN, ALL, FROM "user@example.com")'},
	            {'name': 'mark_read',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'Mark fetched messages as read (\\Seen flag)'}],
	 'deps': [],
	 'module': 'tools.email_reader',
	 'class': 'EmailReader',
	 'category': 'data',
	 'builder': False,
	 'effects': 'read'},
}
