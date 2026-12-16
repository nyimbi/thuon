# core/scheduler.py
"""Built-in periodic jobs, executed by core.job_scheduler's JobRunner.

Consolidation (architecture step 4): this module used to run its
own `schedule`-lib thread; built-ins are now ordinary persisted
schedules (kind='builtin') in the one JobStore, dispatched by the
one JobRunner. Job functions publish via notification_bus.
Call start() once from create_app(); idempotent.
Background scheduler using the `schedule` library + a daemon thread.
Registers all periodic Thuon jobs. Call start() once from create_app().
"""

from __future__ import annotations
import logging
import threading


from core.settings_manager import get_settings

log = logging.getLogger(__name__)

_started = False
_start_lock = threading.Lock()


def _run_job(name: str, fn) -> None:
	try:
		fn()
	except Exception as exc:
		log.error('Scheduler job %s failed: %s', name, exc)


def _job_rfp_discovery() -> None:
	from core.notification_bus import get_notification_bus
	bus = get_notification_bus()
	bus.publish(
		event='rfp_discovery_started',
		title='RFP Discovery Running',
		body='Scanning configured portals for new RFPs.',
		url='/rfps',
	)
	log.info('rfp_discovery job ran')


def _job_task_reminders() -> None:
	from core.notification_bus import get_notification_bus
	from core.task_store import get_task_store

	store = get_task_store()
	stats = store.stats()
	due_today = 0
	overdue = int(stats.get('overdue') or 0)
	try:
		from datetime import date

		today = date.today().isoformat()
		for task in store.all(include_completed=False):
			if str(task.get('due_date') or '')[:10] == today:
				due_today += 1
	except Exception:
		pass
	if overdue or due_today:
		get_notification_bus().publish(
			event='tasks_due',
			title=f'Tasks due: {due_today} today, {overdue} overdue',
			body='Open Tasks to triage today\'s board.',
			url='/tasks',
		)
	log.info('task_reminders job ran (today=%s overdue=%s)', due_today, overdue)


def _job_calendar_alerts() -> None:
	from core.calendar_store import get_calendar_store
	from core.notification_bus import get_notification_bus

	store = get_calendar_store()
	alerts = store.due_alerts()
	bus = get_notification_bus()
	for alert in alerts:
		bus.publish(
			event='calendar_alert',
			title=alert.get('title') or 'Calendar alert',
			body=f"In {alert.get('_days_until')} day(s) ({alert.get('date')})",
			url='/calendar',
		)
		store.mark_alerted(alert['id'], int(alert.get('_threshold') or 0),
		                   occ_date=alert.get('date') if alert.get('recurrence') else None)
	if alerts:
		log.info('calendar_alerts fired %s alert(s)', len(alerts))


def _job_blog_suggestions() -> None:
	from core.notification_bus import get_notification_bus
	bus = get_notification_bus()
	bus.publish(
		event='blog_ready',
		title='Weekly Blog Topics Ready',
		body='New blog topic suggestions are available.',
		url='/content/blog',
	)
	log.info('blog_suggestions job ran')


def _job_social_daily() -> None:
	from core.notification_bus import get_notification_bus
	from core.obsidian_bridge import get_obsidian_bridge
	bus = get_notification_bus()
	bridge = get_obsidian_bridge()
	ideas = bridge.read_ideas() if bridge.enabled else []
	# Also collect in-app ideas
	from core.bundle import writable_data_dir as _wdd
	ideas_dir = _wdd() / 'ideas'
	if ideas_dir.is_dir():
		for f in ideas_dir.glob('*.md'):
			try:
				text = f.read_text(encoding='utf-8').strip()
				if text:
					ideas.append(text)
			except Exception:
				pass
	if ideas:
		bus.publish(
			event='social_ready',
			title=f'Social Posts Ready ({len(ideas)} ideas)',
			body='Daily social media post suggestions are available.',
			url='/content/social',
		)
	log.info('social_daily job ran, %d ideas', len(ideas))


def _job_website_refresh() -> None:
	from core.notification_bus import get_notification_bus
	bus = get_notification_bus()
	bus.publish(
		event='website_ready',
		title='Website Refresh Available',
		body='Weekly website content refresh is ready to review.',
		url='/content/website',
	)
	log.info('website_refresh job ran')


def _job_proactive_scan() -> None:
	from capabilities.proactive_scan import ProactiveScanCap
	from core.notification_bus import get_notification_bus

	out = ProactiveScanCap().run_scan()
	count = int(out.get('findings_count') or 0)
	if count:
		get_notification_bus().publish(
			event='proactive_scan_findings',
			title=f'Proactive scan: {count} finding(s)',
			body='; '.join(str(f.get('message') or '')[:120]
						   for f in (out.get('findings') or [])[:3]),
			url='/capability/proactive_scan',
		)
	log.info('proactive_scan job ran (%d findings)', count)


