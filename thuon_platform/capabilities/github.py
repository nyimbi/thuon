# capabilities/github.py
"""GitHub cap: notifications, issues, PRs and Actions runs via the
REST API. Token from THUON_GITHUB_TOKEN env only (never stored,
never echoed); all traffic pinned to api.github.com."""

import os
import re

import requests

from typing import Any

from core.capability_support import clamp

_API = 'https://api.github.com'
_REPO_RE = re.compile(r'^[\w.-]+/[\w.-]+$')


def _get(path: str, params: dict | None = None) -> tuple[int, Any]:
	headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'Thuon/1.0'}
	token = str(os.environ.get('THUON_GITHUB_TOKEN') or '').strip()
	if token:
		headers['Authorization'] = f'Bearer {token}'
	try:
		resp = requests.get(f'{_API}{path}', params=params or {}, headers=headers, timeout=20)
	except Exception as exc:
		return 0, {'message': f'{type(exc).__name__}: {str(exc)[:200]}'}
	try:
		data = resp.json()
	except Exception:
		data = {'message': resp.text[:300]}
	return resp.status_code, data


def _err(code: int, data: object) -> dict:
	msg = data.get('message') if isinstance(data, dict) else str(data)[:200]
	return {'status': 'error', 'http_status': code, 'error': str(msg or f'GitHub API {code}')}


def _slim(item: dict) -> dict:
	return {'title': item.get('title') or item.get('name') or '',
			'html_url': item.get('html_url') or '',
			'state': item.get('state') or '',
			'updated_at': item.get('updated_at') or item.get('created_at') or '',
			'number': item.get('number')}


class GitHubCap:
	def _repo(self, repo: str) -> str | None:
		repo = str(repo or '').strip()
		if not _REPO_RE.match(repo):
			return None
		if any(part in ('.', '..') for part in repo.split('/')):
			return None  # endpoint-confusion via dot segments
		return repo

	def notifications(self, limit: str = '20') -> dict:
		lim = int(clamp(limit, 1, 100, default=20))
		code, data = _get('/notifications', {'per_page': lim, 'all': 'false'})
		if code != 200:
			return _err(code, data)
		items = [_slim(x.get('subject') or {}) | {'reason': x.get('reason'),
												  'repository': ((x.get('repository') or {}).get('full_name') or '')}
				 for x in (data or []) if isinstance(x, dict)]
		return {'status': 'success', 'count': len(items), 'notifications': items}

	def list_issues(self, repo: str = '', state: str = 'open', limit: str = '20') -> dict:
		lim = int(clamp(limit, 1, 100, default=20))
		valid_repo = self._repo(repo)
		if repo and not valid_repo:
			return {'status': 'error', 'error': 'repo must be owner/name'}
		path = f'/repos/{valid_repo}/issues' if valid_repo else '/user/issues'
		params = {'state': str(state or 'open'), 'per_page': lim}
		if not valid_repo:
			params['filter'] = 'assigned'
		code, data = _get(path, params)
		if code != 200:
			return _err(code, data)
		items = [_slim(x) for x in (data or []) if isinstance(x, dict)]
		return {'status': 'success', 'count': len(items), 'issues': items}

	def list_prs(self, repo: str = '', state: str = 'open', limit: str = '20') -> dict:
		lim = int(clamp(limit, 1, 100, default=20))
		valid_repo = self._repo(repo)
		if not valid_repo:
			return {'status': 'error', 'error': 'repo (owner/name) is required for PR listing'}
		code, data = _get(f'/repos/{valid_repo}/pulls',
						  {'state': str(state or 'open'), 'per_page': lim})
		if code != 200:
			return _err(code, data)
		items = [_slim(x) for x in (data or []) if isinstance(x, dict)]
		return {'status': 'success', 'count': len(items), 'pull_requests': items}

	def workflow_runs(self, repo: str = '', limit: str = '10') -> dict:
		lim = int(clamp(limit, 1, 100, default=10))
		valid_repo = self._repo(repo)
		if not valid_repo:
			return {'status': 'error', 'error': 'repo (owner/name) is required'}
		code, data = _get(f'/repos/{valid_repo}/actions/runs', {'per_page': lim})
		if code != 200:
			return _err(code, data)
		runs = [{
			'name': r.get('name'), 'status': r.get('status'), 'conclusion': r.get('conclusion'),
			'html_url': r.get('html_url'), 'created_at': r.get('created_at'),
			'head_branch': r.get('head_branch')} for r in ((data or {}).get('workflow_runs') or [])
			if isinstance(r, dict)]
		return {'status': 'success', 'count': len(runs), 'workflow_runs': runs}

	def activity_digest(self, limit: str = '20') -> dict:
		"""Inbox-shaped digest: notifications + assigned issues + PRs
		needing review (best-effort per leg; failures listed, not hidden)."""
		lim = int(clamp(limit, 1, 50, default=20))
		legs: dict[str, object] = {}
		errors: list[dict] = []
		for name, fn in (('notifications', lambda: self.notifications(limit=str(lim))),
						 ('assigned_issues', lambda: self.list_issues(limit=str(lim))),
						 ('review_requests', lambda: self._review_requests(lim))):
			out = fn()
			if out.get('status') == 'success':
				legs[name] = out.get('notifications') or out.get('issues') or out.get('pull_requests') or out
			else:
				errors.append({'leg': name, 'error': out.get('error')})
		return {'status': 'success', 'legs': legs, 'errors': errors,
				'total_items': sum(len(v) for v in legs.values() if isinstance(v, list))}

	def _review_requests(self, limit: int) -> dict:
		code, data = _get('/search/issues', {'q': 'is:pr is:open review-requested:@me',
											 'per_page': int(limit)})
		if code != 200:
			return _err(code, data)
		items = [_slim(x) for x in ((data or {}).get('items') or []) if isinstance(x, dict)]
		return {'status': 'success', 'count': len(items), 'pull_requests': items}


CAPABILITIES: dict[str, dict] = {
	'github': {
		'description': 'GitHub via REST (env token THUON_GITHUB_TOKEN only): notifications, issues, pull requests, Actions workflow runs, and an activity digest for inbox triage.',
		'method': 'activity_digest',
		'params': [
			{'name': 'limit', 'type': 'str', 'required': False, 'default': '20'},
		],
		'deps': [],
		'module': 'capabilities.github',
		'class': 'GitHubCap',
		'category': 'data',
		'builder': True,
		'effects': 'read',
	},
}
