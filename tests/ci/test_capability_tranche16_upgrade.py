# tests/ci/test_capability_tranche16_upgrade.py
"""Tranche-16 upgrades: sysadmin wrapper injection guards and failure reporting."""

import pytest

from core.capability_support import CapabilityInputError, valid_db_name, valid_remote_path, valid_unit_name, valid_git_ref, valid_rsync_target
from capabilities.backup_operator import BackupOperator
from capabilities.postgres_operator import PostgresOperator
from capabilities.deployment_runner import DeploymentRunner
from capabilities.fleet_health_monitor import FleetHealthMonitor
from capabilities.firewall_manager import FirewallManager
from capabilities.incident_analyst import IncidentAnalyst
from capabilities.linux_admin_assistant import LinuxAdminAssistant, _command_is_safe
from capabilities.openbao_operator import OpenBaoOperator, _valid_vault_addr
from capabilities.security_auditor import SecurityAuditor


class _AI:
	def __init__(self, response: str = 'analysis'):
		self.response = response

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.response


class _BrokenAI:
	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		raise RuntimeError('llm down')


class _Srv:
	hostname = 'db-1'
	ip = '10.0.0.5'


class _Inventory:
	def __init__(self, servers):
		self.servers = servers

	def resolve(self, host):
		return self.servers

	def all(self):
		return self.servers


# ── shared validators ───────────────────────────────────────────────────

class TestValidators:
	def test_unit_names(self):
		assert valid_unit_name('caddy.service') == 'caddy.service'
		assert valid_unit_name('user@1000') == 'user@1000'
		for bad in ('caddy; rm -rf /', 'a b', '$(id)', '', 'x' * 129):
			with pytest.raises(CapabilityInputError):
				valid_unit_name(bad)

	def test_db_names(self):
		assert valid_db_name('thuon_db') == 'thuon_db'
		for bad in ("db' OR '1'='1", 'db;DROP', 'db name', '9lives'):
			with pytest.raises(CapabilityInputError):
				valid_db_name(bad)

	def test_remote_paths(self):
		assert valid_remote_path('/var/backups/postgres') == '/var/backups/postgres'
		for bad in ('relative/path', '/var/../etc/passwd', '/var/log/x;id', ''):
			with pytest.raises(CapabilityInputError):
				valid_remote_path(bad)

	def test_git_refs_and_rsync(self):
		assert valid_git_ref('release/1.2') == 'release/1.2'
		for bad in ('--upload-pack=touch pwned', 'a..b', ''):
			with pytest.raises(CapabilityInputError):
				valid_git_ref(bad)
		assert valid_rsync_target('backup@db-1:/backups') == 'backup@db-1:/backups'
		with pytest.raises(CapabilityInputError):
			valid_rsync_target('host:/path; rm -rf /')


# ── backup_operator ─────────────────────────────────────────────────────

class TestBackupOperator:
	def test_injected_database_rejected_without_ssh(self, monkeypatch):
		called = []
		monkeypatch.setattr('capabilities.backup_operator.run_command', lambda *a, **k: called.append(a))
		monkeypatch.setattr('capabilities.backup_operator.get_fleet_inventory', lambda: _Inventory([_Srv()]))
		out = BackupOperator(_AI()).operate('dump_database', database="db'; rm -rf /")
		assert 'error' in out
		assert called == []

	def test_bad_dump_dir_rejected(self, monkeypatch):
		monkeypatch.setattr('capabilities.backup_operator.get_fleet_inventory', lambda: _Inventory([_Srv()]))
		out = BackupOperator(_AI()).operate('list_dumps', dump_dir='relative')
		assert 'error' in out


# ── postgres_operator ───────────────────────────────────────────────────

class TestPostgresOperator:
	def test_sql_literal_injection_rejected(self, monkeypatch):
		monkeypatch.setattr('capabilities.postgres_operator.get_fleet_inventory', lambda: _Inventory([_Srv()]))
		out = PostgresOperator(_AI()).operate('pg_stat_activity', database="x' OR '1'='1")
		assert 'error' in out
		assert 'invalid database' in out['error']


# ── deployment_runner ───────────────────────────────────────────────────

class TestDeploymentRunner:
	def _patch(self, monkeypatch):
		monkeypatch.setattr('capabilities.deployment_runner.get_fleet_inventory', lambda: _Inventory([_Srv()]))

	def test_injected_branch_rejected(self, monkeypatch):
		self._patch(monkeypatch)
		out = DeploymentRunner(_AI()).deploy('db-1', repo_path='/srv/app', branch='main; rm -rf /')
		assert 'error' in out

	def test_injected_service_rejected(self, monkeypatch):
		self._patch(monkeypatch)
		out = DeploymentRunner(_AI()).deploy('db-1', services_to_reload=['caddy; id'])
		assert 'error' in out

	def test_relative_repo_path_rejected(self, monkeypatch):
		self._patch(monkeypatch)
		out = DeploymentRunner(_AI()).deploy('db-1', repo_path='srv/app')
		assert 'error' in out


# ── fleet_health_monitor ────────────────────────────────────────────────

