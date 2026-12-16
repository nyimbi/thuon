# core/okr_forecast.py
"""OKR/milestone completion forecasting (deterministic, pace-based).

Pure functions shared by project_task_manager.forecast_milestones
and strategic_planning.forecast_objectives. Forecast = compare
actual progress fraction against the linear expected fraction for
the elapsed window, project a completion date from observed pace,
and map the progress/expected ratio to a probability band. No LLM,
no store — callers supply current values explicitly.
"""

from __future__ import annotations

import datetime as _dt


def _day(value: str, field: str) -> _dt.date:
	try:
		return _dt.date.fromisoformat(str(value or '').strip()[:10])
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


def _num(value: str, field: str) -> float:
	try:
		return float(value)
	except (TypeError, ValueError):
		raise ValueError(f'{field} must be a number: {value!r}') from None


def forecast_item(name: str, start_value: float, current_value: float,
				  target_value: float, start_date: _dt.date,
				  due_date: _dt.date,
				  today: _dt.date | None = None) -> dict:
	today = today or _dt.date.today()
	span = float(target_value) - float(start_value)
	row: dict = {'name': str(name)[:300], 'start_value': start_value,
				 'current_value': current_value, 'target_value': target_value,
				 'start_date': start_date.isoformat(),
				 'due_date': due_date.isoformat()}
	if span == 0:
		row.update({'status': 'unknown', 'progress_pct': None,
					'expected_pct': None, 'lag_pct': None,
					'projected_date': None, 'probability': None,
					'note': 'start equals target — no measurable span'})
		return row
	progress = (float(current_value) - float(start_value)) / span
	total_days = max(1, (due_date - start_date).days)
	elapsed_days = (today - start_date).days
	expected = min(1.0, max(0.0, elapsed_days / total_days))
	lag = expected - progress
	row.update({'progress_pct': round(progress * 100, 1),
				'expected_pct': round(expected * 100, 1),
				'lag_pct': round(lag * 100, 1)})
	if progress >= 1.0:
		row.update({'status': 'completed', 'probability': 1.0,
					'projected_date': today.isoformat()})
		return row
	if today < start_date:
		row.update({'status': 'not_started', 'probability': None,
					'projected_date': None})
		return row
	if today > due_date:
		row.update({'status': 'missed', 'probability': 0.0,
					'projected_date': None})
		return row
	if lag <= -0.05:
		status = 'ahead'
	elif lag <= 0.05:
		status = 'on_track'
	elif lag <= 0.20:
		status = 'at_risk'
	else:
		status = 'behind'
	ratio = (progress / expected) if expected > 0 else 1.0
	if ratio >= 1.0:
		prob = 0.9
	elif ratio >= 0.8:
		prob = 0.75
	elif ratio >= 0.5:
		prob = 0.5
	elif ratio >= 0.25:
		prob = 0.3
	else:
		prob = 0.15
	projected = None
	if elapsed_days > 0 and progress > 0:
		pace_per_day = progress / elapsed_days  # fraction per day
		if pace_per_day > 0:
			days_left = max(0, round((1.0 - progress) / pace_per_day))
			projected = (today + _dt.timedelta(days=days_left)).isoformat()
	row.update({'status': status, 'probability': prob,
				'projected_date': projected})
	return row


def forecast_items(items: list[dict],
				   today: _dt.date | None = None) -> dict:
	today = today or _dt.date.today()
	rows = [forecast_item(
		str(it.get('name') or ''), float(it.get('start_value') or 0),
		float(it.get('current_value') or 0), float(it.get('target_value') or 0),
		it['start_date'], it['due_date'], today) for it in items]
	by_status: dict[str, int] = {}
	for r in rows:
		by_status[r['status']] = by_status.get(r['status'], 0) + 1
	return {'today': today.isoformat(), 'count': len(rows),
			'by_status': by_status, 'items': rows}


def parse_milestones(text: str) -> list[dict]:
	"""Parse 'Name|start|due|pct_complete;…' into forecast items."""
	out = []
	for part in str(text or '').split(';'):
		part = part.strip()
		if not part:
			continue
		bits = [b.strip() for b in part.split('|')]
		if len(bits) < 4:
			raise ValueError(
				'milestone spec wants Name|start|due|pct_complete: ' + repr(part))
		name = bits[0]
		if not name:
			raise ValueError('milestone name must be non-empty')
		pct = _num(bits[3], 'pct_complete')
		out.append({'name': name, 'start_value': 0.0,
					'current_value': max(0.0, min(100.0, pct)),
					'target_value': 100.0,
					'start_date': _day(bits[1], 'start_date'),
					'due_date': _day(bits[2], 'due_date')})
	return out


def parse_objectives(text: str) -> list[dict]:
	"""Parse 'Name|start|current|target|start_date|due;…' (KPI values)."""
	out = []
	for part in str(text or '').split(';'):
		part = part.strip()
		if not part:
			continue
		bits = [b.strip() for b in part.split('|')]
		if len(bits) < 6:
			raise ValueError(
				'objective spec wants Name|start|current|target|start|due: '
				+ repr(part))
		if not bits[0]:
			raise ValueError('objective name must be non-empty')
		out.append({'name': bits[0],
					'start_value': _num(bits[1], 'start_value'),
					'current_value': _num(bits[2], 'current_value'),
					'target_value': _num(bits[3], 'target_value'),
					'start_date': _day(bits[4], 'start_date'),
					'due_date': _day(bits[5], 'due_date')})
	return out
