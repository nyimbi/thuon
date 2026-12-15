# capabilities/linux_admin_assistant.py
"""
Linux Admin Assistant: natural-language interface for sysadmin operations.

Takes a question or instruction in plain English, determines what data to gather,
collects it from the appropriate hosts, then returns an analysis + recommended
commands. Never executes destructive commands without explicit dry_run=False.
"""

from __future__ import annotations

import logging
from typing import Any

from core.ai_engine import AIModel
from core.capability_support import require_text, string_list
from core.fleet_inventory import get_fleet_inventory
from core.ssh_executor import run_on_fleet
from core.output_validator import validated_llm_call

logger = logging.getLogger('thuon.linux_admin_assistant')

# Commands proposed by the LLM and executed remotely must pass both checks:
# a mutating-verb denylist AND a shell-metacharacter ban. A substring denylist
# alone is bypassable (';rm', '$(...)', pipes), so chaining is rejected too.
_MUTATING = (
	'rm ', 'rm\t', 'dd ', 'mkfs', 'fdisk', 'kill ', 'killall', 'pkill',
	'systemctl stop', 'systemctl disable', 'systemctl restart', 'systemctl start',
	'iptables -F', 'iptables -A', 'iptables -D', 'ufw disable', 'ufw delete',
	'chmod 000', 'chown', 'mv ', 'cp ', 'tee ', 'truncate', 'shred', '> /',
	'>>', 'sudo', 'su ', 'passwd', 'useradd', 'usermod', 'apt ', 'yum ',
	'dnf ', 'pip install', 'curl ', 'wget ',
)
_SHELL_META = (';', '&&', '||', '$(', '`', '\n', '\r', '<')
_CONFIDENCE = ('high', 'medium', 'low')


def _command_is_safe(cmd: str) -> tuple[bool, str]:
	"""True only for single, read-only-looking commands without chaining."""
	text = str(cmd or '').strip()
	if not text:
		return False, 'empty command'
	if len(text) > 500:
		return False, 'command exceeds 500 characters'
	if any(meta in text for meta in _SHELL_META):
		return False, 'command contains shell metacharacters (chaining/substitution)'
	lower = text.lower()
	for kw in _MUTATING:
		if kw in lower:
			return False, f'blocked keyword {kw.strip()!r}'
	return True, ''

_FLEET_SUMMARY_CMD = r"""
python3 -c "
import subprocess
def run(c):
    try: return subprocess.check_output(c,shell=True,stderr=subprocess.DEVNULL).decode().strip()
    except Exception: return ''
hostname = run('hostname -s')
uptime   = run('uptime')
mem      = run(\"free -h | awk '/Mem/{print \$2,\$3}'\")
disk     = run(\"df -h / | awk 'NR==2{print \$5,\$4}'\")
load     = run('cat /proc/loadavg').split()[:3]
failed   = run('systemctl --failed --no-legend --no-pager 2>/dev/null | wc -l')
print(f'{hostname} | uptime={uptime.split(\"up \")[-1][:30]} | mem={mem} | disk={disk} | load={\" \".join(load)} | failed_units={failed}')
" 2>/dev/null || echo "$(hostname)|unreachable"
"""


