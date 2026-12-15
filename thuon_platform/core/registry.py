# core/registry.py
"""Capability registry + category map.

Extracted from interfaces/web_app.py (migration step 1 of
docs/plans/architecture-for-growth.md): the hand-written registry is
data only — no Flask, no cap imports — so interfaces stay thin and
the manifest-in-module generator (step 2) can replace this dict
without touching call sites, which import CAPABILITY_REGISTRY and
_CATEGORY_MAP from here.
"""

from typing import Any

# Manifests in capability modules are the source of truth (architecture
# step 2); this empty base remains only so load_registry() has a merge
# target if a module fails to import (see _LOAD_ERRORS). The original
# hand-written registry that lived in web_app.py was deleted after the
# generated registry was proven equal to it (159/159 caps, 0 diffs).
_EXTRACTED_REGISTRY: dict[str, dict[str, Any]] = {}


CATEGORY_MAP = {
	'research_assistant': 'research',
	'competitive_intelligence_operative': 'research',
	'ma_target_profiler': 'research',
	'market_sales_research': 'research',
	'psychographic_profile_generator_analyzer': 'research',
	'ai_report_writer': 'content',
	'proposal_compositor': 'content',
	'internal_communications_automator': 'content',
	'website_creator': 'content',
	'course_creator': 'content',
	'customer_support_chatbot_builder': 'content',
	'financial_forecasting_analyst': 'analytics',
	'financial_accountant': 'analytics',
	'process_optimization_analyst': 'analytics',
	'sustainability_impact_simulator': 'analytics',
	'human_resource_manager': 'hr',
	'talent_analytics_succession_forecaster': 'hr',
	'cultural_transformation_designer': 'hr',
	'project_task_manager': 'hr',
	'ethical_ai_governance_engine': 'risk',
	'regulatory_change_manager': 'risk',
	'cybersecurity_guardian': 'risk',
	'legal_compliance_officer': 'risk',
	'accessibility_compliance_verifier': 'risk',
	'crisis_simulation_response_architect': 'risk',
	'negotiation_strategy_builder': 'strategy',
	'corporate_strategy':       'strategy',
	'lead_discovery':           'strategy',
	'market_entry':             'strategy',
	'strategic_planning':       'strategy',
	'brand_sentiment_orchestrator': 'strategy',
	'intellectual_property_strategist': 'strategy',
	'supply_chain_resilience_planner': 'strategy',
	'social_media_manager': 'strategy',
	'workflow_automator': 'strategy',
	'customer_relationship_manager': 'data',
	'data_integrator': 'data',
	'code_writer': 'dev',
	'capability_builder': 'dev',
	'agent_terminal': 'dev',
	'deep_researcher': 'research',
	'niche_finder': 'strategy',
	# RFP
	'rfp_ingester': 'strategy',
	'rfp_compliance_matrix_builder': 'strategy',
	'rfp_bid_evaluator': 'strategy',
	'rfp_customer_researcher': 'strategy',
	'rfp_competitor_analyst': 'strategy',
	'rfp_win_strategy_builder': 'strategy',
	'rfp_section_writer': 'strategy',
	'rfp_consistency_checker': 'strategy',
	'rfp_assembler': 'strategy',
	# Blog
	'blog_topic_researcher': 'content',
	'blog_outliner': 'content',
	'blog_section_writer': 'content',
	'blog_seo_optimizer': 'content',
	# Website
	'website_content_auditor': 'content',
	'website_gap_analyzer': 'content',
	'website_section_writer': 'content',
	'website_seo_optimizer': 'content',
	'website_change_assembler': 'content',
	# Social
	'social_trend_researcher': 'content',
	'social_post_writer': 'content',
	# Other
	'daily_brief': 'research',
	'company_profile_generator': 'strategy',
	# Productivity / memory
	'meeting_notes_extractor': 'research',
	'pre_meeting_brief':       'research',
	'weekly_review_generator': 'research',
	'memory_consolidator':     'research',
	# Consulting research engine
	'consulting_research_engine':   'research',
	'long_form_document_engine':    'content',
	# Tools
	'web_fetcher':        'research',
	'web_crawler':        'research',
	'news_searcher':      'research',
	'arxiv_searcher':     'research',
	'sec_edgar_tool':     'research',
	'pdf_extractor':      'data',
	'excel_reader':       'data',
	'file_writer':        'data',
	'whisper_transcriber': 'data',
	'python_executor':    'dev',
	'app_demo':           'dev',
	'zoom_meetings':      'data',
	'google_workspace':   'data',
	'microsoft_graph':    'data',
	'slack_api':          'data',
	'demo_capture':       'dev',
	'webhook_trigger':    'dev',
	'http_request':       'dev',
	'code_node':          'dev',
	'loop_items':         'dev',
	'merge_items':        'dev',
	'wait_node':          'dev',
	'human_approval':     'dev',
	'sub_workflow':       'dev',
	'poll_source':        'dev',
	'transform':          'dev',
	'data_table':         'dev',
	'ai_agent':           'dev',
	'browser_automation': 'dev',
	'chat_trigger':       'dev',
	'form_trigger':       'dev',
	'desktop_automation': 'dev',
	'situation_picture':   'research',
	'action_extract':      'content',
	'decision_log':        'analytics',
	'news_radar':          'research',
	'subscription_radar':  'data',
	'vault_export':        'content',
	'usage_stats':         'analytics',
	'hybrid_search':       'research',
	'voice':               'data',
	'system_optimize':     'data',
	'wearable_events':     'data',
	'notebook':           'research',
	'kb_query':           'research',
	'narration_edit':     'content',
	'image_index':        'data',
	'directory_import':   'research',
	'bookmark_import':    'research',
	'extract_to_table':   'analytics',
	'finance_intelligence': 'analytics',
	'whatsapp':            'data',
	'google_chat':         'data',
	'imessage':            'data',
	'discord_bot':         'data',
	'telegram_notify':     'data',
	'travel_brief':        'research',
	'singer_tap':         'data',
	'calculator':         'analytics',
	'chart_generator':    'analytics',
	'email_reader':       'data',
	'email_sender':       'data',
	'calendar_tool':      'data',
	'slack_tool':         'data',
	'vector_search':      'research',
	'sql_executor':       'data',
	'browser_agent':      'dev',
	'fx_rates_tool':            'analytics',
	# World-class additions
	'proposal_win_probability': 'strategy',
	'capability_judge':         'dev',
	'pipeline_planner':         'dev',
	'document_generator':       'content',
	'proposal_red_team':        'strategy',
	'bid_calendar_builder':     'strategy',
	'knowledge_reviewer':       'research',
	# Sysadmin cluster
	'fleet_health_monitor':     'sysadmin',
	'security_auditor':         'sysadmin',
	'service_status_checker':   'sysadmin',
	'log_analyzer':             'sysadmin',
	'service_manager':          'sysadmin',
	'deployment_runner':        'sysadmin',
	'postgres_operator':        'sysadmin',
	'openbao_operator':         'sysadmin',
	'backup_operator':          'sysadmin',
	'firewall_manager':         'sysadmin',
	'incident_analyst':         'sysadmin',
	'linux_admin_assistant':    'sysadmin',
	'expiry_radar':             'personal',
	'spaced_repetition':        'personal',
	'price_watch':              'personal',
	'watch':                    'personal',
}


