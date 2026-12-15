# interfaces/route_modules/common.py
"""Shared helpers for route modules."""

from flask import request

from core.capability_support import CapabilityInputError


def arg_int(name: str, default: int) -> int:
	raw = request.args.get(name)
	if raw is None or raw == '':
		return default
	try:
		return int(raw)
	except (TypeError, ValueError):
		raise CapabilityInputError(f'{name} must be an integer') from None