def _job_bill_reminders() -> None:
	from core.bill_calendar import BillCalendarStore

	out = BillCalendarStore().sync_reminder_deadlines(days=7)
	log.info('bill_reminders job ran (%d created, %d skipped)',
			 int(out.get('created') or 0),
			 int(out.get('skipped_duplicates') or 0))


def _job_email_outbox_flush() -> None:
	from core.email_outbox import flush_outbox

	out = flush_outbox()
	if out.get('sent') or out.get('failed'):
		log.info('email_outbox_flush job ran (%d sent, %d failed, %d retried)',
				 int(out.get('sent') or 0), int(out.get('failed') or 0),
				 int(out.get('retried') or 0))


def _due_watches(watches: list[dict], now: float) -> list[dict]:
	"""Watches whose cadence has elapsed (or that never ran)."""
	due = []
	for w in watches or []:
		anchor = float(w.get('last_run_at') or w.get('created_at') or 0)
		cadence_s = int(w.get('cadence_minutes') or 60) * 60
		if not anchor or now - anchor >= cadence_s:
			due.append(w)
	return due


def _job_watch_checks() -> None:
	import time as _time

	from capabilities.watch import WatchCap
	from core.watches import WatchStore

	cap = WatchCap()
	ran = alerted = 0
	for watch in _due_watches(WatchStore().list_all(), _time.time()):
		try:
			out = cap.run_watch(name=str(watch.get('name') or ''))
		except Exception as exc:
			log.error('watch check %s failed: %s', watch.get('name'), exc)
			continue
		if out.get('status') == 'success':
			ran += 1
			alerted += 1 if out.get('alert') else 0
	log.info('watch_checks job ran (%d due, %d alerts)', ran, alerted)


def _job_kb_reload() -> None:
	from core.company_profile import get_company_profile
	get_company_profile().reload()
	log.info('company KB reloaded')

_BUILTIN_JOBS = {
	'rfp_discovery': _job_rfp_discovery,
	'kb_reload': _job_kb_reload,
	'social_daily': _job_social_daily,
	'task_reminders': _job_task_reminders,
	'calendar_alerts': _job_calendar_alerts,
	'blog_suggestions': _job_blog_suggestions,
	'website_refresh': _job_website_refresh,
	'proactive_scan': _job_proactive_scan,
	'bill_reminders': _job_bill_reminders,
	'watch_checks': _job_watch_checks,
	'email_outbox_flush': _job_email_outbox_flush,
}


def run_builtin(name: str) -> dict:
	"""Dispatch one built-in job by schedule-row target name."""
	fn = _BUILTIN_JOBS.get(str(name or ''))
	if fn is None:
		return {'status': 'error', 'error': f'unknown builtin job {name!r}'}
	_run_job(str(name), fn)
	return {'status': 'success', 'job': str(name)}


def _builtin_specs(settings) -> list[tuple[str, str]]:
	try:
		interval_h = max(1, int(settings.get_setting('scheduler.rfp_discovery_interval_hours', 6)))
	except (TypeError, ValueError):
		interval_h = 6
	blog_day = str(settings.get_setting('scheduler.blog_suggestions_day', 'monday') or 'monday').lower()[:3]
	try:
		social_h = int(settings.get_setting('scheduler.social_daily_hour', 8))
	except (TypeError, ValueError):
		social_h = 8
	website_day = str(settings.get_setting('scheduler.website_refresh_day', 'sunday') or 'sunday').lower()[:3]
	days = {'mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'}
	return [
		('rfp_discovery', f'every:{interval_h}h'),
		('kb_reload', 'every:1h'),
		('social_daily', f'daily:{social_h % 24:02d}:00'),
		('task_reminders', 'daily:08:00'),
		('calendar_alerts', 'every:1h'),
		('blog_suggestions', f"weekly:{blog_day if blog_day in days else 'mon'}:09:00"),
		('website_refresh', f"weekly:{website_day if website_day in days else 'sun'}:09:00"),
		('proactive_scan', 'daily:07:00'),
		('bill_reminders', 'daily:07:30'),
		('watch_checks', 'every:1h'),
		('email_outbox_flush', 'every:5m'),
	]


def start(app=None, store=None) -> None:
	"""Ensure built-in schedule rows exist and the JobRunner is running.
	Idempotent; does not latch when disabled by config (re-enabling at
	runtime allows a later start() to take effect)."""
	global _started
	with _start_lock:
		if _started and store is None:
			return
		settings = get_settings()
		if not settings.get_setting('scheduler.enabled', True):
			log.info('Scheduler disabled by config.')
			return
		_started = True
	if store is None:
		from core.job_scheduler import get_job_store

		store = get_job_store()
	existing = {(str(j.get('kind')), str(j.get('target')))
				for j in store.list() if str(j.get('kind')) == 'builtin'}
	for name, spec in _builtin_specs(settings):
		if ('builtin', name) in existing:
			continue
		store.create('', name, 'builtin', name, {}, spec)
	from core.job_scheduler import get_job_runner

	get_job_runner().start()
	log.info('Thuon built-in schedules ensured (%d jobs).', len(_BUILTIN_JOBS))
