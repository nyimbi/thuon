# capabilities/watch.py
"""Watch responsibilities: standing mandates checked on a cadence,
alerting only when the underlying source state changes.

The Duet/Dots lesson (docs/plans/proactive-agents-duet-dots-lessons.md):
give the system a *responsibility*, not a request. A watch pairs a
mandate (what should stay true) with KB sources; run_watch re-runs the
mandate's retrieval, hashes the resulting state, and alerts only on
change (first run sets the baseline). Discovery is read-only by
construction — the only writes are the watch's own run record and an
optional notification-bus alert.
"""

import hashlib

from core.capability_support import clamp, require_text, text_engine
from core.watches import WatchStore


def _gmail_subject_snippet(msg: dict) -> tuple[str, str]:
	subject = str(msg.get('subject') or '')
	snippet = str(msg.get('snippet') or '')
	payload = msg.get('payload') if isinstance(msg.get('payload'), dict) else {}
	for header in (payload.get('headers') or []):
		if isinstance(header, dict) and str(header.get('name') or '').lower() == 'subject':
			subject = subject or str(header.get('value') or '')
	return subject, snippet


def _default_mail_source(query: str, limit: int) -> list[dict]:
	"""Scoped Gmail ingress: only messages matching the watch's filter."""
	from capabilities.connectors import GoogleWorkspaceCap

	client = GoogleWorkspaceCap()
	out = client.gmail_list(query=query, max_results=limit)
	if not isinstance(out, dict) or out.get('status') != 'success':
		raise RuntimeError(f'gmail_list failed: {(out or {}).get("error") or out}')
	results = []
	for msg_id in out.get('message_ids') or []:
		entry = {'id': str(msg_id), 'subject': '', 'snippet': ''}
		try:
			got = client.gmail_get(str(msg_id))
			raw = (got or {}).get('message') if isinstance(got, dict) else None
			if isinstance(raw, dict):
				subject, snippet = _gmail_subject_snippet(raw)
				entry['subject'], entry['snippet'] = subject, snippet
		except Exception:
			pass  # id-only evidence still diffs correctly
		results.append(entry)
	return results


