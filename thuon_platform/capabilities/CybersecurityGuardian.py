# capabilities/CybersecurityGuardian.py

from core.ai_engine import AIModel
from core.capability_support import (
	clamp,
	require_text,
	structured_call,
)
from core.search_engine import SearchEngine

_SEVERITIES = ('critical', 'high', 'medium', 'low')
_SCAN_TYPES = ('quick', 'deep')


def _normalise_vulns(raw) -> tuple[list[dict], list[str]]:
	vulns: list[dict] = []
	warnings: list[str] = []
	seen: set[str] = set()
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		cve = str(item.get('cve_id') or '').strip().upper()
		if cve:
			if not cve.startswith('CVE-') or len(cve.split('-')) != 3:
				warnings.append(f'malformed CVE id {cve!r} dropped')
				cve = ''
			elif cve in seen:
				warnings.append(f'duplicate CVE {cve} dropped')
				continue
			else:
				seen.add(cve)
		severity = str(item.get('severity') or 'medium').lower()
		if severity not in _SEVERITIES:
			warnings.append(f'unknown severity {severity!r} set to medium')
			severity = 'medium'
		vulns.append({
			'cve_id': cve,
			'name': str(item.get('name') or ''),
			'severity': severity,
			'description': str(item.get('description') or ''),
			'affected_component': str(item.get('affected_component') or ''),
			'exploitation_likelihood': str(item.get('exploitation_likelihood') or ''),
			'remediation': str(item.get('remediation') or ''),
			'patch_available': bool(item.get('patch_available', False)),
		})
	return vulns, warnings


class CybersecurityGuardian:
	def __init__(self, ai_engine: AIModel, search_engine: SearchEngine):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def perform_vulnerability_scan(self, system_description: str, scan_type: str = 'quick') -> dict:
		require_text(system_description=system_description)
		scan_type = str(scan_type or 'quick').lower()
		if scan_type not in _SCAN_TYPES:
			scan_type = 'quick'

		warnings: list[str] = []
		nvd_cves: list = []
		try:
			from core.data_sources.nvd import search_cves
			nvd_cves = search_cves(keyword=system_description[:80], limit=10)
		except Exception as exc:
			warnings.append(f'NVD lookup unavailable: {exc}')

		web_results = []
		try:
			web_results = self.search_engine.search(
				f'cybersecurity vulnerabilities {system_description} CVE threats', num_results=4,
			)
		except Exception as exc:
			warnings.append(f'web search unavailable: {exc}')
		web_context = '\n'.join(
			f"- {r.get('title', '')}: {r.get('body', '')[:250]}" for r in web_results
		)

		nvd_context = ''
		if nvd_cves:
			try:
				from core.data_sources.nvd import format_cves_for_context
				nvd_context = (
					f'\nNVD CVE Database ({len(nvd_cves)} relevant CVEs):\n'
					f'{format_cves_for_context(nvd_cves[:6])}'
				)
			except Exception as exc:
				warnings.append(f'NVD formatting failed: {exc}')

		prompt = (
			f'You are a cybersecurity expert. Perform a {scan_type} vulnerability assessment.\n\n'
			f'System/Application: {system_description}\nScan Type: {scan_type}\n\n'
			f'Threat intelligence context:\n{web_context}{nvd_context}\n\n'
			f'Return JSON with keys: scan_summary, risk_score (0-10), '
			f'vulnerabilities (list with: cve_id, name, severity (critical/high/medium/low), '
			f'description, affected_component, exploitation_likelihood, remediation, '
			f'patch_available), attack_surface_analysis (list), '
			f'compliance_gaps (list with: standard, gap, remediation), '
			f'immediate_actions (list), security_hardening_recommendations (list), '
			f'monitoring_recommendations (list), estimated_remediation_time_days.'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['vulnerabilities'],
			optional_keys=['compliance_gaps', 'immediate_actions',
			               'security_hardening_recommendations', 'monitoring_recommendations'],
		)

		vulns, vuln_warnings = _normalise_vulns(result.get('vulnerabilities'))
		warnings += vuln_warnings
		warnings += list(result.get('warnings') or [])

		assessment: dict = {
			'scan_summary': str(result.get('scan_summary') or ''),
			'risk_score': clamp(result.get('risk_score'), 0, 10, default=0),
			'vulnerabilities': vulns,
			'attack_surface_analysis': result.get('attack_surface_analysis') or [],
			'compliance_gaps': result.get('compliance_gaps') or [],
			'immediate_actions': result.get('immediate_actions') or [],
			'security_hardening_recommendations': result.get('security_hardening_recommendations') or [],
			'monitoring_recommendations': result.get('monitoring_recommendations') or [],
			'estimated_remediation_time_days': result.get('estimated_remediation_time_days'),
			'nvd_cves_found': len(nvd_cves),
			'nvd_enrichment': 'ok' if nvd_cves else 'unavailable',
			'system': system_description,
			'scan_type': scan_type,
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if nvd_cves:
			assessment['nvd_sample'] = [
				{'id': c['cve_id'], 'score': c['score'], 'severity': c['severity']}
				for c in nvd_cves[:3]
			]
		if result.get('status') == 'degraded':
			assessment['raw_response'] = result.get('raw_response', '')
		return assessment


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'cybersecurity_guardian': {'description': 'Performs vulnerability assessments and generates security hardening '
	                'recommendations.',
	 'method': 'perform_vulnerability_scan',
	 'params': [{'name': 'system_description', 'type': 'str', 'required': True},
	            {'name': 'scan_type', 'type': 'str', 'required': False, 'default': 'quick'}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.CybersecurityGuardian',
	 'class': 'CybersecurityGuardian',
	 'category': 'risk',
	 'builder': False,
	 'effects': 'write'},
}
