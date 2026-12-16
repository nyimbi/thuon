# capabilities/health.py
"""Health stack cap over core/health.py: medication schedule +
dose adherence, symptom diary + timeline, appointment prep packs,
workout and meal logging, weekly coach summary. Local-first:
health data stays in the local store unless the user exports it.
"""

from core.capability_support import clamp, require_text
from core.health import HealthStore


class HealthCap:
	def __init__(self, store: HealthStore | None = None, labs_store=None,
				 screening_store=None):
		self._store = store or HealthStore()
		self._labs_store = labs_store
		self._screening_store = screening_store

	def _labs(self):
		if self._labs_store is not None:
			return self._labs_store
		from core.lab_trends import LabTrendsStore

		return LabTrendsStore()

	def _screenings(self):
		if self._screening_store is not None:
			return self._screening_store
		from core.screening_radar import ScreeningRadarStore

		return ScreeningRadarStore()

	def _lab_flags(self) -> list[dict]:
		try:
			return self._labs().out_of_range()
		except Exception:
			return []

	def _due_screenings(self) -> list[dict]:
		try:
			r = self._screenings().radar(days=30)
			return list(r.get('overdue') or []) + list(r.get('due_soon') or [])
		except Exception:
			return []

	def health_summary(self) -> dict:
		due = self._store.due_today()
		remaining = sum(int(d.get('remaining_today') or 0) for d in due)
		adherence = self._store.adherence(days=7)
		symptoms = self._store.symptoms_since(days=7)
		workouts = self._store.workouts_since(days=7)
		upcoming = self._store.appointments(upcoming_only=True, limit=3)
		return {'status': 'success',
				'doses_due_today': remaining,
				'medications_due': [d for d in due if d.get('remaining_today')],
				'adherence_7d': adherence,
				'symptoms_7d': {'count': len(symptoms),
								'avg_severity': round(sum(int(s['severity']) for s in symptoms) / len(symptoms), 2) if symptoms else None},
				'workout_minutes_7d': workouts['total_minutes'],
				'next_appointments': upcoming}

	# -- medications ----------------------------------------------------------

	def add_medication(self, name: str = '', dosage: str = '', times: str = '08:00',
					   prescriber: str = '', refill_date: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_medication(name, dosage=dosage, times=times,
											 prescriber=prescriber, refill_date=refill_date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'medication': row}

	def list_medications(self) -> dict:
		meds = self._store.medications(active_only=True)
		return {'status': 'success', 'count': len(meds), 'medications': meds}

	def log_dose(self, medication: str = '', taken: str = 'true', at: str = '') -> dict:
		require_text(medication=medication)
		try:
			row = self._store.log_dose(medication, taken=str(taken).lower() in ('true', '1', 'yes'), at=at)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'dose': row}

	def adherence(self, days: str = '7') -> dict:
		window = int(clamp(days, 1, 90, default=7))
		return {'status': 'success', **self._store.adherence(days=window)}

	# -- symptoms ---------------------------------------------------------------

	def log_symptom(self, text: str = '', severity: str = '3', tags: str = '') -> dict:
		require_text(text=text)
		try:
			row = self._store.log_symptom(text, severity=int(severity), tags=tags)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entry': row}

	def symptom_timeline(self, days: str = '30') -> dict:
		window = int(clamp(days, 1, 365, default=30))
		entries = self._store.symptoms_since(days=window)
		by_tag: dict[str, int] = {}
		for e in entries:
			for tag in str(e.get('tags') or '').split(','):
				tag = tag.strip()
				if tag:
					by_tag[tag] = by_tag.get(tag, 0) + 1
		return {'status': 'success', 'days': window, 'count': len(entries),
				'entries': entries, 'by_tag': by_tag,
				'avg_severity': round(sum(int(e['severity']) for e in entries) / len(entries), 2) if entries else None}

	# -- appointments -------------------------------------------------------------

	def add_appointment(self, title: str = '', when: str = '', provider: str = '', questions: str = '') -> dict:
		require_text(title=title, when=when)
		try:
			row = self._store.add_appointment(title, when, provider=provider, questions=questions)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'appointment': row}

	def appointment_prep(self, id: str = '') -> dict:
		"""Prep pack for the next (or given) appointment: meds, recent
		symptoms, workouts and the questions list as markdown."""
		appts = self._store.appointments(upcoming_only=True, limit=10)
		appt = self._store.get_appointment(id) if str(id or '').strip() else (appts[0] if appts else None)
		if not appt:
			return {'status': 'error', 'error': 'no upcoming appointment (add one first)'}
		meds = self._store.medications(active_only=True)
		symptoms = self._store.symptoms_since(days=30)
		lines = [f"# Appointment prep — {appt['title']}", '',
				 f"When: {appt['when_iso']}" + (f" · {appt['provider']}" if appt.get('provider') else ''), '',
				 '## Medications']
		for m in meds:
			lines.append(f"- {m['name']} {m.get('dosage') or ''} at {m.get('times') or ''}")
		if not meds:
			lines.append('- (none recorded)')
		lines += ['', '## Symptoms (30d)']
		for s in symptoms[:15]:
			lines.append(f"- {s['logged_at']}: {s['text']} (severity {s['severity']})")
		if not symptoms:
			lines.append('- (none logged)')
		lab_flags = self._lab_flags()
		lines += ['', '## Lab flags (out of recorded range)']
		for t in lab_flags[:10]:
			lines.append(f"- {t['test_name']}: {t['latest_value']} "
						 f"{t.get('unit') or ''} ({t['latest_flag']}, "
						 f"{t['latest_date']}) — {t.get('person') or ''}")
		if not lab_flags:
			lines.append('- (none out of range)')
		due_screenings = self._due_screenings()
		lines += ['', '## Due screenings (overdue / next 30d)']
		for s in due_screenings[:10]:
			lines.append(f"- {s.get('person')}: {s.get('name')} "
						 f"due {s.get('next_due') or 'unknown'}")
		if not due_screenings:
			lines.append('- (none due)')
		if appt.get('questions'):
			lines += ['', '## Questions', str(appt['questions'])]
		return {'status': 'success', 'appointment': appt,
				'lab_flags': lab_flags, 'due_screenings': due_screenings,
				'markdown': '\n'.join(lines) + '\n'}

	# -- workouts & meals -----------------------------------------------------------

	def log_workout(self, name: str = '', minutes: str = '30', kind: str = '', date: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.log_workout(name, float(minutes or 0), kind=kind, workout_date=date)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'workout': row}

	def log_meal(self, text: str = '', calories: str = '', photo_path: str = '', date: str = '') -> dict:
		body = str(text or '')
		if not body.strip() and str(photo_path or '').strip():
			from core.image_index import ocr_image

			body = ocr_image(str(photo_path)) or ''
			if not body.strip():
				return {'status': 'error', 'error': 'no text could be read from the photo (tesseract installed?)'}
		require_text(text=body)
		try:
			cal = int(float(calories)) if str(calories or '').strip() else None
		except (ValueError, TypeError):
			cal = None
		row = self._store.log_meal(body, calories=cal, photo_path=photo_path, meal_date=date)
		return {'status': 'success', 'meal': row}

	def weekly_coach(self, days: str = '7') -> dict:
		"""Deterministic coaching summary: adherence, activity vs a
		150-minute target, symptom trend week-over-week."""
		window = int(clamp(days, 1, 90, default=7))
		adherence = self._store.adherence(days=window)
		workouts = self._store.workouts_since(days=window)
		symptoms = self._store.symptoms_since(days=window)
		prev = self._store.symptoms_since(days=window * 2)
		prev_only = [s for s in prev if s not in symptoms]
		avg_now = sum(int(s['severity']) for s in symptoms) / len(symptoms) if symptoms else 0.0
		avg_prev = sum(int(s['severity']) for s in prev_only) / len(prev_only) if prev_only else 0.0
		suggestions: list[str] = []
		if adherence.get('pct') is not None and adherence['pct'] < 80:
			suggestions.append('Medication adherence is below 80% — anchor doses to a daily routine cue.')
		if workouts['total_minutes'] < 150:
			suggestions.append(f"Activity is {workouts['total_minutes']:.0f} min — build toward ~150 min/week.")
		if symptoms and avg_now > avg_prev + 0.5:
			suggestions.append('Symptom severity is trending up week-over-week — consider noting triggers or raising it at your next appointment.')
		lab_flags = self._lab_flags()
		for t in lab_flags[:3]:
			suggestions.append(
				f"Lab {t['test_name']} out of range: {t['latest_value']} "
				f"{t.get('unit') or ''} ({t['latest_flag']}, {t['latest_date']}) — "
				'worth raising at your next appointment.')
		due_screenings = self._due_screenings()
		overdue_screenings = [s for s in due_screenings
							  if (s.get('days_until') or 0) < 0]
		if overdue_screenings:
			names = ', '.join(str(s.get('name') or '') for s in overdue_screenings[:3])
			suggestions.append(
				f"{len(overdue_screenings)} screening(s) overdue ({names}) — book before your next appointment.")
		if not suggestions:
			suggestions.append('On track — keep the routine going.')
		summary = self.health_summary()
		return {'status': 'success', 'days': window, 'adherence': adherence,
				'workout_minutes': workouts['total_minutes'], 'by_kind': workouts['by_kind'],
				'symptom_avg_severity': round(avg_now, 2), 'prev_avg_severity': round(avg_prev, 2),
				'lab_flags': lab_flags, 'due_screenings': due_screenings,
				'suggestions': suggestions, 'summary': summary}


CAPABILITIES: dict[str, dict] = {
	'health': {
		'description': 'Health stack: medication schedule + dose adherence, symptom diary/timeline, appointment prep packs (incl. lab flags + due screenings), workout and meal logging, weekly coach summary. Local-first.',
		'method': 'health_summary',
		'params': [],
		'deps': [],
		'module': 'capabilities.health',
		'class': 'HealthCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_medication': 'write', 'log_dose': 'write', 'log_symptom': 'write',
						   'add_appointment': 'write', 'log_workout': 'write', 'log_meal': 'write'},
	},
}