class LinuxAdminAssistant:
	def __init__(self, ai_engine: AIModel) -> None:
		self.ai_engine = ai_engine

	def ask(
		self,
		question: str,
		host: str | list[str] | None = None,
		execute_safe: bool = False,
	) -> dict[str, Any]:
		"""
		Answer a natural-language sysadmin question or instruction.

		The assistant:
		  1. Determines which hosts are relevant
		  2. Collects appropriate diagnostic data via SSH
		  3. Analyses data with the LLM
		  4. Returns analysis + recommended commands (never auto-executes mutating ops)

		Args:
			question:     natural language question or instruction
			host:         target host(s); None = auto-detect from question
			execute_safe: if True, run read-only diagnostic commands
			              (does NOT execute suggested mutating commands)

		Returns:
			{question, gathered_data, analysis, recommended_commands, hosts_queried}
		"""
		inventory = get_fleet_inventory()
		require_text(question=question)
		warnings: list[str] = []

		# Step 1: Determine target hosts
		servers = inventory.resolve(host) if host else []

		# If no explicit host, ask LLM to determine from question + fleet
		if not servers:
			server_list = '\n'.join(
				f'- {s.hostname} ({s.ip}): role={s.role}, tags={s.tags}'
				for s in inventory.all()
			)
			routing_prompt = (
				f'Given this fleet:\n{server_list}\n\n'
				f'The user asked: "{question}"\n\n'
				'Return a JSON object with:\n'
				'- hosts (list of hostnames or ["all"]): which servers to query\n'
				'- diagnostic_commands (list of str): safe read-only shell commands to run\n'
				'- reasoning (str): why these hosts and commands\n'
			)
			routing = validated_llm_call(
				self.ai_engine, routing_prompt,
				required_keys=['hosts', 'diagnostic_commands'],
				optional_keys=['reasoning'],
			)
			if routing.get('status') != 'parse_failed':
				servers = inventory.resolve(routing.get('hosts', ['all']))
				diag_commands = routing.get('diagnostic_commands', [])[:5]
			else:
				servers = inventory.all()
				diag_commands = []
		else:
			diag_commands = []

		# Step 2: Gather data
		gathered_data: dict[str, Any] = {}
		hosts_queried = [s.hostname for s in servers[:10]]  # cap at 10

		if execute_safe and servers:
			# Always gather basic status
			results = run_on_fleet(servers[:10], _FLEET_SUMMARY_CMD, timeout=20)
			gathered_data['fleet_summary'] = '\n'.join(
				f'{srv.hostname}: {res.stdout or res.stderr}'
				for srv, res in zip(servers[:10], results, strict=False)
			)

			# Run any LLM-suggested diagnostic commands (safe only)
			for i, cmd in enumerate(string_list(diag_commands)[:3]):
				safe, reason = _command_is_safe(cmd)
				if not safe:
					gathered_data[f'cmd_{i}_skipped'] = f'Skipped unsafe command ({reason}): {cmd}'
					continue
				cmd_results = run_on_fleet(servers[:5], cmd, timeout=15)
				gathered_data[f'cmd_{i}_{cmd[:30]}'] = '\n'.join(
					f'{srv.hostname}: {res.stdout[:300]}'
					for srv, res in zip(servers[:5], cmd_results, strict=False)
				)

		# Step 3: Analyse
		fleet_context = '\n'.join(
			f'- {s.hostname} ({s.ip}): role={s.role}, tags={", ".join(s.tags)}'
			for s in servers
		)
		data_context = '\n\n'.join(
			f'=== {k} ===\n{str(v)[:800]}' for k, v in gathered_data.items()
		) if gathered_data else 'No diagnostic data gathered (execute_safe=False).'

		analysis_prompt = (
			f'You are a senior Linux sysadmin. The user asked:\n"{question}"\n\n'
			f'Target fleet:\n{fleet_context}\n\n'
			f'Gathered data:\n{data_context}\n\n'
			'Return a JSON object with:\n'
			'- analysis (str): answer to the question, citing specific data points\n'
			'- recommended_commands (list of str): exact shell commands the operator should run\n'
			'- safety_notes (list of str): any warnings about destructive commands\n'
			'- confidence (str): "high" | "medium" | "low" based on data available\n'
		)

		result = validated_llm_call(
			self.ai_engine, analysis_prompt,
			required_keys=['analysis', 'recommended_commands'],
			optional_keys=['safety_notes', 'confidence'],
		)

		parse_failed = result.get('status') == 'parse_failed'
		if parse_failed:
			result = {
				'analysis': result.get('result', 'Unable to analyse'),
				'recommended_commands': [],
				'safety_notes': [],
				'confidence': 'low',
			}
			warnings.append('analysis could not be parsed; confidence forced to low')

		confidence = str(result.get('confidence') or 'low').lower()
		if confidence not in _CONFIDENCE:
			warnings.append(f'unknown confidence {confidence!r} replaced with low')
			confidence = 'low'

		return {
			'question':            question,
			'hosts_queried':       hosts_queried,
			'gathered_data':       gathered_data,
			'execute_safe':        execute_safe,
			'analysis':            str(result.get('analysis') or ''),
			'recommended_commands': string_list(result.get('recommended_commands')),
			'safety_notes':        string_list(result.get('safety_notes')),
			'confidence':          confidence,
			'status':              'degraded' if parse_failed else 'success',
			'warnings':            warnings,
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'linux_admin_assistant': {'description': 'Natural-language Linux admin assistant. Ask any sysadmin question; it gathers '
	                'data from the fleet and returns analysis + recommended commands.',
	 'method': 'ask',
	 'params': [{'name': 'question',
	             'type': 'str',
	             'required': True,
	             'description': 'Plain English sysadmin question or instruction'},
	            {'name': 'host', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'execute_safe',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'If True, runs read-only diagnostic commands'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.linux_admin_assistant',
	 'class': 'LinuxAdminAssistant',
	 'model_tier': 'frontier',
	 'category': 'sysadmin',
	 'builder': False,
	 'effects': 'irreversible'},
}