class TestFleetHealthMonitor:
	def test_thresholds_clamped_and_ai_failure_warns(self, monkeypatch):
		import capabilities.fleet_health_monitor as fhm
		from core.sysadmin_types import CommandResult

		monkeypatch.setattr(fhm, 'get_fleet_inventory', lambda: _Inventory([_Srv()]))
		monkeypatch.setattr(
			fhm, 'run_on_fleet',
			lambda servers, cmd, timeout=30: [CommandResult(
				hostname='db-1', ip='10.0.0.5', command=cmd, exit_code=0,
				stdout='db-1|1.0|0.5|0.4|0.3|4|512|2048|25.0|10|100|10', success=True,
			)],
		)
		out = FleetHealthMonitor(_BrokenAI()).check('all', ram_warn=999, disk_warn=-5)
		assert out['status'] == 'success'
		assert any('AI summary failed' in w for w in out['warnings'])
		assert out['servers'][0]['ram_pct'] == 25.0


# ── firewall_manager ────────────────────────────────────────────────────

class TestFirewallManager:
	def test_ai_failure_warns(self, monkeypatch):
		import capabilities.firewall_manager as fm
		from core.sysadmin_types import CommandResult

		monkeypatch.setattr(fm, 'get_fleet_inventory', lambda: _Inventory([_Srv()]))
		monkeypatch.setattr(
			fm, 'run_on_fleet',
			lambda servers, cmd, timeout=20: [CommandResult(
				hostname='db-1', ip='10.0.0.5', command=cmd, exit_code=0,
				stdout='22/tcp OPEN', success=True,
			)],
		)
		out = FirewallManager(_BrokenAI()).manage('audit')
		assert any('AI analysis failed' in w for w in out['warnings'])


# ── incident_analyst ────────────────────────────────────────────────────

class TestIncidentAnalyst:
	def test_injected_service_and_paths_skipped(self, monkeypatch):
		import capabilities.incident_analyst as ia

		captured: list[tuple] = []

		class _Res:
			success = True
			stdout = '{"hostname": "db-1"}'
			stderr = ''

		def fake_run(srv, cmd, timeout=60, **kw):
			captured.append(cmd)
			return _Res()

		monkeypatch.setattr(ia, 'get_fleet_inventory', lambda: _Inventory([_Srv()]))
		monkeypatch.setattr(ia, 'run_command', fake_run)
		monkeypatch.setattr(ia, 'validated_llm_call', lambda *a, **k: {
			'root_cause': 'disk full', 'severity': 'high', 'remediation_steps': ['clean'],
		})
		out = IncidentAnalyst(_AI()).analyze(
			'db-1', affected_service='caddy; rm -rf /',
			gather_extra_logs=['file:/etc/passwd; id', 'file:/var/log/app.log', 'unit;id'],
		)
		assert out['affected_service'] == ''
		assert any('invalid affected_service' in w for w in out['warnings'])
		assert any('invalid log path' in w for w in out['warnings'])
		assert any('invalid log unit' in w for w in out['warnings'])
		# The only journal command run is the base gather script + the valid file tail.
		assert not any('; rm' in c for c in captured)


# ── linux_admin_assistant safety ────────────────────────────────────────

class TestLinuxAdminSafety:
	def test_chaining_and_substitution_blocked(self):
		assert _command_is_safe('ls -la /var/log')[0] is True
		assert _command_is_safe('cat /proc/loadavg')[0] is True
		for bad in ('ls; rm -rf /', 'ls && id', '$(id)', 'ls `id`', 'rm -rf /',
					'systemctl restart caddy', 'cat /etc/passwd > /tmp/x', 'sudo ls'):
			safe, _reason = _command_is_safe(bad)
			assert safe is False, bad

	def test_empty_question_rejected(self):
		with pytest.raises(CapabilityInputError):
			LinuxAdminAssistant(_AI()).ask('')


# ── openbao_operator ────────────────────────────────────────────────────

class TestOpenBao:
	def test_vault_addr_validation(self):
		assert _valid_vault_addr('http://127.0.0.1:8200') == 'http://127.0.0.1:8200'
		assert _valid_vault_addr('https://vault.example.com/') == 'https://vault.example.com'
		for bad in ('http://127.0.0.1:8200; rm -rf /', 'ftp://x', '127.0.0.1:8200', 'http://a b'):
			with pytest.raises(CapabilityInputError):
				_valid_vault_addr(bad)

	def test_injected_addr_rejected_without_ssh(self, monkeypatch):
		out = OpenBaoOperator().operate('status', vault_addr='http://x:8200; rm -rf /')
		assert 'error' in out
		assert 'invalid vault_addr' in out['error']


# ── security_auditor ────────────────────────────────────────────────────

class TestSecurityAuditor:
	def test_ai_failure_warns(self, monkeypatch):
		import capabilities.security_auditor as sa
		from core.sysadmin_types import CommandResult

		monkeypatch.setattr(sa, 'get_fleet_inventory', lambda: _Inventory([_Srv()]))
		monkeypatch.setattr(
			sa, 'run_on_fleet',
			lambda servers, cmd, timeout=45: [CommandResult(
				hostname='db-1', ip='10.0.0.5', command=cmd, exit_code=0,
				stdout='{"miners_found": [], "failed_ssh_24h": 0, "auth_key_count": 1, '
				'"listening_ports": "22", "last_logins": "", "cron_entries": ""}',
				success=True,
			)],
		)
		out = SecurityAuditor(_BrokenAI()).audit('all')
		assert any('AI analysis failed' in w for w in out['warnings'])
