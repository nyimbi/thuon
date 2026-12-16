import os
import re
import smtplib
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

from core.capability_support import require_text
from core.settings_manager import get_settings

_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
_MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024


def _addresses(value: str) -> list[str]:
	return [a.strip() for a in str(value or '').replace(';', ',').split(',') if a.strip()]


def _check_header(name: str, value: str) -> None:
	if '\r' in value or '\n' in value:
		raise ValueError(f'{name} must not contain CR/LF (header injection)')


def _attachment_paths(attachments) -> list[Path]:
	paths: list[Path] = []
	total = 0
	for item in attachments if isinstance(attachments, list) else []:
		path = Path(item)
		if not path.is_file():
			raise ValueError(f'attachment not found: {path}')
		total += path.stat().st_size
		if total > _MAX_ATTACHMENT_BYTES:
			raise ValueError('attachments exceed the 25 MB limit')
		paths.append(path)
	return paths


class EmailSender:

	def __init__(self, outbox_store=None):
		self._outbox_store = outbox_store

	def _outbox(self):
		if self._outbox_store is not None:
			return self._outbox_store
		from core.email_outbox import EmailOutboxStore

		return EmailOutboxStore()

	def schedule_send(self, to: str, subject: str, body: str, send_at: str,
					  attachments: list = [], cc: str = '',
					  html_body: str = '') -> dict[str, Any]:
		"""Queue an email for future delivery (flushed by the
		email_outbox_flush builtin job). Payload is immutable once
		queued; cancel and re-queue to change it."""
		try:
			require_text(to=to, subject=subject, body=body, send_at=send_at)
			for name, value in (('to', to), ('subject', subject), ('cc', cc)):
				_check_header(name, value)
			invalid = [a for a in _addresses(to) + _addresses(cc)
					   if not _EMAIL_RE.match(a)]
			if invalid:
				return {'status': 'error',
						'error': f'invalid recipient(s): {invalid}'}
			_attachment_paths(attachments)  # fail fast on missing/oversized
			paths = [str(p) for p in attachments] if isinstance(attachments, list) else []
			row = self._outbox().queue_email(
				to, subject, body, send_at, cc=cc, html_body=html_body,
				attachments=paths)
			return {'status': 'success', 'queued': True, 'email': row}
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}

	def list_scheduled(self, status: str = 'queued') -> dict[str, Any]:
		rows = self._outbox().list_queued(status=str(status or ''))
		return {'status': 'success', 'count': len(rows), 'emails': rows}

	def cancel_scheduled(self, email_id: str) -> dict[str, Any]:
		try:
			require_text(email_id=email_id)
			row = self._outbox().cancel(email_id)
			return {'status': 'success', 'email': row}
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}

	def send(self, to: str, subject: str, body: str, attachments: list = [], cc: str = '', html_body: str = '') -> dict[str, Any]:
		try:
			require_text(to=to, subject=subject, body=body)
			for name, value in (('to', to), ('subject', subject), ('cc', cc)):
				_check_header(name, value)
			recipients = _addresses(to) + _addresses(cc)
			invalid = [a for a in recipients if not _EMAIL_RE.match(a)]
			if invalid:
				return {'status': 'error', 'error': f'invalid recipient(s): {invalid}'}
			attachment_paths = _attachment_paths(attachments)

			settings = get_settings()
			smtp_host = settings.get_setting('tools.email.smtp_host', '')
			port = int(settings.get_setting('tools.email.smtp_port', 587))
			username = settings.get_setting('tools.email.username', '')
			# Credentials from the environment win; config is the fallback.
			password = os.environ.get('THUON_SMTP_PASSWORD') or settings.get_setting('tools.email.password', '')
			from_addr = settings.get_setting('tools.email.from_address', username)

			if not smtp_host:
				return {'status': 'error', 'error': 'Email not configured'}

			msg = MIMEMultipart('alternative' if html_body else 'mixed')
			msg['From'] = from_addr
			msg['To'] = to
			msg['Subject'] = subject
			if cc:
				msg['Cc'] = cc

			msg.attach(MIMEText(body, 'plain'))
			if html_body:
				msg.attach(MIMEText(html_body, 'html'))

			for path in attachment_paths:
				with open(path, 'rb') as f:
					part = MIMEBase('application', 'octet-stream')
					part.set_payload(f.read())
				encoders.encode_base64(part)
				part.add_header('Content-Disposition', f'attachment; filename="{path.name}"')
				msg.attach(part)

			smtp = smtplib.SMTP(smtp_host, port)
			smtp.starttls()
			if username:
				smtp.login(username, password)
			smtp.sendmail(from_addr, recipients, msg.as_string())
			smtp.quit()

			return {
				'status': 'success',
				'to': to,
				'cc': _addresses(cc),
				'subject': subject,
				'from': from_addr,
				'attachment_count': len(attachment_paths),
				'sent': True,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'email_sender': {'description': 'Send email via SMTP with optional HTML body, CC recipients, and file attachments.',
	 'method': 'send',
	 'params': [{'name': 'to',
	             'type': 'str',
	             'required': True,
	             'description': 'Recipient email address'},
	            {'name': 'subject',
	             'type': 'str',
	             'required': True,
	             'description': 'Email subject line'},
	            {'name': 'body',
	             'type': 'str',
	             'required': True,
	             'description': 'Plain text email body'},
	            {'name': 'attachments',
	             'type': 'list',
	             'required': False,
	             'default': [],
	             'description': 'List of file paths to attach'},
	            {'name': 'cc',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'CC recipient email address'},
	            {'name': 'html_body',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional HTML version of the email body'}],
	 'deps': [],
	 'module': 'tools.email_sender',
	 'class': 'EmailSender',
	 'category': 'data',
	 'builder': True,
	 'effects': 'irreversible',
	 'method_effects': {'schedule_send': 'irreversible',
	                    'list_scheduled': 'read',
	                    'cancel_scheduled': 'write'}},
}