_CATEGORY_MAP = CATEGORY_MAP


# --- Manifest-in-module generated registry (architecture step 2) ----------
# Each capability module declares CAPABILITIES; load_registry() merges
# those over the extracted hand registry above (fallback for any module
# that fails to import — failures recorded in _LOAD_ERRORS, never fatal).

_LOAD_ERRORS: list[str] = []


def load_generated_registry() -> dict[str, dict[str, Any]]:
	"""Scan capability modules for CAPABILITIES manifests."""
	import importlib
	import pkgutil
	from pathlib import Path as _Path

	out: dict[str, dict[str, Any]] = {}
	errors: list[str] = []
	module_names = {str(e.get('module') or '') for e in _EXTRACTED_REGISTRY.values()}
	root = _Path(__file__).resolve().parent.parent
	for pkg in ('capabilities', 'tools'):
		for info in pkgutil.iter_modules([str(root / pkg)]):
			module_names.add(f'{pkg}.{info.name}')
	for module_name in sorted(m for m in module_names if m):
		try:
			mod = importlib.import_module(module_name)
		except Exception as exc:  # noqa: BLE001 — one bad module must not kill startup
			errors.append(f'{module_name}: {type(exc).__name__}: {exc}')
			continue
		caps = getattr(mod, 'CAPABILITIES', None)
		if isinstance(caps, dict):
			out.update(caps)
	_LOAD_ERRORS[:] = errors
	return out


def load_registry() -> dict[str, dict[str, Any]]:
	merged: dict[str, dict[str, Any]] = dict(_EXTRACTED_REGISTRY)
	merged.update(load_generated_registry())
	return merged


CAPABILITY_REGISTRY: dict[str, dict[str, Any]] = load_registry()
