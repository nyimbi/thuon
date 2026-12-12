"""WebAuthn passkey storage + ceremony helpers (local-first).

Credentials live in a small SQLite DB (`writable_data_dir()/passkeys.db`
or `$THUON_PASSKEY_DB_PATH`). The webauthn calls are wrapped in plain
functions so tests can inject fakes without a real authenticator.
"""
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()  # re-entrant: _connect() is called while holding it
_conn: sqlite3.Connection | None = None


def _db_path() -> Path:
	env = os.environ.get('THUON_PASSKEY_DB_PATH')
	if env:
		return Path(env)
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'passkeys.db'


def _connect() -> sqlite3.Connection:
	global _conn
	if _conn is not None:
		return _conn
	# Fully serialized init (RLock: callers like add_credential already
	# hold it); without this, concurrent first calls leak connections.
	with _LOCK:
		if _conn is None:
			path = _db_path()
			path.parent.mkdir(parents=True, exist_ok=True)
			_conn = sqlite3.connect(str(path), check_same_thread=False)
			_conn.row_factory = sqlite3.Row
			_conn.execute(
				"""CREATE TABLE IF NOT EXISTS passkey_credentials (
					credential_id TEXT PRIMARY KEY,
					user_handle   TEXT NOT NULL,
					public_key    TEXT NOT NULL,
					sign_count    INTEGER NOT NULL DEFAULT 0,
					name          TEXT DEFAULT '',
					created_at    REAL NOT NULL
				)""")
			_conn.commit()
	return _conn


def reset_for_tests() -> None:
	global _conn
	with _LOCK:
		if _conn is not None:
			_conn.close()
		_conn = None


def add_credential(credential_id_b64: str, user_handle: str, public_key_b64: str,
                   sign_count: int = 0, name: str = '') -> dict:
	with _LOCK:
		conn = _connect()
		conn.execute(
			"""INSERT OR REPLACE INTO passkey_credentials
			   (credential_id, user_handle, public_key, sign_count, name, created_at)
			   VALUES (?, ?, ?, ?, ?, ?)""",
			(credential_id_b64, user_handle, public_key_b64, int(sign_count), name, time.time()))
		conn.commit()
	return get_credential(credential_id_b64) or {}


def get_credential(credential_id_b64: str) -> dict | None:
	row = _connect().execute(
		'SELECT * FROM passkey_credentials WHERE credential_id = ?', (credential_id_b64,)).fetchone()
	return dict(row) if row else None


def list_credentials(user_handle: str | None = None) -> list[dict]:
	if user_handle:
		rows = _connect().execute(
			'SELECT * FROM passkey_credentials WHERE user_handle = ? ORDER BY created_at',
			(user_handle,)).fetchall()
	else:
		rows = _connect().execute(
			'SELECT * FROM passkey_credentials ORDER BY created_at').fetchall()
	return [dict(r) for r in rows]


def update_sign_count(credential_id_b64: str, sign_count: int) -> None:
	with _LOCK:
		conn = _connect()
		conn.execute('UPDATE passkey_credentials SET sign_count = ? WHERE credential_id = ?',
		             (int(sign_count), credential_id_b64))
		conn.commit()


def delete_credential(credential_id_b64: str) -> bool:
	with _LOCK:
		conn = _connect()
		cur = conn.execute('DELETE FROM passkey_credentials WHERE credential_id = ?',
		                   (credential_id_b64,))
		conn.commit()
		return cur.rowcount > 0


# ── Ceremony wrappers (thin, injectable in tests) ──

def gen_registration_options(rp_id: str, rp_name: str, user_handle: bytes,
                             user_name: str, exclude_ids_b64: list[str]) -> Any:
	from webauthn import generate_registration_options, options_to_json
	from webauthn.helpers.structs import PublicKeyCredentialDescriptor

	exclude = None
	if exclude_ids_b64:
		from webauthn import base64url_to_bytes

		exclude = [PublicKeyCredentialDescriptor(id=base64url_to_bytes(i)) for i in exclude_ids_b64]
	opts = generate_registration_options(
		rp_id=rp_id, rp_name=rp_name, user_id=user_handle, user_name=user_name,
		user_display_name=user_name, exclude_credentials=exclude)
	return options_to_json(opts)


def verify_registration(credential: Any, challenge_b64: str, rp_id: str, origin: str) -> Any:
	from webauthn import base64url_to_bytes, verify_registration_response

	return verify_registration_response(
		credential=credential,
		expected_challenge=base64url_to_bytes(challenge_b64),
		expected_rp_id=rp_id,
		expected_origin=origin)


def gen_authentication_options(rp_id: str, allow_ids_b64: list[str]) -> Any:
	from webauthn import base64url_to_bytes, generate_authentication_options, options_to_json
	from webauthn.helpers.structs import PublicKeyCredentialDescriptor

	allow = None
	if allow_ids_b64:
		allow = [PublicKeyCredentialDescriptor(id=base64url_to_bytes(i)) for i in allow_ids_b64]
	opts = generate_authentication_options(rp_id=rp_id, allow_credentials=allow)
	return options_to_json(opts)


def verify_authentication(credential: Any, challenge_b64: str, rp_id: str, origin: str,
                          public_key_b64: str, current_sign_count: int) -> Any:
	from webauthn import base64url_to_bytes, verify_authentication_response

	return verify_authentication_response(
		credential=credential,
		expected_challenge=base64url_to_bytes(challenge_b64),
		expected_rp_id=rp_id,
		expected_origin=origin,
		credential_public_key=base64url_to_bytes(public_key_b64),
		credential_current_sign_count=int(current_sign_count))
