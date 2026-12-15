# core/household.py
"""Household entity store: members, profile facts, and assets
(vehicles, pets, policies, appliances) — the static facts life
capabilities key off (architecture principle 3).

One SQLite file (household.db), the deadlines store pattern.
Assets carry optional expiry dates; expiry_radar stays the deadline
surface of record (assets listed here are not duplicated into it).
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path

_LOCK = threading.Lock()


class HouseholdStore:
	def __init__(self, db_path: Path | str | None = None):
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'household.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		with _LOCK, self._connect() as conn:
			conn.executescript(
				"""
				CREATE TABLE IF NOT EXISTS household_facts (
					key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS household_members (
					id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL DEFAULT '',
					birth_year TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
					created_at REAL NOT NULL
				);
				CREATE TABLE IF NOT EXISTS household_assets (
					id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
					identifier TEXT NOT NULL DEFAULT '', expires_on TEXT NOT NULL DEFAULT '',
					notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
				);
				"""
			)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	def set_fact(self, key: str, value: str) -> dict:
		key = str(key or '').strip()
		if not key:
			raise ValueError('key must be non-empty')
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO household_facts (key, value, updated_at) VALUES (?, ?, ?) '
				'ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at',
				(key[:120], str(value or '')[:4000], time.time()))
		return {'key': key, 'value': str(value or '')}

	def facts(self) -> dict:
		with self._connect() as conn:
			return {r['key']: r['value'] for r in conn.execute('SELECT * FROM household_facts').fetchall()}

	def add_member(self, name: str, role: str = '', birth_year: str = '', notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('name must be non-empty')
		mid = uuid.uuid4().hex[:12]
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO household_members (id, name, role, birth_year, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				(mid, name[:200], str(role or '')[:120], str(birth_year or '')[:20],
				 str(notes or '')[:2000], time.time()))
		return self._member(mid) or {}

	def _member(self, mid: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM household_members WHERE id = ?', (str(mid),)).fetchone()
		return dict(row) if row else None

	def members(self) -> list[dict]:
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(
				'SELECT * FROM household_members ORDER BY created_at').fetchall()]

	def add_asset(self, kind: str, name: str, identifier: str = '', expires_on: str = '',
				  notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('name must be non-empty')
		if expires_on:
			try:
				from datetime import date

				date.fromisoformat(str(expires_on)[:10])
			except ValueError as exc:
				raise ValueError('expires_on must be YYYY-MM-DD') from exc
		aid = uuid.uuid4().hex[:12]
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO household_assets (id, kind, name, identifier, expires_on, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?)',
				(aid, str(kind or 'asset')[:60], name[:200], str(identifier or '')[:200],
				 str(expires_on or '')[:10], str(notes or '')[:2000], time.time()))
		return self._asset(aid) or {}

	def _asset(self, aid: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM household_assets WHERE id = ?', (str(aid),)).fetchone()
		return dict(row) if row else None

	def assets(self, kind: str = '') -> list[dict]:
		sql = 'SELECT * FROM household_assets'
		params: list[str] = []
		if kind:
			sql += ' WHERE kind = ?'
			params.append(str(kind))
		sql += ' ORDER BY expires_on, created_at'
		with self._connect() as conn:
			return [dict(r) for r in conn.execute(sql, params).fetchall()]

	def summary(self) -> dict:
		return {'facts': self.facts(), 'members': self.members(), 'assets': self.assets()}
