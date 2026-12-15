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
	 'builder': False,
	 'effects': 'irreversible'},
}
