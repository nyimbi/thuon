# capabilities/service_manager.py
"""
Manage systemd services on remote hosts.  All mutating operations default
to dry_run=True — pass dry_run=False explicitly to actually execute.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from core.capability_support import CapabilityInputError, clamp, valid_unit_name
from core.fleet_inventory import get_fleet_inventory
from core.ssh_executor import run_on_fleet

logger = logging.getLogger('thuon.service_manager')

_ALLOWED_ACTIONS = {'start', 'stop', 'restart', 'reload', 'enable', 'disable',
					'status', 'is-active', 'is-enabled', 'journal'}

_READ_ONLY_ACTIONS = {'status', 'is-active', 'is-enabled', 'journal'}


class ServiceManager:
	def __init__(self) -> None:
		pass

	def manage(
		self,
		action: str,
		service: str,
		host: str | list[str] | None = None,
		dry_run: bool = True,
		journal_lines: int = 50,
	) -> dict[str, Any]:
		"""
		Run a systemctl action on *service* on the specified host(s).

		Args:
			action:       One of: start stop restart reload enable disable
			              status is-active is-enabled journal
			service:      systemd unit name (e.g. 'caddy', 'postgresql')
			host:         hostname, IP, role:X, tag:X, or list; None → all
			dry_run:      If True (default), return the command without running it
			journal_lines: Lines of journal output to fetch for 'journal' action

		Returns:
			{action, service, dry_run, results: [CommandResult.dict()]}
		"""
		action = action.lower().strip()
		if action not in _ALLOWED_ACTIONS:
			return {
				'error': f'Invalid action {action!r}. Allowed: {sorted(_ALLOWED_ACTIONS)}',
				'action': action, 'service': service,
			}

		try:
			service = valid_unit_name(service)
		except CapabilityInputError as exc:
			return {
				'error': str(exc),
				'action': action, 'service': service,
			}
		journal_lines = int(clamp(journal_lines, 1, 1000, default=50))

		is_read_only = action in _READ_ONLY_ACTIONS

		if action == 'journal':
			cmd = f'journalctl -u {service} -n {journal_lines} --no-pager 2>/dev/null'
		else:
			cmd = f'systemctl {action} {service} --no-pager 2>/dev/null'

		if dry_run and not is_read_only:
			inventory = get_fleet_inventory()
			servers = inventory.resolve(host)
			return {
				'action':    action,
				'service':   service,
				'dry_run':   True,
				'planned_command': cmd,
				'target_hosts': [s.hostname for s in servers],
				'results':   [],
			}

		inventory = get_fleet_inventory()
		servers = inventory.resolve(host)
		if not servers:
			return {'error': f'No servers matched: {host!r}', 'results': []}

		raw_results = run_on_fleet(servers, cmd, timeout=30)
		results = [r.model_dump() for r in raw_results]

		return {
			'action':  action,
			'service': service,
			'dry_run': False,
			'results': results,
			'success_count': sum(1 for r in raw_results if r.success),
			'fail_count':    sum(1 for r in raw_results if not r.success),
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'service_manager': {'description': 'Start, stop, restart, reload, enable, or disable systemd services on remote '
	                'hosts. Defaults to dry_run=True.',
	 'method': 'manage',
	 'params': [{'name': 'action',
	             'type': 'str',
	             'required': True,
	             'description': 'start|stop|restart|reload|enable|disable|status|journal'},
	            {'name': 'service',
	             'type': 'str',
	             'required': True,
	             'description': 'systemd unit name'},
	            {'name': 'host', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'dry_run', 'type': 'bool', 'required': False, 'default': True},
	            {'name': 'journal_lines', 'type': 'int', 'required': False, 'default': 50}],
	 'deps': [],
	 'module': 'capabilities.service_manager',
	 'class': 'ServiceManager',
	 'model_tier': 'fast',
	 'category': 'sysadmin',
	 'builder': False,
	 'effects': 'irreversible'},
}