class WatchCap:
	def __init__(self, ai_engine=None, store: WatchStore | None = None, notes_store=None,
				 mail_source=None):
		self.ai_engine = ai_engine
		self._store = store or WatchStore()
		self._notes = notes_store  # lazy: AgentNotesStore created on first append
		self._mail_source = mail_source

	def create_watch(self, name: str = '', mandate: str = '', collection: str = '',
					 cadence_minutes: str = '60', alert_threshold: str = '',
					 prohibitions: str = '', source_kind: str = 'kb',
					 gmail_query: str = '') -> dict:
		"""Create a standing watch: KB sources, or scoped Gmail ingress
		(source_kind='gmail' with a gmail_query filter — the watch only
		ever sees mail matching that filter)."""
		require_text(name=name, mandate=mandate)
		cadence = int(clamp(cadence_minutes, 1, 10080, default=60))
		try:
			row = self._store.create(name, mandate, collection=collection,
									 cadence_minutes=cadence,
									 alert_threshold=alert_threshold,
									 prohibitions=prohibitions,
									 source_kind=source_kind,
									 gmail_query=gmail_query)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'watch': row}

	def list_watches(self) -> dict:
		watches = self._store.list_all()
		return {'status': 'success', 'count': len(watches), 'watches': watches}

	def _state_hash(self, results: list[dict]) -> str:
		h = hashlib.sha1()
		for r in results:
			h.update(str(r.get('source') or '').encode())
			h.update(str(r.get('text_sha') or '').encode())
			if not r.get('text_sha'):
				h.update(str(r.get('text') or '')[:500].encode())
		return h.hexdigest()[:16]

	def _summarize(self, watch: dict, results: list[dict]) -> str:
		if not results:
			return 'No matching sources found for this mandate.'
		excerpts = '\n\n'.join(f"[{i + 1}] {str(r.get('text') or '')[:400]}"
								for i, r in enumerate(results[:4]))
		if self.ai_engine is not None:
			prompt = (
				f"Watch mandate: {watch.get('mandate')}\n"
				f"Alert threshold: {watch.get('alert_threshold') or '(any material change)'}\n"
				f"Prohibitions: {watch.get('prohibitions') or '(none stated)'}\n\n"
				'Summarise in 2-4 sentences what in these sources is new or needs '
				f"attention under this mandate:\n\n{excerpts}")
			try:
				out = str(text_engine(self.ai_engine).generate_text(prompt) or '').strip()
				if out:
					return out
			except Exception:
				pass  # extractive fallback below
		return 'Top matching sources:\n\n' + excerpts[:1500]

	def run_watch(self, name: str = '') -> dict:
		"""Run one mandate check: retrieve, diff vs last state, alert on change."""
		require_text(name=name)
		watch = self._store.get_by_name(str(name))
		if not watch:
			return {'status': 'error', 'error': f'no such watch: {name}'}
		if str(watch.get('source_kind') or 'kb') == 'gmail':
			# Scoped ingress: only mail matching this watch's filter is
			# ever retrieved. A source failure returns an error and does
			# NOT advance the baseline (no record_run).
			try:
				fetch = self._mail_source or _default_mail_source
				raw = fetch(str(watch.get('gmail_query') or ''), 8) or []
			except Exception as exc:
				return {'status': 'error',
						'error': f'gmail source failed: {exc}'}
			results = []
			for item in raw:
				if not isinstance(item, dict):
					continue
				mid = str(item.get('id') or item.get('message_id') or '')
				if not mid:
					continue
				text = (str(item.get('snippet') or item.get('subject') or mid))[:500]
				results.append({'source': f'gmail:{mid}', 'text_sha': mid,
								'text': text})
		else:
			from capabilities.kb_query import KbQueryCap

			hits = KbQueryCap().search(query=str(watch['mandate']),
									   source=str(watch.get('collection') or ''), limit=8)
			results = hits.get('results') or []
		state_hash = self._state_hash(results)
		first_run = not str(watch.get('last_hash') or '')
		changed = (not first_run) and state_hash != str(watch.get('last_hash') or '')
		summary = self._summarize(watch, results) if (changed or first_run) else ''
		self._store.record_run(str(watch['name']), state_hash, summary)
		if first_run or changed:
			try:
				if self._notes is None:
					from core.agent_notes import AgentNotesStore

					self._notes = AgentNotesStore()
				self._notes.add(str(watch['name']),
								summary or f'baseline state {state_hash}', kind='run')
			except Exception:
				pass  # notes are a convenience record, never fatal to the run
		alert = bool(changed)
		if alert:
			try:
				from core.notification_bus import get_notification_bus

				get_notification_bus().publish(
					event='watch_alert',
					title=f"Watch changed: {watch['name']}",
					body=summary[:500],
					url='/notebook')
			except Exception:
				pass  # notification is best-effort; the run result carries the alert
		return {'status': 'success', 'watch': watch['name'], 'first_run': first_run,
				'changed': changed, 'alert': alert, 'sources': len(results),
				'summary': summary, 'state_hash': state_hash}

	def delete_watch(self, name: str = '') -> dict:
		require_text(name=name)
		if not self._store.delete(str(name)):
			return {'status': 'error', 'error': f'no such watch: {name}'}
		return {'status': 'success', 'deleted': str(name)}


CAPABILITIES: dict[str, dict] = {
	'watch': {'description': 'Standing watch responsibilities: a mandate over KB sources or a scoped '
	                'Gmail filter (source_kind=gmail + gmail_query — only matching mail is ever '
	                'retrieved) checked on demand/cadence, alerting only when source state changes '
	                '(diff vs last run). '
	                'Read-only discovery; alerts publish to the notification bus.',
	 'method': 'list_watches',
	 'params': [],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.watch',
	 'class': 'WatchCap',
	 'category': 'personal',
	 'builder': True,
	 'effects': 'read',
	 'method_effects': {'create_watch': 'write', 'run_watch': 'write', 'delete_watch': 'write'}},
}
