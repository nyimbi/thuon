# interfaces/web_app.py

import sys
import os
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, Response, request, jsonify, render_template, flash, abort, redirect, session, url_for
from flask_cors import CORS

import collections
import hmac
import logging
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger('thuon.web')

from core.ai_engine import OllamaModel
from core.search_engine import DuckDuckGoSearch
from core.data_handler import DatabaseHandler
from core.rag_engine import RAGEngine
from core.knowledge_graph_manager import KnowledgeGraphManager
from core.template_manager import TemplateManager
from core.settings_manager import get_settings

# Run history — last 50 entries, shared across requests
_run_history: collections.deque = collections.deque(maxlen=50)

# Lazy Thuon instance for NL routing
_thuon_router = None


def _get_router():
	global _thuon_router
	if _thuon_router is None:
		from thuon import Thuon as _Thuon
		_thuon_router = _Thuon()
	return _thuon_router


# ---------------------------------------------------------------------------
# Capability registry
# ---------------------------------------------------------------------------

_APP_STARTED_AT = time.time()


def _login_attempts_path():
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'login_attempts.json'


_login_attempts_lock = threading.Lock()


def _load_login_attempts() -> dict:
	"""Persisted per-IP login-failure timestamps (survives restarts)."""
	import json as _json

	try:
		data = _json.loads(_login_attempts_path().read_text(encoding='utf-8'))
		if not isinstance(data, dict):
			return {}
		# A corrupt/hand-edited file must not 500 the login page or poison
		# the arithmetic: keep only numeric timestamp lists.
		return {
			str(ip): [float(ts) for ts in stamps if isinstance(ts, (int, float))]
			for ip, stamps in data.items() if isinstance(stamps, list)
		}
	except Exception:
		return {}


def _save_login_attempts(attempts: dict) -> None:
	import json as _json

	try:
		path = _login_attempts_path()
		path.parent.mkdir(parents=True, exist_ok=True)
		tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
		tmp.write_text(_json.dumps(attempts), encoding='utf-8')
		os.replace(tmp, path)  # atomic: a crash mid-write cannot reset the backoff
	except Exception:
		pass


CAPABILITY_REGISTRY: dict[str, dict[str, Any]] = {
	'research_assistant': {
		'description': 'Performs in-depth research using web search and RAG, with summarization and curation.',
		'method': 'perform_research',
		'params': [
			{'name': 'research_query', 'type': 'str', 'required': True},
			{'name': 'sources', 'type': 'list', 'required': False, 'default': ['web', 'knowledge_graph']},
			{'name': 'depth', 'type': 'str', 'required': False, 'default': 'medium'},
		],
		'deps': ['ai_engine', 'search_engine', 'rag_engine'],
		'module': 'capabilities.research_assistant',
		'class': 'ResearchAssistant',
	},
	'ai_report_writer': {
		'description': 'Generates structured business reports from context data using templates.',
		'method': 'generate_report',
		'params': [
			{'name': 'report_type', 'type': 'str', 'required': True},
			{'name': 'context_data', 'type': 'str', 'required': True},
			{'name': 'output_path', 'type': 'str', 'required': False, 'default': 'report.docx'},
		],
		'deps': ['ai_engine', 'template_manager'],
		'module': 'capabilities.ai_report_writer',
		'class': 'AIReportWriter',
	},
	'competitive_intelligence_operative': {
		'description': 'Analyzes competitor landscape with positioning and strategic insights.',
		'method': 'analyze_competitor_landscape',
		'params': [
			{'name': 'competitors', 'type': 'list', 'required': True},
			{'name': 'areas_of_focus', 'type': 'list', 'required': False, 'default': ['market_share', 'product_strategy', 'financial_performance', 'marketing_tactics']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.competitive_intelligence_operative',
		'class': 'CompetitiveIntelligenceOperative',
	},
	'ethical_ai_governance_engine': {
		'description': 'Assesses ethical risks in AI systems against governance frameworks.',
		'method': 'assess_ethical_risks',
		'params': [
			{'name': 'text_prompt', 'type': 'str', 'required': True},
			{'name': 'ethical_guidelines', 'type': 'list', 'required': False, 'default': ['privacy', 'fairness', 'transparency', 'accountability']},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.ethical_ai_governance_engine',
		'class': 'EthicalAIGovernanceEngine',
	},
	'social_media_manager': {
		'description': 'Analyzes social media trends and generates platform-specific content strategies.',
		'method': 'analyze_social_trends',
		'params': [
			{'name': 'keywords', 'type': 'list', 'required': True},
			{'name': 'platforms', 'type': 'list', 'required': False, 'default': ['Twitter', 'Facebook', 'Instagram', 'LinkedIn']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.social_media_manager',
		'class': 'SocialMediaManager',
	},
	'proposal_compositor': {
		'description': 'Composes professional business proposals from requirements.',
		'method': 'compose_proposal',
		'params': [
			{'name': 'proposal_type', 'type': 'str', 'required': True},
			{'name': 'context_data', 'type': 'dict', 'required': True},
			{'name': 'output_path', 'type': 'str', 'required': False, 'default': 'ai_proposal.docx'},
		],
		'deps': ['ai_engine', 'template_manager'],
		'module': 'capabilities.proposal_compositor',
		'class': 'ProposalCompositor',
	},
	'course_creator': {
		'description': 'Designs comprehensive course outlines with learning objectives and assessments.',
		'method': 'design_course_outline',
		'params': [
			{'name': 'topic', 'type': 'str', 'required': True},
			{'name': 'learning_objectives', 'type': 'list', 'required': True},
			{'name': 'target_audience', 'type': 'str', 'required': True},
			{'name': 'duration_hours', 'type': 'int', 'required': False, 'default': 10},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.course_creator',
		'class': 'CourseCreator',
	},
	'regulatory_change_manager': {
		'description': 'Monitors regulatory changes and assesses business impact.',
		'method': 'monitor_regulatory_changes',
		'params': [
			{'name': 'industry', 'type': 'str', 'required': True},
			{'name': 'region', 'type': 'str', 'required': True},
			{'name': 'keywords', 'type': 'list', 'required': False, 'default': ['regulation', 'compliance']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.regulatory_change_manager',
		'class': 'RegulatoryChangeManager',
	},
	'crisis_simulation_response_architect': {
		'description': 'Simulates crisis scenarios and builds response playbooks.',
		'method': 'simulate_crisis_scenario',
		'params': [
			{'name': 'crisis_type', 'type': 'str', 'required': True},
			{'name': 'organization_profile', 'type': 'str', 'required': True},
			{'name': 'external_factors', 'type': 'list', 'required': False, 'default': ['economic_downturn', 'natural_disaster', 'reputational_damage']},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.crisis_simulation_response_architect',
		'class': 'CrisisSimulationResponseArchitect',
	},
	'ma_target_profiler': {
		'description': 'Profiles M&A acquisition targets with financial and strategic analysis.',
		'method': 'profile_ma_target',
		'params': [
			{'name': 'target_company_name', 'type': 'str', 'required': True},
			{'name': 'areas_of_interest', 'type': 'list', 'required': False, 'default': ['financials', 'market_position', 'technology_stack', 'culture_fit']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.ma_target_profiler',
		'class': 'MATargetProfiler',
	},
	'internal_communications_automator': {
		'description': 'Drafts internal communications, memos, and announcements.',
		'method': 'draft_internal_communication',
		'params': [
			{'name': 'communication_type', 'type': 'str', 'required': True},
			{'name': 'context_data', 'type': 'dict', 'required': True},
			{'name': 'audience', 'type': 'str', 'required': True},
			{'name': 'tone', 'type': 'str', 'required': False, 'default': 'professional'},
			{'name': 'output_path', 'type': 'str', 'required': False, 'default': 'internal_communication.docx'},
		],
		'deps': ['ai_engine', 'template_manager'],
		'module': 'capabilities.internal_communications_automator',
		'class': 'InternalCommunicationsAutomator',
	},
	'talent_analytics_succession_forecaster': {
		'description': 'Predicts succession candidates using talent analytics and HR data.',
		'method': 'predict_succession_candidates',
		'params': [
			{'name': 'job_role', 'type': 'str', 'required': True},
			{'name': 'employee_data_table', 'type': 'str', 'required': True},
			{'name': 'criteria', 'type': 'list', 'required': False, 'default': ['performance_ratings', 'skill_scores', 'leadership_potential']},
		],
		'deps': ['ai_engine', 'db_handler'],
		'module': 'capabilities.talent_analytics_succession_forecaster',
		'class': 'TalentAnalyticsSuccessionForecaster',
	},
	'brand_sentiment_orchestrator': {
		'description': 'Analyzes brand sentiment across channels and generates reputation strategies.',
		'method': 'analyze_brand_sentiment',
		'params': [
			{'name': 'brand_name', 'type': 'str', 'required': True},
			{'name': 'sources', 'type': 'list', 'required': False, 'default': ['social_media', 'news_articles', 'customer_reviews']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.brand_sentiment_orchestrator',
		'class': 'BrandSentimentOrchestrator',
	},
	'intellectual_property_strategist': {
		'description': 'Conducts patent landscape analysis and IP strategy development.',
		'method': 'conduct_patent_landscape_analysis',
		'params': [
			{'name': 'keywords', 'type': 'list', 'required': True},
			{'name': 'jurisdictions', 'type': 'list', 'required': False, 'default': ['US', 'EP', 'CN', 'JP']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.intellectual_property_strategist',
		'class': 'IntellectualPropertyStrategist',
	},
	'supply_chain_resilience_planner': {
		'description': 'Assesses supply chain risks and builds resilience strategies.',
		'method': 'assess_supply_chain_risks',
		'params': [
			{'name': 'supply_chain_description', 'type': 'str', 'required': True},
			{'name': 'risk_factors', 'type': 'list', 'required': False, 'default': ['geopolitical', 'supplier_concentration', 'logistics', 'demand_volatility']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.supply_chain_resilience_planner',
		'class': 'SupplyChainResiliencePlanner',
	},
	'sustainability_impact_simulator': {
		'description': 'Simulates environmental impact and generates sustainability roadmaps.',
		'method': 'simulate_environmental_impact',
		'params': [
			{'name': 'product_lifecycle_description', 'type': 'str', 'required': True},
			{'name': 'impact_categories', 'type': 'list', 'required': False, 'default': ['carbon_footprint', 'water_usage', 'waste_generation', 'resource_depletion']},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.sustainability_impact_simulator',
		'class': 'SustainabilityImpactSimulator',
	},
	'negotiation_strategy_builder': {
		'description': 'Develops BATNA-informed negotiation strategies with tactics and counterarguments.',
		'method': 'develop_negotiation_strategy',
		'params': [
			{'name': 'negotiation_context', 'type': 'str', 'required': True},
			{'name': 'desired_outcomes', 'type': 'list', 'required': True},
			{'name': 'counterparty_profile', 'type': 'str', 'required': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.negotiation_strategy_builder',
		'class': 'NegotiationStrategyBuilder',
	},
	'cultural_transformation_designer': {
		'description': 'Designs organizational culture transformation plans with KPIs and phases.',
		'method': 'design_cultural_transformation_plan',
		'params': [
			{'name': 'current_culture_description', 'type': 'str', 'required': True},
			{'name': 'desired_culture_description', 'type': 'str', 'required': True},
			{'name': 'change_objectives', 'type': 'list', 'required': False, 'default': ['improved_collaboration', 'increased_innovation']},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.cultural_transformation_designer',
		'class': 'CulturalTransformationDesigner',
	},
	'market_sales_research': {
		'description': 'Analyzes market trends, segments, and sales channel opportunities.',
		'method': 'analyze_market_trends',
		'params': [
			{'name': 'product_category', 'type': 'str', 'required': True},
			{'name': 'region', 'type': 'str', 'required': True},
			{'name': 'metrics', 'type': 'list', 'required': False, 'default': ['market_size', 'growth_rate', 'customer_segments']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.market_sales_research',
		'class': 'MarketSalesResearch',
	},
	'psychographic_profile_generator_analyzer': {
		'description': 'Generates detailed psychographic profiles for customer segments.',
		'method': 'generate_customer_psychographic_profile',
		'params': [
			{'name': 'target_segment_description', 'type': 'str', 'required': True},
			{'name': 'profile_dimensions', 'type': 'list', 'required': False, 'default': ['values', 'interests', 'lifestyle', 'personality']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.psychographic_profile_generator_analyzer',
		'class': 'PsychographicProfileGeneratorAnalyzer',
	},
	'website_creator': {
		'description': 'Generates comprehensive website content, copy, and structure.',
		'method': 'generate_website_content',
		'params': [
			{'name': 'website_purpose', 'type': 'str', 'required': True},
			{'name': 'target_audience', 'type': 'str', 'required': True},
			{'name': 'key_features', 'type': 'list', 'required': False, 'default': ['homepage', 'about_us', 'contact_form', 'product_catalog']},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.website_creator',
		'class': 'WebsiteCreator',
	},
	'financial_forecasting_analyst': {
		'description': 'Forecasts financial performance with scenario analysis from historical data.',
		'method': 'forecast_financial_performance',
		'params': [
			{'name': 'financial_data_table', 'type': 'str', 'required': True},
			{'name': 'forecast_metrics', 'type': 'list', 'required': False, 'default': ['revenue_forecast', 'profit_margin_forecast', 'cash_flow_forecast']},
			{'name': 'forecast_period_years', 'type': 'int', 'required': False, 'default': 5},
		],
		'deps': ['ai_engine', 'db_handler'],
		'module': 'capabilities.financial_forecasting_analyst',
		'class': 'FinancialForecastingAnalyst',
	},
	'customer_support_chatbot_builder': {
		'description': 'Designs customer support chatbot flows with intents, responses, and escalation paths.',
		'method': 'design_chatbot_flow',
		'params': [
			{'name': 'support_area', 'type': 'str', 'required': True},
			{'name': 'common_customer_queries', 'type': 'list', 'required': True},
			{'name': 'desired_chatbot_persona', 'type': 'str', 'required': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.customer_support_chatbot_builder',
		'class': 'CustomerSupportChatbotBuilder',
	},
	'process_optimization_analyst': {
		'description': 'Analyzes process efficiency using Lean/Six Sigma and identifies bottlenecks.',
		'method': 'analyze_process_efficiency',
		'params': [
			{'name': 'process_description', 'type': 'str', 'required': True},
			{'name': 'process_data_table', 'type': 'str', 'required': False, 'default': 'process_data'},
			{'name': 'efficiency_metrics', 'type': 'list', 'required': False, 'default': ['cycle_time', 'resource_utilization', 'error_rate']},
		],
		'deps': ['ai_engine', 'db_handler'],
		'module': 'capabilities.process_optimization_analyst',
		'class': 'ProcessOptimizationAnalyst',
	},
	'accessibility_compliance_verifier': {
		'description': 'Verifies digital assets against WCAG, Section 508, and ADA accessibility standards.',
		'method': 'verify_accessibility_compliance',
		'params': [
			{'name': 'digital_asset_description', 'type': 'str', 'required': True},
			{'name': 'compliance_standards', 'type': 'list', 'required': False, 'default': ['WCAG', 'Section508', 'ADA']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.accessibility_compliance_verifier',
		'class': 'AccessibilityComplianceVerifier',
	},
	'workflow_automator': {
		'description': 'Designs automated workflow definitions with triggers, actions, and decision nodes.',
		'method': 'create_workflow',
		'params': [
			{'name': 'workflow_name', 'type': 'str', 'required': True},
			{'name': 'description', 'type': 'str', 'required': True},
			{'name': 'triggers', 'type': 'list', 'required': True},
			{'name': 'actions', 'type': 'list', 'required': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.WorkflowAutomator',
		'class': 'WorkflowAutomator',
	},
	'customer_relationship_manager': {
		'description': 'Creates and manages customer profiles with CRM intelligence.',
		'method': 'create_customer_profile',
		'params': [
			{'name': 'customer_name', 'type': 'str', 'required': True},
			{'name': 'contact_details', 'type': 'str', 'required': False, 'default': '{}'},
			{'name': 'industry', 'type': 'str', 'required': True},
		],
		'deps': ['ai_engine', 'db_handler'],
		'module': 'capabilities.CustomerRelationshipManager',
		'class': 'CustomerRelationshipManager',
	},
	'cybersecurity_guardian': {
		'description': 'Performs vulnerability assessments and generates security hardening recommendations.',
		'method': 'perform_vulnerability_scan',
		'params': [
			{'name': 'system_description', 'type': 'str', 'required': True},
			{'name': 'scan_type', 'type': 'str', 'required': False, 'default': 'quick'},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.CybersecurityGuardian',
		'class': 'CybersecurityGuardian',
	},
	'data_integrator': {
		'description': 'Connects to data sources and generates integration pipeline designs.',
		'method': 'connect_to_data_source',
		'params': [
			{'name': 'source_name', 'type': 'str', 'required': True},
			{'name': 'source_type', 'type': 'str', 'required': True},
			{'name': 'connection_parameters', 'type': 'str', 'required': False, 'default': '{}'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.DataIntegrator',
		'class': 'DataIntegrator',
	},
	'financial_accountant': {
		'description': 'Creates detailed invoices with line items, taxes, and accounting codes.',
		'method': 'create_invoice',
		'params': [
			{'name': 'customer_id', 'type': 'str', 'required': True},
			{'name': 'invoice_items', 'type': 'list', 'required': True},
			{'name': 'invoice_date', 'type': 'str', 'required': True},
			{'name': 'due_date', 'type': 'str', 'required': True},
		],
		'deps': ['ai_engine', 'db_handler'],
		'module': 'capabilities.FinancialAccountant',
		'class': 'FinancialAccountant',
	},
	'human_resource_manager': {
		'description': 'Onboards employees with structured plans, training schedules, and 30/60/90-day goals.',
		'method': 'onboard_new_employee',
		'params': [
			{'name': 'employee_name', 'type': 'str', 'required': True},
			{'name': 'job_title', 'type': 'str', 'required': True},
			{'name': 'department', 'type': 'str', 'required': True},
			{'name': 'start_date', 'type': 'str', 'required': True},
		],
		'deps': ['ai_engine', 'db_handler'],
		'module': 'capabilities.HumanResourceManager',
		'class': 'HumanResourceManager',
	},
	'legal_compliance_officer': {
		'description': 'Reviews contracts for GDPR, CCPA, HIPAA, and other compliance gaps.',
		'method': 'review_contract_for_compliance',
		'params': [
			{'name': 'contract_text', 'type': 'str', 'required': True},
			{'name': 'compliance_standards', 'type': 'list', 'required': False, 'default': ['GDPR', 'CCPA', 'HIPAA']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.LegalComplianceOfficer',
		'class': 'LegalComplianceOfficer',
	},
	'project_task_manager': {
		'description': 'Creates project plans with tasks, milestones, risk register, and team assignments.',
		'method': 'create_project',
		'params': [
			{'name': 'project_name', 'type': 'str', 'required': True},
			{'name': 'description', 'type': 'str', 'required': True},
			{'name': 'team_members', 'type': 'list', 'required': True},
			{'name': 'deadline', 'type': 'str', 'required': True},
		],
		'deps': ['ai_engine', 'db_handler'],
		'module': 'capabilities.ProjectTaskManager',
		'class': 'ProjectTaskManager',
	},
	'code_writer': {
		'description': 'Writes, executes, and debugs code using an agent loop. Supports Python code generation, test writing, code review, and bug fixing.',
		'method': 'write_and_run',
		'params': [
			{'name': 'task_description', 'type': 'str', 'required': True},
			{'name': 'language', 'type': 'str', 'required': False, 'default': 'python'},
			{'name': 'output_file', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.code_writer',
		'class': 'CodeWriter',
	},
	'deep_researcher': {
		'description': (
			'Multi-level research engine: quick (LLM-only), shallow (single search), '
			'medium/deep (agentic loops), comprehensive (multi-angle), '
			'academic (multi-phase orchestration), phd (systematic review + thesis output).'
		),
		'method': 'research',
		'params': [
			{'name': 'query', 'type': 'str', 'required': True},
			{
				'name': 'level',
				'type': 'str',
				'required': False,
				'default': 'medium',
				'choices': ['quick', 'shallow', 'medium', 'deep', 'comprehensive', 'academic', 'phd'],
			},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.deep_researcher',
		'class': 'DeepResearcher',
	},
	'niche_finder': {
		'description': (
			'Strategic niche-finder: maps competitive landscape, identifies underserved user needs, '
			'spots product-market gaps, and synthesises 1-3 concrete niche propositions with '
			'revenue models, GTM paths, and risk assessment.'
		),
		'method': 'find_niches',
		'params': [
			{'name': 'industry', 'type': 'str', 'required': True},
			{
				'name': 'mode',
				'type': 'str',
				'required': False,
				'default': 'research',
				'choices': ['quick', 'research'],
			},
			{'name': 'num_niches', 'type': 'int', 'required': False, 'default': 3},
			{'name': 'focus_area', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.niche_finder',
		'class': 'NicheFinder',
	},
	# ── RFP capabilities ──────────────────────────────────────────────────────
	'rfp_ingester': {
		'description': 'Parse an RFP from URL, file path, or pasted text into structured JSON.',
		'method': 'ingest',
		'params': [{'name': 'rfp_source', 'type': 'str', 'required': True}],
		'deps': ['ai_engine'],
		'module': 'capabilities.rfp_ingester',
		'class': 'RFPIngester',
	},
	'rfp_compliance_matrix_builder': {
		'description': 'Build a compliance matrix mapping every RFP requirement to a response location.',
		'method': 'build_matrix',
		'params': [
			{'name': 'requirements', 'type': 'str', 'required': True},
			{'name': 'rfp_title', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.rfp_compliance_matrix_builder',
		'class': 'RFPComplianceMatrixBuilder',
	},
	'rfp_bid_evaluator': {
		'description': 'Score an RFP for bid/no-bid with win probability and risk assessment.',
		'method': 'evaluate',
		'params': [
			{'name': 'scope_summary', 'type': 'str', 'required': True},
			{'name': 'requirements', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'evaluation_criteria', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'budget', 'type': 'str', 'required': False, 'default': 'Not disclosed'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.rfp_bid_evaluator',
		'class': 'RFPBidEvaluator',
	},
	'rfp_customer_researcher': {
		'description': 'Research the RFP issuer\'s strategic priorities, pain points, and budget environment.',
		'method': 'research',
		'params': [
			{'name': 'issuer', 'type': 'str', 'required': True},
			{'name': 'scope_summary', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'naics', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine', 'search_engine', 'market_signal_provider'],
		'module': 'capabilities.rfp_customer_researcher',
		'class': 'RFPCustomerResearcher',
	},
	'rfp_competitor_analyst': {
		'description': 'Identify incumbents, likely bidders, and competitive differentiation angles.',
		'method': 'analyze',
		'params': [
			{'name': 'rfp_title', 'type': 'str', 'required': True},
			{'name': 'scope_summary', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'issuer', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.rfp_competitor_analyst',
		'class': 'RFPCompetitorAnalyst',
	},
	'rfp_win_strategy_builder': {
		'description': 'Build win themes, solution outline, and discriminators from research and criteria.',
		'method': 'build_strategy',
		'params': [
			{'name': 'evaluation_criteria', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'customer_research', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'competitor_analysis', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'rfp_title', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.rfp_win_strategy_builder',
		'class': 'RFPWinStrategyBuilder',
	},
	'rfp_section_writer': {
		'description': 'Write one proposal section (executive summary, technical approach, management plan, etc.).',
		'method': 'write_section',
		'params': [
			{'name': 'section_name', 'type': 'str', 'required': True},
			{'name': 'requirements', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'win_themes', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'company_context', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'sow_excerpt', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.rfp_section_writer',
		'class': 'RFPSectionWriter',
	},
	'rfp_consistency_checker': {
		'description': 'Red-team check: verify all sections cover the compliance matrix and flag inconsistencies.',
		'method': 'check',
		'params': [
			{'name': 'sections', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'compliance_matrix', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'rfp_title', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.rfp_consistency_checker',
		'class': 'RFPConsistencyChecker',
	},
	'rfp_assembler': {
		'description': 'Assemble all proposal sections into a single markdown document and save to disk.',
		'method': 'assemble',
		'params': [
			{'name': 'sections', 'type': 'dict', 'required': True},
			{'name': 'compliance_matrix', 'type': 'list', 'required': False, 'default': []},
			{'name': 'rfp_title', 'type': 'str', 'required': False, 'default': 'RFP Response'},
			{'name': 'rfp_id', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': [],
		'module': 'capabilities.rfp_assembler',
		'class': 'RFPAssembler',
	},
	# ── Blog capabilities ─────────────────────────────────────────────────────
	'blog_topic_researcher': {
		'description': 'Generate SEO-informed blog topic ideas for a domain and audience.',
		'method': 'research',
		'params': [
			{'name': 'domain', 'type': 'str', 'required': True},
			{'name': 'audience', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'num_topics', 'type': 'int', 'required': False, 'default': 5},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.blog_topic_researcher',
		'class': 'BlogTopicResearcher',
	},
	'blog_outliner': {
		'description': 'Create a structured, SEO-optimized outline for a blog post.',
		'method': 'outline',
		'params': [
			{'name': 'topic', 'type': 'str', 'required': True},
			{'name': 'audience', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'target_length', 'type': 'int', 'required': False, 'default': 1200},
			{'name': 'seo_keyword', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'tone', 'type': 'str', 'required': False, 'default': 'authoritative-friendly'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.blog_outliner',
		'class': 'BlogOutliner',
	},
	'blog_section_writer': {
		'description': 'Write a blog section or full post from an outline.',
		'method': 'write',
		'params': [
			{'name': 'heading', 'type': 'str', 'required': True},
			{'name': 'subheadings', 'type': 'list', 'required': False, 'default': []},
			{'name': 'seo_keyword', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'tone', 'type': 'str', 'required': False, 'default': 'authoritative-friendly'},
			{'name': 'word_target', 'type': 'int', 'required': False, 'default': 300},
			{'name': 'is_full_post', 'type': 'bool', 'required': False, 'default': False},
			{'name': 'outline', 'type': 'list', 'required': False, 'default': []},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.blog_section_writer',
		'class': 'BlogSectionWriter',
	},
	'blog_seo_optimizer': {
		'description': 'SEO-optimize a complete blog post and save to data/blog/.',
		'method': 'optimize',
		'params': [
			{'name': 'full_content', 'type': 'str', 'required': True},
			{'name': 'target_keyword', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'meta_description', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'save_to_disk', 'type': 'bool', 'required': False, 'default': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.blog_seo_optimizer',
		'class': 'BlogSEOOptimizer',
	},
	# ── Website capabilities ──────────────────────────────────────────────────
	'website_content_auditor': {
		'description': 'Fetch and analyze current website page content for quality and SEO.',
		'method': 'audit',
		'params': [
			{'name': 'url', 'type': 'str', 'required': True},
			{'name': 'page_path', 'type': 'str', 'required': False, 'default': '/'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.website_content_auditor',
		'class': 'WebsiteContentAuditor',
	},
	'website_gap_analyzer': {
		'description': 'Identify content gaps, outdated claims, and SEO opportunities on a page.',
		'method': 'analyze',
		'params': [
			{'name': 'current_content', 'type': 'str', 'required': True},
			{'name': 'target_audience', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'page_path', 'type': 'str', 'required': False, 'default': '/'},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.website_gap_analyzer',
		'class': 'WebsiteGapAnalyzer',
	},
	'website_section_writer': {
		'description': 'Rewrite or create compelling website copy for a page or section.',
		'method': 'write',
		'params': [
			{'name': 'section_name', 'type': 'str', 'required': True},
			{'name': 'current_content', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'improvements', 'type': 'list', 'required': False, 'default': []},
			{'name': 'target_audience', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.website_section_writer',
		'class': 'WebsiteSectionWriter',
	},
	'website_seo_optimizer': {
		'description': 'Apply SEO optimization to website page content, generating title tags and meta descriptions.',
		'method': 'optimize',
		'params': [
			{'name': 'content', 'type': 'str', 'required': True},
			{'name': 'page_path', 'type': 'str', 'required': False, 'default': '/'},
			{'name': 'target_keywords', 'type': 'list', 'required': False, 'default': []},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.website_seo_optimizer',
		'class': 'WebsiteSEOOptimizer',
	},
	'skills_list': {
		'description': 'List the installed SKILL.md skills (prompt, Python-backed and pipeline skills), optionally filtered by category or query.',
		'method': 'list_skills',
		'params': [
			{'name': 'category', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'query', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': [],
		'module': 'capabilities.skill_hub',
		'class': 'SkillHub',
	},
	'skills_run': {
		'description': 'Run an installed markdown skill by name: dispatches Python-backed skills to their class, pipelines to the runner, prompt skills to the model.',
		'method': 'run_skill',
		'params': [
			{'name': 'skill', 'type': 'str', 'required': True},
			{'name': 'instruction', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'query', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'arguments', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional JSON object of skill arguments'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.skill_hub',
		'class': 'SkillHub',
	},
	'capability_builder': {
		'description': 'New Capability Builder: describe a capability you need — it checks for a close existing analog first, otherwise designs the new capability (Python code, SKILL.md, tests, registry snippets) and can write the files.',
		'method': 'build',
		'params': [
			{'name': 'capability_name', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional snake_case name; otherwise proposed by the builder'},
			{'name': 'description', 'type': 'textarea', 'required': True, 'description': 'What the new capability should do, in plain words (multiple lines welcome)'},
			{'name': 'write_files', 'type': 'bool', 'required': False, 'default': False, 'description': 'Optional: when true, also writes capabilities/<name>.py and skills/<name>/SKILL.md into the repo (never overwrites). Leave off to just preview the design.'},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.capability_builder',
		'class': 'CapabilityBuilder',
	},
	'agent_terminal': {
		'description': 'Manage coding-agent terminal sessions (tmux): spawn shell/Claude/Codex/OpenCode sessions — optionally in a fresh git worktree — prompt them, tail output, interrupt, resume and kill them.',
		'method': 'spawn_session',
		'params': [
			{'name': 'label', 'type': 'str', 'required': False, 'default': '', 'description': 'Session label'},
			{'name': 'kind', 'type': 'str', 'required': False, 'default': 'shell', 'description': 'shell | zsh | bash | claude | codex | opencode | kimi | pi | qwen | gemini | copilot | crush | aider | goose | custom command'},
			{'name': 'command', 'type': 'str', 'required': False, 'default': '', 'description': 'Custom command override (shlex-parsed)'},
			{'name': 'cwd', 'type': 'str', 'required': False, 'default': '', 'description': 'Working directory (defaults to home)'},
			{'name': 'worktree', 'type': 'bool', 'required': False, 'default': False, 'description': 'Create a dedicated git worktree + branch for this session'},
			{'name': 'project_id', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional Thuon project to tag the session with'},
			{'name': 'auto_continue', 'type': 'bool', 'required': False, 'default': False, 'description': 'Autopilot: send the continue text when a coder session sits idle'},
			{'name': 'auto_continue_text', 'type': 'str', 'required': False, 'default': 'continue', 'description': 'Text sent by auto-continue'},
			{'name': 'auto_resume_goal', 'type': 'bool', 'required': False, 'default': True, 'description': 'Autopilot: enter /goal resume when a goal shows paused'},
			{'name': 'idle_seconds', 'type': 'number', 'required': False, 'default': 20, 'description': 'Seconds of no output before auto-continue fires'},
			{'name': 'auto_resume_dead', 'type': 'bool', 'required': False, 'default': False, 'description': 'Watchdog: automatically resume if the pane dies unexpectedly'},
			{'name': 'initial_prompt', 'type': 'textarea', 'required': False, 'default': '', 'description': 'Prompt sent to the new session a few seconds after spawn'},
			{'name': 'template_id', 'type': 'str', 'required': False, 'default': '', 'description': 'Launch template ID to spawn from (overrides win)'},
			{'name': 'supervisor_enabled', 'type': 'bool', 'required': False, 'default': False, 'description': 'AI supervisor: when the agent pauses for a decision, a model reads the pane and submits a confident safe answer'},
			{'name': 'supervisor_threshold', 'type': 'number', 'required': False, 'default': 0.75, 'description': 'Minimum supervisor confidence (0-1) before it may act; below that it escalates to the human'},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.agent_terminal',
		'class': 'AgentTerminal',
	},
	'website_change_assembler': {
		'description': 'Write finalized website content to the static site repo (human reviews and pushes).',
		'method': 'assemble',
		'params': [
			{'name': 'page_path', 'type': 'str', 'required': False, 'default': '/'},
			{'name': 'optimized_content', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'title_tag', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'meta_description', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.website_change_assembler',
		'class': 'WebsiteChangeAssembler',
	},
	# ── Social media capabilities ─────────────────────────────────────────────
	'social_trend_researcher': {
		'description': 'Research trending context for a social media post idea across platforms.',
		'method': 'research',
		'params': [
			{'name': 'idea', 'type': 'str', 'required': True},
			{'name': 'platforms', 'type': 'list', 'required': False, 'default': ['linkedin', 'twitter']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.social_trend_researcher',
		'class': 'SocialTrendResearcher',
	},
	'social_post_writer': {
		'description': 'Write a platform-specific social media post (LinkedIn, Twitter/X, Instagram).',
		'method': 'write',
		'params': [
			{'name': 'idea', 'type': 'str', 'required': True},
			{'name': 'platform', 'type': 'str', 'required': False, 'default': 'linkedin'},
			{'name': 'context', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'tone', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.social_post_writer',
		'class': 'SocialPostWriter',
	},
	# ── Documents ─────────────────────────────────────────────────────────────
	'document_generator': {
		'description': 'Generate a report, proposal, memo or presentation as docx, pdf, pptx or xlsx.',
		'method': 'generate',
		'params': [
			{'name': 'topic', 'type': 'str', 'required': True},
			{'name': 'format', 'type': 'str', 'required': False, 'default': 'docx'},
			{'name': 'doc_type', 'type': 'str', 'required': False, 'default': 'report'},
			{'name': 'context', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'output_path', 'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.document_generator',
		'class': 'DocumentGenerator',
	},
	# ── Daily brief ───────────────────────────────────────────────────────────
	'daily_brief': {
		'description': 'Generate a structured daily/weekly digest of news, market signals, and KB highlights.',
		'method': 'generate',
		'params': [
			{'name': 'date_str', 'type': 'date', 'required': False, 'default': '', 'description': 'Brief date (defaults to today)'},
			{'name': 'include_sections', 'type': 'list', 'required': False, 'default': []},
		],
		'deps': ['ai_engine', 'search_engine', 'market_signal_provider'],
		'module': 'capabilities.daily_brief',
		'class': 'DailyBrief',
	},
	'company_profile_generator': {
		'description': 'Generate all company KB markdown files from structured interview answers.',
		'method': 'generate',
		'params': [
			{'name': 'interview_answers', 'type': 'dict', 'required': True},
			{'name': 'preview', 'type': 'bool', 'required': False, 'default': False},
		],
		'deps': ['ai_engine', 'company_profile'],
		'module': 'capabilities.company_profile_generator',
		'class': 'CompanyProfileGenerator',
	},
	'meeting_notes_extractor': {
		'description': 'Extract decisions, action items, and follow-ups from meeting transcripts. Auto-creates tasks and calendar events.',
		'method': 'extract',
		'params': [
			{'name': 'transcript',        'type': 'text',   'required': True},
			{'name': 'meeting_title',     'type': 'string', 'required': False, 'default': ''},
			{'name': 'attendees',         'type': 'string', 'required': False, 'default': ''},
			{'name': 'meeting_date',      'type': 'string', 'required': False, 'default': ''},
			{'name': 'auto_create_tasks', 'type': 'bool',   'required': False, 'default': True},
		],
		'deps': ['ai_engine', 'company_profile'],
		'module': 'capabilities.meeting_notes_extractor',
		'class': 'MeetingNotesExtractor',
	},
	'pre_meeting_brief': {
		'description': 'Generate a pre-meeting brief: attendee profiles, relationship history, talking points, open action items.',
		'method': 'generate',
		'params': [
			{'name': 'attendees',         'type': 'string', 'required': True},
			{'name': 'meeting_purpose',   'type': 'string', 'required': False, 'default': ''},
			{'name': 'meeting_date',      'type': 'string', 'required': False, 'default': ''},
			{'name': 'duration_minutes',  'type': 'int',    'required': False, 'default': 60},
		],
		'deps': ['ai_engine', 'search_engine', 'company_profile'],
		'module': 'capabilities.pre_meeting_brief',
		'class': 'PreMeetingBrief',
	},
	'weekly_review_generator': {
		'description': 'Generate an executive weekly review aggregating RFP pipeline, tasks, calendar, and memory.',
		'method': 'generate',
		'params': [
			{'name': 'week_ending', 'type': 'string', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine', 'company_profile'],
		'module': 'capabilities.weekly_review_generator',
		'class': 'WeeklyReviewGenerator',
	},
	'memory_consolidator': {
		'description': 'Background memory consolidation: extract durable facts from recent activity into USER.md and MEMORY.md.',
		'method': 'consolidate',
		'params': [
			{'name': 'conversation',    'type': 'text', 'required': False, 'default': ''},
			{'name': 'force_full_scan', 'type': 'bool', 'required': False, 'default': False},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.memory_consolidator',
		'class': 'MemoryConsolidator',
	},
	'consulting_research_engine': {
		'description': (
			'McKinsey/BCG-grade research reports from Ollama models. '
			'8-stage pipeline: SCQA framing → MECE issue tree → evidence-first parallel gathering '
			'→ competing hypotheses testing → pyramid synthesis (self-consistency N=3) '
			'→ action title validation → G-Eval quality gate → two-layer output '
			'(executive summary + full analysis).'
		),
		'method': 'research',
		'params': [
			{'name': 'question',        'type': 'text',   'required': True,  'default': ''},
			{'name': 'industry',        'type': 'text',   'required': False, 'default': ''},
			{'name': 'company_context', 'type': 'text',   'required': False, 'default': ''},
			{'name': 'report_type',     'type': 'select', 'required': False, 'default': 'strategy',
			 'options': ['strategy', 'market', 'competitive', 'operational', 'technology', 'ma']},
			{'name': 'output_format',   'type': 'select', 'required': False, 'default': 'both',
			 'options': ['both', 'executive', 'full']},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.consulting_research_engine',
		'class': 'ConsultingResearchEngine',
	},
	'long_form_document_engine': {
		'description': (
			'Generates 50,000–200,000-word (100–400+ page) documents of consulting-grade quality. '
			'Architecture: hierarchical outline planning → LaTeX-style two-pass exhibit numbering '
			'→ serial section generation (rolling context + entity-state consistency) '
			'→ cross-reference token resolution → ToC assembly → optional Pandoc PDF render. '
			'Supports Mermaid diagrams, GFM tables, and self-consistency N=3 for key sections.'
		),
		'method': 'generate',
		'params': [
			{'name': 'topic',           'type': 'text',   'required': True,  'default': ''},
			{'name': 'document_type',   'type': 'select', 'required': False, 'default': 'report',
			 'options': ['report', 'whitepaper', 'proposal', 'strategy']},
			{'name': 'target_audience', 'type': 'text',   'required': False, 'default': ''},
			{'name': 'context',         'type': 'textarea', 'required': False, 'default': ''},
			{'name': 'target_pages',    'type': 'number', 'required': False, 'default': 50},
			{'name': 'sections_hint',   'type': 'text',   'required': False, 'default': ''},
			{'name': 'render_pdf',      'type': 'checkbox', 'required': False, 'default': False},
			{'name': 'render_docx',     'type': 'checkbox', 'required': False, 'default': False},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.long_form_document_engine',
		'class': 'LongFormDocumentEngine',
	},
	'web_fetcher': {
		'description': 'Fetch a URL and return clean extracted text, page title, word count, and outbound links. Supports CSS selector targeting for focused extraction.',
		'method': 'fetch',
		'params': [
			{'name': 'url', 'type': 'str', 'required': True, 'description': 'URL to fetch'},
			{'name': 'extract_text', 'type': 'bool', 'required': False, 'default': True, 'description': 'Use trafilatura to extract clean article text (ignored when selector is set)'},
			{'name': 'selector', 'type': 'str', 'required': False, 'default': '', 'description': 'CSS selector; if provided, extract only matching elements instead of full-page text'},
		],
		'deps': [],
		'module': 'tools.web_fetch',
		'class': 'WebFetcher',
	},
	'web_crawler': {
		'description': 'BFS web crawler that fetches pages starting from a seed URL, extracts title and text content, and follows links up to a configurable page limit.',
		'method': 'crawl',
		'params': [
			{'name': 'seed_url', 'type': 'str', 'required': True, 'description': 'Starting URL for the crawl'},
			{'name': 'max_pages', 'type': 'int', 'required': False, 'default': 5, 'description': 'Maximum number of pages to fetch'},
			{'name': 'same_domain', 'type': 'bool', 'required': False, 'default': True, 'description': 'Restrict crawl to the same domain as seed_url'},
		],
		'deps': [],
		'module': 'tools.web_crawler',
		'class': 'WebCrawler',
	},
	'news_searcher': {
		'description': 'Search recent news articles via DuckDuckGo, filtered to a rolling time window.',
		'method': 'search',
		'params': [
			{'name': 'query', 'type': 'str', 'required': True, 'description': 'News search query string'},
			{'name': 'max_results', 'type': 'int', 'required': False, 'default': 10, 'description': 'Maximum number of raw results to fetch from DuckDuckGo'},
			{'name': 'days_back', 'type': 'int', 'required': False, 'default': 7, 'description': 'Only return articles published within this many days'},
		],
		'deps': [],
		'module': 'tools.news_search',
		'class': 'NewsSearcher',
	},
	'arxiv_searcher': {
		'description': 'Search arXiv for academic papers by query string, with optional category filtering and sort order.',
		'method': 'search',
		'params': [
			{'name': 'query', 'type': 'str', 'required': True, 'description': 'Search terms to look up on arXiv'},
			{'name': 'max_results', 'type': 'int', 'required': False, 'default': 10, 'description': 'Maximum number of papers to return'},
			{'name': 'sort_by', 'type': 'str', 'required': False, 'default': 'relevance', 'description': "Sort order: 'relevance', 'date', or 'citations'"},
			{'name': 'categories', 'type': 'list', 'required': False, 'default': [], 'description': "arXiv category filters, e.g. ['cs.LG', 'stat.ML']"},
		],
		'deps': [],
		'module': 'tools.arxiv_search',
		'class': 'ArxivSearcher',
	},
	'sec_edgar_tool': {
		'description': 'Search SEC EDGAR for company filings (10-K, 10-Q, 8-K, etc.) and retrieve structured XBRL company facts including recent financials.',
		'method': 'search_filings',
		'params': [
			{'name': 'company', 'type': 'str', 'required': True, 'description': 'Company name to search for in SEC EDGAR'},
			{'name': 'form_type', 'type': 'str', 'required': False, 'default': '10-K', 'description': 'SEC form type (e.g. 10-K, 10-Q, 8-K)'},
			{'name': 'max_results', 'type': 'int', 'required': False, 'default': 5, 'description': 'Maximum number of filings to return'},
		],
		'deps': [],
		'module': 'tools.sec_edgar',
		'class': 'SECEdgarTool',
	},
	'pdf_extractor': {
		'description': 'Extract text and metadata from a PDF given a local file path or URL. Supports page range and max_pages limits.',
		'method': 'extract',
		'params': [
			{'name': 'source', 'type': 'str', 'required': True, 'description': 'Local file path or HTTP/HTTPS URL to a PDF file'},
			{'name': 'max_pages', 'type': 'int', 'required': False, 'default': 0, 'description': 'Maximum pages to extract; 0 means all pages'},
			{'name': 'page_range', 'type': 'str', 'required': False, 'default': '', 'description': 'Page range to extract, e.g. "1-5" or "3" (1-indexed); overrides max_pages'},
		],
		'deps': [],
		'module': 'tools.pdf_extractor',
		'class': 'PDFExtractor',
	},
	'excel_reader': {
		'description': 'Read .xlsx and .csv files, returning headers and row data per sheet with optional sheet filtering and row limit.',
		'method': 'read',
		'params': [
			{'name': 'file_path', 'type': 'str', 'required': True, 'description': 'Absolute or relative path to the .xlsx or .csv file.'},
			{'name': 'sheet_name', 'type': 'str', 'required': False, 'default': '', 'description': 'Sheet name to read (xlsx only). Empty string reads all sheets.'},
			{'name': 'max_rows', 'type': 'int', 'required': False, 'default': 500, 'description': 'Maximum rows to return per sheet.'},
		],
		'deps': [],
		'module': 'tools.excel_reader',
		'class': 'ExcelReader',
	},
	'file_writer': {
		'description': 'Read, write, list, and delete files on the local filesystem using stdlib pathlib only.',
		'method': 'write',
		'params': [
			{'name': 'file_path', 'type': 'str', 'required': True, 'description': 'Destination file path to write.'},
			{'name': 'content', 'type': 'str', 'required': True, 'description': 'Text content to write to the file.'},
			{'name': 'mode', 'type': 'str', 'required': False, 'default': 'w', 'description': "File open mode: 'w' (overwrite) or 'a' (append)."},
			{'name': 'create_dirs', 'type': 'bool', 'required': False, 'default': True, 'description': 'Create parent directories if they do not exist.'},
		],
		'deps': [],
		'module': 'tools.file_writer',
		'class': 'FileWriter',
	},
	'whisper_transcriber': {
		'description': 'Transcribe audio/video files to text using OpenAI Whisper, returning full transcript, detected language, timestamped segments, and duration.',
		'method': 'transcribe',
		'params': [
			{'name': 'file_path', 'type': 'str', 'required': True, 'description': 'Path to the audio or video file to transcribe'},
			{'name': 'language', 'type': 'str', 'required': False, 'default': '', 'description': 'BCP-47 language code to force (e.g. "en", "fr"). Empty string lets Whisper auto-detect.'},
			{'name': 'model_size', 'type': 'str', 'required': False, 'default': 'base', 'description': 'Whisper model size: tiny, base, small, medium, large'},
		],
		'deps': [],
		'module': 'tools.whisper_transcribe',
		'class': 'WhisperTranscriber',
	},
	'python_executor': {
		'description': 'Execute arbitrary Python code in an isolated subprocess and return stdout, stderr, returncode, and timing.',
		'method': 'execute',
		'params': [
			{'name': 'code', 'type': 'str', 'required': True, 'description': 'Python source code to execute'},
			{'name': 'timeout', 'type': 'int', 'required': False, 'default': 30, 'description': 'Max execution time in seconds before killing the subprocess'},
		],
		'deps': [],
		'module': 'tools.python_executor',
		'class': 'PythonExecutor',
	},
	'app_demo': {
		'description': 'Autonomous full-app demo à la Sidekick: explore the repo/platform inventory, identify the moat, plan screens, record each scene driving the real UI, narrate with selectable local TTS engines (edge-tts/gTTS/pyttsx3/say/espeak), stitch a captioned+narrated mp4, and build a guide artifact.',
		'method': 'execute',
		'params': [
			{'name': 'goal', 'type': 'str', 'required': False, 'default': '', 'description': 'What the demo should prove, in one sentence'},
			{'name': 'base_url', 'type': 'str', 'required': False, 'default': 'http://127.0.0.1:5111', 'description': 'Running app base URL to record'},
			{'name': 'max_scenes', 'type': 'int', 'required': False, 'default': 5, 'description': 'Scene count (2-10)'},
			{'name': 'tts_engine', 'type': 'str', 'required': False, 'default': '', 'description': 'TTS engine: edge-tts|gtts|pyttsx3|say|espeak-ng|espeak (auto-detects; THUON_TTS_ENGINE env also honored)'},
			{'name': 'project_id', 'type': 'str', 'required': False, 'default': '', 'description': 'Save the guide artifact into this project'},
			{'name': 'voice', 'type': 'str', 'required': False, 'default': '', 'description': 'TTS voice name (engine-dependent)'},
			{'name': 'duration_s', 'type': 'number', 'required': False, 'default': 7, 'description': 'Seconds recorded per scene'},
			{'name': 'scenes_json', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional edited shot list as JSON [{url,actions,caption,voiceover}] overriding the auto-plan'},
			{'name': 'parallel', 'type': 'str', 'required': False, 'default': 'true', 'description': 'Record scenes concurrently (true|false)'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.app_demo',
		'class': 'AppDemo',
	},
	'zoom_meetings': {
		'description': 'Two-way Zoom connector: list/create/get/delete meetings (join_url returned) and list cloud recordings, via server-to-server OAuth (THUON_ZOOM_ACCOUNT_ID/CLIENT_ID/CLIENT_SECRET) or a preset access token.',
		'method': 'list_meetings',
		'params': [
			{'name': 'user_id', 'type': 'str', 'required': False, 'default': 'me', 'description': 'Zoom user id (me = token owner)'},
			{'name': 'type', 'type': 'str', 'required': False, 'default': 'scheduled', 'description': 'scheduled|live|upcoming'},
			{'name': 'page_size', 'type': 'int', 'required': False, 'default': 30, 'description': 'Page size (1-300)'},
		],
		'deps': [],
		'connector': {'substrate': 'vendor-api', 'apps': ['zoom-meetings']},
		'module': 'capabilities.connectors',
		'class': 'ZoomCap',
	},

	'webhook_trigger': {
		'description': 'Webhook trigger node: in a pipeline the runner injects the incoming payload (workflow inputs, populated by POST /api/webhooks/<pipeline>) as this step result. Params: secret (optional X-Thuon-Webhook-Secret header check), respond (result|immediate).',
		'method': 'receive',
		'params': [
			{'name': 'secret', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional shared secret required in X-Thuon-Webhook-Secret header'},
			{'name': 'respond', 'type': 'str', 'required': False, 'default': 'result', 'description': 'result = respond with run output; immediate = 202 ack, run in background'},
		],
		'deps': [],
		'module': 'capabilities.flow_control',
		'class': 'WebhookTriggerCap',
	},
	'http_request': {
		'description': 'Generic HTTP node (n8n-style): any method against any URL with headers/body, returns status_code, headers, body and parsed JSON.',
		'method': 'request',
		'params': [
			{'name': 'method', 'type': 'str', 'required': False, 'default': 'GET', 'description': 'GET|POST|PUT|PATCH|DELETE|HEAD'},
			{'name': 'url', 'type': 'str', 'required': True, 'default': '', 'description': 'Target URL'},
			{'name': 'headers', 'type': 'str', 'required': False, 'default': '{}', 'description': 'JSON object of headers'},
			{'name': 'body', 'type': 'str', 'required': False, 'default': '', 'description': 'Request body (sent as-is)'},
			{'name': 'timeout_s', 'type': 'int', 'required': False, 'default': 30, 'description': 'Timeout seconds (1-300)'},
		],
		'deps': [],
		'module': 'capabilities.core_nodes',
		'class': 'HttpRequestCap',
	},
	'code_node': {
		'description': 'Python code node: runs trusted code in a subprocess (restricted builtins, timeout). Code reads `input` and sets `output`; returns output + captured stdout.',
		'method': 'run',
		'params': [
			{'name': 'code', 'type': 'textarea', 'required': True, 'default': '', 'description': 'Python code; set output = <value>'},
			{'name': 'input', 'type': 'str', 'required': False, 'default': '', 'description': 'JSON object passed as `input`'},
			{'name': 'timeout_s', 'type': 'int', 'required': False, 'default': 30, 'description': 'Timeout seconds (1-300)'},
			{'name': 'language', 'type': 'str', 'required': False, 'default': 'python', 'description': 'python only'},
		],
		'deps': [],
		'module': 'capabilities.core_nodes',
		'class': 'CodeNodeCap',
	},
	'loop_items': {
		'description': 'Loop split node: slice a list into batches (items accepts a list or JSON/Python-literal string, e.g. {steps.source.items}). For per-item repetition use the step for_each field.',
		'method': 'batch',
		'params': [
			{'name': 'items', 'type': 'str', 'required': False, 'default': '', 'description': 'List, or JSON/Python-literal string of a list'},
			{'name': 'batch_size', 'type': 'int', 'required': False, 'default': 1, 'description': 'Items per batch (1-1000)'},
			{'name': 'from_index', 'type': 'int', 'required': False, 'default': 0, 'description': 'Start index for paging batches'},
		],
		'deps': [],
		'module': 'capabilities.core_nodes',
		'class': 'LoopItemsCap',
	},
	'merge_items': {
		'description': 'Merge two item lists: append, combine-by-position (dict merge), or dedupe (by key field or whole item).',
		'method': 'combine',
		'params': [
			{'name': 'a', 'type': 'str', 'required': False, 'default': '', 'description': 'First list (or {steps.x.items})'},
			{'name': 'b', 'type': 'str', 'required': False, 'default': '', 'description': 'Second list (or {steps.y.items})'},
			{'name': 'mode', 'type': 'str', 'required': False, 'default': 'append', 'description': 'append|combine|dedupe'},
			{'name': 'key', 'type': 'str', 'required': False, 'default': '', 'description': 'Field for dedupe identity'},
		],
		'deps': [],
		'module': 'capabilities.core_nodes',
		'class': 'MergeItemsCap',
	},
	'wait_node': {
		'description': 'Timed wait step: pauses the pipeline for the given seconds (0-86400), then continues.',
		'method': 'pause',
		'params': [
			{'name': 'seconds', 'type': 'number', 'required': False, 'default': 0, 'description': 'Seconds to wait'},
		],
		'deps': [],
		'module': 'capabilities.core_nodes',
		'class': 'WaitNodeCap',
	},
	'human_approval': {
		'description': 'Human-in-the-loop approval node: pauses the flow until a person approves/rejects at /api/approvals (timeout_s=0 waits indefinitely; on_timeout decides after a timeout).',
		'method': 'request',
		'params': [
			{'name': 'message', 'type': 'str', 'required': False, 'default': '', 'description': 'Shown to the approver'},
			{'name': 'timeout_s', 'type': 'int', 'required': False, 'default': 0, 'description': 'Seconds to wait (0 = indefinitely, max 7 days)'},
			{'name': 'on_timeout', 'type': 'str', 'required': False, 'default': 'reject', 'description': 'reject|approve'},
			{'name': 'approvers', 'type': 'str', 'required': False, 'default': '', 'description': 'Comma-separated approver names for multi-approval'},
			{'name': 'policy', 'type': 'str', 'required': False, 'default': 'single', 'description': 'single|sequential|parallel|first_response'},
		],
		'deps': [],
		'module': 'capabilities.flow_control',
		'class': 'HumanApprovalCap',
	},
	'sub_workflow': {
		'description': 'Run another saved pipeline as a single step (inputs as JSON object). Nesting up to 5 deep; the runner intercepts this capability in pipelines.',
		'method': 'run',
		'params': [
			{'name': 'pipeline', 'type': 'str', 'required': True, 'default': '', 'description': 'Saved pipeline name (data/pipelines/<name>.yaml)'},
			{'name': 'inputs', 'type': 'str', 'required': False, 'default': '', 'description': 'JSON object of workflow inputs for the sub-pipeline'},
		],
		'deps': [],
		'module': 'capabilities.sub_workflow',
		'class': 'SubWorkflowCap',
	},

	'poll_source': {
		'description': 'Polling source node: GET a URL and report whether the payload changed (sha256 vs last_hash). Pair with a schedule; prefer webhook triggers where the source offers push.',
		'method': 'poll',
		'params': [
			{'name': 'url', 'type': 'str', 'required': True, 'default': '', 'description': 'URL to poll'},
			{'name': 'headers', 'type': 'str', 'required': False, 'default': '{}', 'description': 'JSON object of headers'},
			{'name': 'last_hash', 'type': 'str', 'required': False, 'default': '', 'description': 'Previous poll hash (from an earlier poll_source result)'},
			{'name': 'timeout_s', 'type': 'int', 'required': False, 'default': 30, 'description': 'Timeout seconds (1-300)'},
		],
		'deps': [],
		'module': 'capabilities.core_nodes',
		'class': 'PollSourceCap',
	},
	'transform': {
		'description': 'Utility transforms (Zapier Formatter-style): text ops (trim/upper/lower/split/join/replace/extract), date ops (format/add_days/weekday/epoch), list ops (sort/reverse/unique/pluck/filter_eq/take).',
		'method': 'text',
		'params': [
			{'name': 'value', 'type': 'str', 'required': False, 'default': '', 'description': 'Input value (or {steps.x.<key>})'},
			{'name': 'op', 'type': 'str', 'required': False, 'default': 'trim', 'description': 'Operation for the chosen method'},
			{'name': 'pattern', 'type': 'str', 'required': False, 'default': '', 'description': 'Regex (extract), strftime format (dates), or key-field value (filter_eq/take count)'},
			{'name': 'replacement', 'type': 'str', 'required': False, 'default': '', 'description': 'Replacement text for replace'},
			{'name': 'sep', 'type': 'str', 'required': False, 'default': ',', 'description': 'Separator for split/join'},
		],
		'deps': [],
		'module': 'capabilities.core_nodes',
		'class': 'TransformCap',
	},
	'data_table': {
		'description': 'Flow-native data tables: named key->JSON tables in SQLite for lookups, dedupe markers and counters between runs.',
		'method': 'put',
		'params': [
			{'name': 'table', 'type': 'str', 'required': True, 'default': '', 'description': 'Table name (letters/digits/underscore)'},
			{'name': 'key', 'type': 'str', 'required': True, 'default': '', 'description': 'Row key'},
			{'name': 'data', 'type': 'str', 'required': False, 'default': '', 'description': 'JSON value to store'},
		],
		'deps': [],
		'module': 'capabilities.data_table',
		'class': 'DataTableCap',
	},

	'ai_agent': {
		'description': 'In-flow AI agent node: bounded JSON-action loop calling allow-listed capability tools, returning result + memory scratchpad. Needs the ai_engine dep.',
		'method': 'run',
		'params': [
			{'name': 'task', 'type': 'str', 'required': True, 'default': '', 'description': 'Task for the agent'},
			{'name': 'tools', 'type': 'str', 'required': False, 'default': '', 'description': 'Comma-separated capability names the agent may call'},
			{'name': 'max_steps', 'type': 'int', 'required': False, 'default': 5, 'description': 'Max model/tool turns (1-20)'},
			{'name': 'memory', 'type': 'str', 'required': False, 'default': '', 'description': 'Scratchpad carried in from an earlier agent node'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.ai_agent',
		'class': 'AiAgentCap',
	},
	'browser_automation': {
		'description': 'Browser RPA-lite node: drive Chromium through click/fill/press/scroll/wait actions on any URL; returns final URL, title, visible text and the input journal.',
		'method': 'act',
		'params': [
			{'name': 'url', 'type': 'str', 'required': True, 'default': '', 'description': 'Target URL'},
			{'name': 'actions', 'type': 'str', 'required': False, 'default': '', 'description': 'JSON list of actions [{type,selector,text,ms,key}]'},
			{'name': 'headless', 'type': 'str', 'required': False, 'default': 'true', 'description': 'true|false'},
			{'name': 'timeout_s', 'type': 'int', 'required': False, 'default': 60, 'description': 'Timeout seconds (5-600)'},
		],
		'deps': [],
		'module': 'capabilities.browser_automation',
		'class': 'BrowserAutomationCap',
	},
	'chat_trigger': {
		'description': 'Chat trigger node: payload injected by the runner from workflow inputs; in production POST /api/chat-triggers/<pipeline> with {message} starts the flow.',
		'method': 'receive',
		'params': [
			{'name': 'message', 'type': 'str', 'required': False, 'default': '', 'description': 'Seed message (usually overridden by the POST body)'},
		],
		'deps': [],
		'module': 'capabilities.flow_control',
		'class': 'ChatTriggerCap',
	},
	'form_trigger': {
		'description': 'Form trigger node: payload injected by the runner from workflow inputs; a generated form at /api/forms/<pipeline> collects {input.*} fields and submits them.',
		'method': 'receive',
		'params': [
			{'name': 'form_id', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional form identifier label'},
		],
		'deps': [],
		'module': 'capabilities.flow_control',
		'class': 'FormTriggerCap',
	},

	'desktop_automation': {
		'description': 'Desktop RPA node via cua-driver: optionally launch an app (name or bundle id), then execute raw cua tool calls [{tool,args}] in order (get_window_state/click/type_text/hotkey...).',
		'method': 'act',
		'params': [
			{'name': 'app', 'type': 'str', 'required': False, 'default': '', 'description': 'App name or bundle id to launch first'},
			{'name': 'actions', 'type': 'str', 'required': False, 'default': '', 'description': 'JSON list of {tool,args} cua-driver calls'},
			{'name': 'timeout_s', 'type': 'int', 'required': False, 'default': 120, 'description': 'Per-call timeout seconds (5-600)'},
		],
		'deps': [],
		'module': 'capabilities.desktop_automation',
		'class': 'DesktopAutomationCap',
	},

	'situation_picture': {
		'description': 'Fused situation picture + advisory learning: aggregates approvals, failed runs, due schedules, overdue tasks, unconfigured connectors and waiting terminals into prioritised advisories (deduped, acceptance-tracked).',
		'method': 'build',
		'params': [
			{'name': 'window_hours', 'type': 'int', 'required': False, 'default': 24, 'description': 'Schedule lookahead window in hours'},
		],
		'deps': [],
		'module': 'capabilities.situation_picture',
		'class': 'SituationPictureCap',
	},
	'action_extract': {
		'description': 'Action compiler: extract structured actions, decisions and commitments from free text (LLM when available, deterministic heuristics offline).',
		'method': 'extract',
		'params': [
			{'name': 'text', 'type': 'textarea', 'required': True, 'default': '', 'description': 'Transcript or notes text'},
			{'name': 'assignees', 'type': 'str', 'required': False, 'default': '', 'description': 'Known assignee names (comma-separated)'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.action_extract',
		'class': 'ActionExtractCap',
	},
	'decision_log': {
		'description': 'Decision log with probability forecasts: log decisions with forecast %, resolve outcomes, read calibration (Brier score + buckets).',
		'method': 'log',
		'params': [
			{'name': 'decision', 'type': 'str', 'required': True, 'default': '', 'description': 'The decision / predicted outcome'},
			{'name': 'forecast_pct', 'type': 'number', 'required': False, 'default': 50, 'description': 'Forecast probability 0-100'},
			{'name': 'rationale', 'type': 'str', 'required': False, 'default': '', 'description': 'Why this forecast'},
			{'name': 'context', 'type': 'str', 'required': False, 'default': '', 'description': 'Context notes'},
		],
		'deps': [],
		'module': 'capabilities.decision_log',
		'class': 'DecisionLogCap',
	},
	'news_radar': {
		'description': 'RSS/Atom radar: fetch and digest feeds into deduped, date-sorted headlines for briefings.',
		'method': 'digest',
		'params': [
			{'name': 'feeds', 'type': 'str', 'required': False, 'default': '', 'description': 'Comma/newline-separated feed URLs (defaults to HN/Ars/Vege)'},
			{'name': 'max_items', 'type': 'int', 'required': False, 'default': 20, 'description': 'Max digest items'},
		],
		'deps': [],
		'module': 'capabilities.radars',
		'class': 'NewsRadarCap',
	},
	'subscription_radar': {
		'description': 'Detect subscriptions/renewals/price changes from Gmail and report vendor, amount and date cues.',
		'method': 'scan',
		'params': [
			{'name': 'max_messages', 'type': 'int', 'required': False, 'default': 10, 'description': 'Max messages to scan (1-25)'},
		],
		'deps': [],
		'module': 'capabilities.radars',
		'class': 'SubscriptionRadarCap',
	},
	'vault_export': {
		'description': 'Export decisions and recent runs into an Obsidian vault as Obsidian-flavoured markdown with wikilinks.',
		'method': 'export',
		'params': [
			{'name': 'vault_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Vault root (defaults to ~/src/pjs/work_docs if present)'},
			{'name': 'include_decisions', 'type': 'str', 'required': False, 'default': 'true', 'description': 'true|false'},
			{'name': 'limit', 'type': 'int', 'required': False, 'default': 100, 'description': 'Max decisions exported'},
		],
		'deps': [],
		'module': 'capabilities.productivity',
		'class': 'VaultExportCap',
	},
	'usage_stats': {
		'description': 'Per-capability usage rollups (count, errors, avg elapsed) over persisted capability runs.',
		'method': 'summary',
		'params': [
			{'name': 'window_days', 'type': 'int', 'required': False, 'default': 30, 'description': 'Lookback window in days'},
		],
		'deps': [],
		'module': 'capabilities.productivity',
		'class': 'UsageStatsCap',
	},
	'hybrid_search': {
		'description': 'Hybrid KB search: fuses the BM25 knowledge index with vector search via reciprocal rank fusion.',
		'method': 'search',
		'params': [
			{'name': 'query', 'type': 'str', 'required': True, 'default': '', 'description': 'Search query'},
			{'name': 'top_k', 'type': 'int', 'required': False, 'default': 10, 'description': 'Results (1-50)'},
			{'name': 'collection', 'type': 'str', 'required': False, 'default': 'default', 'description': 'Vector collection name'},
		],
		'deps': [],
		'module': 'capabilities.productivity',
		'class': 'HybridSearchCap',
	},

	'telegram_notify': {
		'description': 'Telegram bot notifications: send messages and approval requests with Approve/Reject inline buttons (decisions land via /api/telegram/webhook). Env: THUON_TELEGRAM_BOT_TOKEN, THUON_TELEGRAM_CHAT_ID.',
		'method': 'notify',
		'params': [
			{'name': 'message', 'type': 'str', 'required': True, 'default': '', 'description': 'Message text'},
			{'name': 'chat_id', 'type': 'str', 'required': False, 'default': '', 'description': 'Target chat id (defaults to THUON_TELEGRAM_CHAT_ID)'},
		],
		'deps': [],
		'module': 'capabilities.telegram_notify',
		'class': 'TelegramNotifyCap',
	},
	'travel_brief': {
		'description': 'Gather a live travel brief for a destination (weather forecast, currency/capital/population, sights, Wikipedia overview, passport visa note) from keyless public APIs; the compile method formats caller-supplied calendar events instead.',
		'method': 'brief',
		'params': [
			{'name': 'place', 'type': 'str', 'required': True, 'default': '', 'description': 'Destination place (city/region/country)'},
			{'name': 'days', 'type': 'int', 'required': False, 'default': 3, 'description': 'Forecast days (1-7)'},
			{'name': 'passport', 'type': 'str', 'required': False, 'default': '', 'description': 'Passport country alpha-3 (KEN), alpha-2 (KE) or name, for the visa note'},
		],
		'deps': ['open-meteo', 'countriesnow', 'nominatim', 'wikipedia'],
		'module': 'capabilities.productivity',
		'class': 'TravelBriefCap',
	},

	'whatsapp': {
		'description': 'WhatsApp messaging via the official Meta Cloud API: send text messages to phone numbers (THUON_WHATSAPP_TOKEN, THUON_WHATSAPP_PHONE_ID). Inbound events arrive at /api/whatsapp/webhook (HMAC-verified, fail-closed without THUON_WHATSAPP_APP_SECRET).',
		'method': 'send_text',
		'params': [
			{'name': 'to', 'type': 'str', 'required': True, 'default': '', 'description': 'Recipient phone number (E.164, + optional)'},
			{'name': 'message', 'type': 'str', 'required': True, 'default': '', 'description': 'Message text (max 4096 chars)'},
		],
		'deps': [],
		'module': 'capabilities.whatsapp',
		'class': 'WhatsAppCap',
		'connector': {'substrate': 'vendor-api', 'apps': ['whatsapp']},
	},
	'google_chat': {
		'description': 'Google Chat messaging via incoming webhooks: post text to a space (THUON_GOOGLE_CHAT_WEBHOOK_URL), optionally threaded via thread_key.',
		'method': 'send',
		'params': [
			{'name': 'message', 'type': 'str', 'required': True, 'default': '', 'description': 'Message text'},
			{'name': 'thread_key', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional thread key to post into an existing thread'},
		],
		'deps': [],
		'module': 'capabilities.google_chat',
		'class': 'GoogleChatCap',
		'connector': {'substrate': 'vendor-api', 'apps': ['google-chat']},
	},
	'imessage': {
		'description': 'iMessage on macOS only: send via the Messages app and read recent messages from the local chat.db (read-only, Full Disk Access). Structured unsupported error on other platforms.',
		'method': 'send',
		'params': [
			{'name': 'to', 'type': 'str', 'required': True, 'default': '', 'description': 'Recipient handle (phone number or email)'},
			{'name': 'message', 'type': 'str', 'required': True, 'default': '', 'description': 'Message text'},
		],
		'deps': [],
		'module': 'capabilities.imessage',
		'class': 'IMessageCap',
		'connector': {'substrate': 'builtin', 'apps': ['imessage']},
	},
	'discord_bot': {
		'description': 'Discord bot messaging: post text to a channel via the bot API (THUON_DISCORD_BOT_TOKEN).',
		'method': 'send',
		'params': [
			{'name': 'channel_id', 'type': 'str', 'required': True, 'default': '', 'description': 'Discord channel id'},
			{'name': 'message', 'type': 'str', 'required': True, 'default': '', 'description': 'Message text (max 2000 chars)'},
		],
		'deps': [],
		'module': 'capabilities.discord_bot',
		'class': 'DiscordBotCap',
		'connector': {'substrate': 'vendor-api', 'apps': ['discord']},
	},

	'voice': {
		'description': 'Unified voice: speak text with the pluggable TTS engines (core.tts auto-detect) and transcribe audio files locally-first (Cohere Nano via core.transcribe, openai-whisper fallback).',
		'method': 'speak',
		'params': [
			{'name': 'text', 'type': 'str', 'required': True, 'default': '', 'description': 'Text to speak (max 2000 chars)'},
			{'name': 'engine', 'type': 'str', 'required': False, 'default': '', 'description': 'TTS engine: edge-tts|gtts|pyttsx3|say|espeak-ng|espeak (auto-detects)'},
			{'name': 'voice', 'type': 'str', 'required': False, 'default': '', 'description': 'TTS voice name (engine-dependent)'},
			{'name': 'rate', 'type': 'int', 'required': False, 'default': 0, 'description': 'Speech rate offset (engine-dependent)'},
		],
		'deps': [],
		'module': 'capabilities.voice',
		'class': 'VoiceCap',
	},
	'system_optimize': {
		'description': 'Cross-platform laptop audit (memory, disk, battery, top processes, cache sizes) and safe optimization planning; purge_caches is dry-run by default and allowlist-scoped to regenerable cache dirs.',
		'method': 'audit',
		'params': [],
		'deps': [],
		'module': 'capabilities.system_optimize',
		'class': 'SystemOptimizeCap',
	},
	'wearable_events': {
		'description': 'Wearable micro-interaction events (watch/phone companions POST to /api/wearables/events): list/clear stored events and combined status. Event actions (capture/approve/dictate) execute at ingest.',
		'method': 'list_events',
		'params': [
			{'name': 'limit', 'type': 'int', 'required': False, 'default': 20, 'description': 'Max events to return (1-200)'},
		],
		'deps': [],
		'module': 'capabilities.wearables',
		'class': 'WearableEventsCap',
	},
	'finance_intelligence': {
		'description': 'Deterministic personal-finance intelligence over user-supplied JSON: budget burn/runway/anomalies (default), portfolio weights, net worth. Informational only, never advice.',
		'method': 'budget',
		'params': [
			{'name': 'transactions', 'type': 'str', 'required': True, 'default': '', 'description': 'JSON list of {date, amount, category, merchant}'},
			{'name': 'balance', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional current balance for runway calculation'},
		],
		'deps': [],
		'module': 'capabilities.finance_intelligence',
		'class': 'FinanceIntelligenceCap',
	},

	'extract_to_table': {
		'description': 'General text -> structured rows -> spreadsheet extraction: M-Pesa SMS parser, key/value and CSV/TSV parsers, LLM extraction when an engine is available; writes CSV/XLSX under data/exports/. Compose after imessage.query or clip/import ingestion.',
		'method': 'extract',
		'params': [
			{'name': 'text', 'type': 'str', 'required': True, 'default': '', 'description': 'Free text, M-Pesa messages (one per line), key/value blocks, or CSV/TSV'},
			{'name': 'kind', 'type': 'str', 'required': False, 'default': 'generic', 'description': 'generic | mpesa | receipt'},
			{'name': 'schema', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional comma-separated output columns for LLM extraction'},
			{'name': 'output', 'type': 'str', 'required': False, 'default': 'xlsx', 'description': 'xlsx | csv | both | none (rows only)'},
			{'name': 'filename', 'type': 'str', 'required': False, 'default': 'extract', 'description': 'Spreadsheet basename (timestamp appended)'},
		],
		'deps': [],
		'module': 'capabilities.extract_to_table',
		'class': 'ExtractToTableCap',
	},

	'bookmark_import': {
		'description': 'Import Chrome bookmarks and fetch the pages they point to into the KB (BM25 + vectors): resumable bulk import with folder filters, dead-link failures recorded, dry-run available.',
		'method': 'import_bookmarks',
		'params': [
			{'name': 'file_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Chrome Bookmarks JSON path (defaults to the Default profile)'},
			{'name': 'limit', 'type': 'int', 'required': False, 'default': 0, 'description': 'Max bookmarks to process (0 = all matched)'},
			{'name': 'folder', 'type': 'str', 'required': False, 'default': '', 'description': 'Only bookmarks whose folder path contains this substring'},
			{'name': 'fetch_content', 'type': 'str', 'required': False, 'default': 'true', 'description': 'true = fetch page text; false = metadata only'},
			{'name': 'concurrency', 'type': 'int', 'required': False, 'default': 4, 'description': 'Parallel fetches (1-8)'},
			{'name': 'dry_run', 'type': 'str', 'required': False, 'default': 'false', 'description': 'true = list matches without fetching or writing'},
		],
		'deps': [],
		'module': 'capabilities.bookmark_import',
		'class': 'BookmarkImportCap',
	},

	'directory_import': {
		'description': 'Import a whole directory tree (Obsidian vault, iCloud Notes export, document folders) into the KB: extracts md/txt/docx/pdf/xlsx/pptx text, stores normalized markdown under company/imports/<label>/, BM25 + vector indexed. Resumable, dry-run countable.',
		'method': 'import_directory',
		'params': [
			{'name': 'path', 'type': 'str', 'required': True, 'default': '', 'description': 'Directory to import'},
			{'name': 'include', 'type': 'str', 'required': False, 'default': '', 'description': 'Comma-separated suffixes (default md,txt,docx,pdf,xlsx,pptx)'},
			{'name': 'label', 'type': 'str', 'required': False, 'default': 'import', 'description': 'Subdirectory label under company/imports/'},
			{'name': 'limit', 'type': 'int', 'required': False, 'default': 0, 'description': 'Max files to process (0 = all matched)'},
			{'name': 'dry_run', 'type': 'str', 'required': False, 'default': 'false', 'description': 'true = count files/words/chunks without writing'},
		],
		'deps': [],
		'module': 'capabilities.directory_import',
		'class': 'DirectoryImportCap',
	},

	'image_index': {
		'description': 'Index images/drawings: OCR + metadata sidecars into the KB (text-searchable) and CLIP visual embeddings for semantic image search (text->image and image->image).',
		'method': 'index_image',
		'params': [
			{'name': 'file_path', 'type': 'str', 'required': True, 'default': '', 'description': 'Image file to index (png/jpg/gif/webp/bmp/tif/svg)'},
			{'name': 'label', 'type': 'str', 'required': False, 'default': 'images', 'description': 'Import label under company/imports/<label>/images/'},
			{'name': 'caption', 'type': 'str', 'required': False, 'default': 'true', 'description': 'true = vision-caption the image into its sidecar (qwen2.5vl:3b, ~20s/image); false = OCR+CLIP only'},
		],
		'deps': [],
		'module': 'capabilities.image_index',
		'class': 'ImageIndexCap',
	},

	'narration_edit': {
		'description': 'Automatic punch-and-roll narration editing (offline Parakeet ASR): align the read to your script, keep the last good take of every line, rebuild pauses from room tone, master to ACX (WAV+MP3+reports). Also verify finished audio against script + ACX specs.',
		'method': 'clean',
		'params': [
			{'name': 'recording_path', 'type': 'str', 'required': True, 'default': '', 'description': 'Narration recording (wav/mp3/flac/aiff; retries read straight through)'},
			{'name': 'script_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Script file (.md/.txt); or pass script_text instead'},
			{'name': 'script_text', 'type': 'str', 'required': False, 'default': '', 'description': 'Script text inline (alternative to script_path)'},
			{'name': 'name', 'type': 'str', 'required': False, 'default': '', 'description': 'Output basename (defaults to recording stem)'},
			{'name': 'pickups_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional pickups recording appended after the main take'},
			{'name': 'output', 'type': 'str', 'required': False, 'default': 'both', 'description': 'wav | both (wav+mp3)'},
		],
		'deps': [],
		'module': 'capabilities.narration_edit',
		'class': 'NarrationEditCap',
	},

	'kb_query': {
		'description': 'Query the knowledge base properly: BM25+vector hybrid (or single-leg) search with source-substring filters, relevance/source/newest/oldest ordering, pagination; document listing and KB stats.',
		'method': 'search',
		'params': [
			{'name': 'query', 'type': 'str', 'required': True, 'default': '', 'description': 'Search query'},
			{'name': 'source', 'type': 'str', 'required': False, 'default': '', 'description': 'Only chunks whose source path contains this substring (e.g. bookmarks/, imports/icloud-notes)'},
			{'name': 'order', 'type': 'str', 'required': False, 'default': 'relevance', 'description': 'relevance | source | newest | oldest'},
			{'name': 'mode', 'type': 'str', 'required': False, 'default': 'hybrid', 'description': 'hybrid | bm25 | vector'},
			{'name': 'limit', 'type': 'int', 'required': False, 'default': 20, 'description': 'Results per page (1-200)'},
			{'name': 'offset', 'type': 'int', 'required': False, 'default': 0, 'description': 'Pagination offset'},
		],
		'deps': [],
		'module': 'capabilities.kb_query',
		'class': 'KbQueryCap',
	},

	'notebook': {
		'description': 'NotebookLM-style grounded work over the KB: cited chat (hybrid retrieval), per-source guides, briefing/study/FAQ/timeline reports, flashcards, quizzes, mind maps, two-host audio overviews, and web discovery + URL import into labelled collections. Other methods (discoverable in the Workflow Builder / via method dispatch): source_guide(source), report(topic, kind, collection, sources), flashcards(topic, difficulty, count), quiz(topic, difficulty, count), mindmap(topic, collection), audio_overview(topic, format=deep_dive|brief|critique|debate, length=short|default|long ~30min, target_minutes, research=true for fresh web SOTA sources, collection, sources), discover(topic, limit), import_urls(urls, collection), create_notebook/list_notebooks/add_to_notebook/remove_from_notebook/delete_notebook (first-class named memberships; pass the notebook name as collection), import_youtube(urls, label), citation_drift(citations). audio_overview/video_overview also accept script_path to re-render an edited script.',
		'method': 'chat',
		'params': [
			{'name': 'question', 'type': 'str', 'required': True, 'default': '', 'description': 'Question to answer from notebook sources'},
			{'name': 'collection', 'type': 'str', 'required': False, 'default': '', 'description': 'Source collection filter (substring, e.g. imports/icloud-notes/)'},
			{'name': 'style', 'type': 'str', 'required': False, 'default': 'default', 'description': 'default | learning_guide | custom instruction'},
			{'name': 'save_note', 'type': 'str', 'required': False, 'default': 'false', 'description': 'true = save Q&A as a KB note (becomes a source)'},
			{'name': 'sources', 'type': 'str', 'required': False, 'default': '', 'description': 'Explicit selection: comma-separated source-path substrings to answer from (overrides collection)'},
			{'name': 'history', 'type': 'str', 'required': False, 'default': '', 'description': 'Prior Q&A context (optional, for follow-up grounding)'},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.notebook',
		'class': 'NotebookCap',
	},
	'google_workspace': {
		'description': 'Two-way Google Workspace connector: Gmail list/get/send/modify/trash and Google Calendar list/create/update/delete via env OAuth (THUON_GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN). Quota-aware (429 + Retry-After surfaced).',
		'method': 'gmail_list',
		'params': [
			{'name': 'query', 'type': 'str', 'required': False, 'default': '', 'description': 'Gmail search query, e.g. "invoices after:2026/12/01"'},
			{'name': 'max_results', 'type': 'int', 'required': False, 'default': 20, 'description': 'Max messages (1-100)'},
		],
		'deps': [],
		'connector': {'substrate': 'vendor-api', 'apps': ['gmail', 'google-calendar', 'google-meet']},
		'module': 'capabilities.connectors',
		'class': 'GoogleWorkspaceCap',
	},
	'microsoft_graph': {
		'description': 'Two-way Microsoft Graph connector: Outlook mail list/get/send/mark-read, calendar list/create/delete, Teams list. App-only (client credentials) or preset user token via THUON_MS_* env; 429 throttling surfaced with Retry-After.',
		'method': 'mail_list',
		'params': [
			{'name': 'folder', 'type': 'str', 'required': False, 'default': 'inbox', 'description': 'Mail folder (inbox, sentitems, drafts...)'},
			{'name': 'top', 'type': 'int', 'required': False, 'default': 20, 'description': 'Max messages (1-100)'},
			{'name': 'query', 'type': 'str', 'required': False, 'default': '', 'description': 'KQL search text'},
		],
		'deps': [],
		'connector': {'substrate': 'vendor-api', 'apps': ['microsoft-graph-mail', 'microsoft-graph-calendar', 'microsoft-teams', 'microsoft-teams-meetings']},
		'module': 'capabilities.connectors',
		'class': 'MicrosoftGraphCap',
	},
	'slack_api': {
		'description': 'Slack API read connector (bot token THUON_SLACK_BOT_TOKEN): list channels and read channel history. Sending remains the builtin webhook tool.',
		'method': 'channels_list',
		'params': [
			{'name': 'types', 'type': 'str', 'required': False, 'default': 'public_channel,private_channel', 'description': 'Conversation types to list'},
			{'name': 'limit', 'type': 'int', 'required': False, 'default': 100, 'description': 'Max channels (1-1000)'},
		],
		'deps': [],
		'connector': {'substrate': 'vendor-api', 'apps': ['slack-api']},
		'module': 'capabilities.connectors',
		'class': 'SlackApiCap',
	},
	'demo_capture': {
		'description': 'Record/edit/share demo captures of a running web app or window: shot-list plan, Playwright screenshots (incl. before/after pairs), Cirro/Playwright video recording, screenplay edit (validate/render/frame), and share-to-project/PR text. Codex-Capture-class workflow without the proprietary binary.',
		'method': 'record',
		'params': [
			{'name': 'target', 'type': 'str', 'required': True, 'description': 'http(s) URL to capture, or native window/app when Cirro is installed'},
			{'name': 'duration_s', 'type': 'number', 'required': False, 'default': 8, 'description': 'Recording length in seconds (web fallback)'},
			{'name': 'actions', 'type': 'str', 'required': False, 'default': '', 'description': 'JSON action script: [{type: click|fill|press|wait|scroll, selector?, text?, key?, ms?}] executed while recording. For a one-shot repo demo use the flow method: goal + url + actions (+ optional start_command/cwd to boot the dev server).'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.demo_capture',
		'class': 'DemoCapture',
	},
	'singer_tap': {
		'description': 'Run a Singer tap (Meltano SDK ecosystem) as a subprocess: --discover emits the stream catalog; a sync run parses SCHEMA/RECORD/STATE messages, persists records as JSONL + new state under connector_syncs/, and optionally saves an artifact. Credentials come from env-assembled config files; never logged.',
		'method': 'sync',
		'params': [
			{'name': 'tap_command', 'type': 'str', 'required': True, 'description': 'Tap executable + args, e.g. tap-ms-graph or /path/to/venv/bin/tap-gmail'},
			{'name': 'config_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Tap config JSON path (credentials assembled from env by the caller)'},
			{'name': 'catalog_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Catalog JSON path (from discover)'},
			{'name': 'state_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Previous state JSON path for incremental resume'},
		],
		'deps': [],
		'module': 'capabilities.singer_tap',
		'class': 'SingerTap',
	},
	'calculator': {
		'description': 'Safe AST-based expression evaluator with math builtins and financial helpers (npv, irr, compound interest, loan payment). Accepts optional variable substitution. Rejects all unsafe AST nodes, attribute access, comprehensions, and unknown names.',
		'method': 'calculate',
		'params': [
			{'name': 'expression', 'type': 'str', 'required': True, 'description': 'Mathematical or financial expression to evaluate, e.g. "sqrt(16) + pi" or "npv(0.1, [100, 200, 300])"'},
			{'name': 'variables', 'type': 'dict', 'required': False, 'default': {}, 'description': 'Optional mapping of variable names to numeric values, e.g. {"x": 3, "y": 7}'},
		],
		'deps': [],
		'module': 'tools.calculator',
		'class': 'Calculator',
	},
	'chart_generator': {
		'description': 'Generate charts (line, bar, pie, scatter, histogram) from data using matplotlib. Returns the image as a file path and base64-encoded PNG.',
		'method': 'generate',
		'params': [
			{'name': 'chart_type', 'type': 'str', 'required': True, 'description': "Chart type: 'line', 'bar', 'pie', 'scatter', or 'histogram'"},
			{'name': 'data', 'type': 'dict', 'required': True, 'description': "Data dict. line/bar: {'labels': list, 'datasets': [{'label': str, 'data': list}]}. pie: {'labels': list, 'values': list}. scatter: {'points': [{'x': float, 'y': float}]} or {'x': list, 'y': list}. histogram: {'values': list, 'bins': int}"},
			{'name': 'title', 'type': 'str', 'required': False, 'default': '', 'description': 'Chart title'},
			{'name': 'xlabel', 'type': 'str', 'required': False, 'default': '', 'description': 'X-axis label'},
			{'name': 'ylabel', 'type': 'str', 'required': False, 'default': '', 'description': 'Y-axis label'},
			{'name': 'output_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Output file path. Defaults to /tmp/thuon_chart_{uuid}.png'},
		],
		'deps': [],
		'module': 'tools.chart_generator',
		'class': 'ChartGenerator',
	},
	'email_reader': {
		'description': 'Read emails from an IMAP mailbox. Returns messages with from, to, subject, date, body (plain text preferred, HTML stripped as fallback), and attachment flag.',
		'method': 'read_inbox',
		'params': [
			{'name': 'folder', 'type': 'str', 'required': False, 'default': 'INBOX', 'description': 'IMAP folder to read from'},
			{'name': 'max_messages', 'type': 'int', 'required': False, 'default': 20, 'description': 'Maximum number of messages to fetch (latest N matching the filter)'},
			{'name': 'search_filter', 'type': 'str', 'required': False, 'default': 'UNSEEN', 'description': 'IMAP search filter (e.g. UNSEEN, ALL, FROM "user@example.com")'},
			{'name': 'mark_read', 'type': 'bool', 'required': False, 'default': False, 'description': 'Mark fetched messages as read (\\Seen flag)'},
		],
		'deps': [],
		'module': 'tools.email_reader',
		'class': 'EmailReader',
	},
	'email_sender': {
		'description': 'Send email via SMTP with optional HTML body, CC recipients, and file attachments.',
		'method': 'send',
		'params': [
			{'name': 'to', 'type': 'str', 'required': True, 'description': 'Recipient email address'},
			{'name': 'subject', 'type': 'str', 'required': True, 'description': 'Email subject line'},
			{'name': 'body', 'type': 'str', 'required': True, 'description': 'Plain text email body'},
			{'name': 'attachments', 'type': 'list', 'required': False, 'default': [], 'description': 'List of file paths to attach'},
			{'name': 'cc', 'type': 'str', 'required': False, 'default': '', 'description': 'CC recipient email address'},
			{'name': 'html_body', 'type': 'str', 'required': False, 'default': '', 'description': 'Optional HTML version of the email body'},
		],
		'deps': [],
		'module': 'tools.email_sender',
		'class': 'EmailSender',
	},
	'calendar_tool': {
		'description': 'Read and create calendar events from/to .ics files. get_events returns upcoming events within a configurable window; create_event appends a new VEVENT to an existing or new .ics file.',
		'method': 'get_events',
		'params': [
			{'name': 'days_ahead', 'type': 'int', 'required': False, 'default': 7, 'description': 'Number of days ahead from now to include events'},
			{'name': 'calendar_path', 'type': 'str', 'required': False, 'default': '', 'description': 'Path to .ics file; falls back to tools.calendar.ics_path config setting'},
		],
		'deps': [],
		'module': 'tools.calendar_tool',
		'class': 'CalendarTool',
	},
	'slack_tool': {
		'description': 'Send a message to a Slack channel via an incoming webhook URL.',
		'method': 'send_message',
		'params': [
			{'name': 'channel', 'type': 'str', 'required': True, 'description': 'Slack channel to post to (e.g. #general)'},
			{'name': 'message', 'type': 'str', 'required': True, 'description': 'Message text to send'},
			{'name': 'webhook_url', 'type': 'str', 'required': False, 'default': '', 'description': 'Incoming webhook URL; overrides tools.slack.webhook_url from config'},
			{'name': 'username', 'type': 'str', 'required': False, 'default': 'Thuon', 'description': 'Display name for the bot message'},
			{'name': 'icon_emoji', 'type': 'str', 'required': False, 'default': ':robot_face:', 'description': 'Emoji icon for the bot message'},
		],
		'deps': [],
		'module': 'tools.slack_tool',
		'class': 'SlackTool',
	},
	'vector_search': {
		'description': 'Semantic vector search and document indexing via the local SQLite vector store (ONNX MiniLM embeddings) or an injected rag_engine. The company KB is indexed automatically on ingest/reload.',
		'method': 'search',
		'params': [
			{'name': 'query', 'type': 'str', 'required': True, 'description': 'Search query text'},
			{'name': 'collection', 'type': 'str', 'required': False, 'default': 'default', 'description': 'Collection name to search within'},
			{'name': 'max_results', 'type': 'int', 'required': False, 'default': 10, 'description': 'Maximum number of results to return'},
		],
		'deps': ['rag_engine'],
		'module': 'tools.vector_search',
		'class': 'VectorSearchTool',
	},
	'sql_executor': {
		'description': 'Execute SQL queries against the configured database, with readonly mode enforcement and row-count limiting.',
		'method': 'query',
		'params': [
			{'name': 'sql', 'type': 'str', 'required': True, 'description': 'SQL query to execute'},
			{'name': 'params', 'type': 'dict', 'required': False, 'default': {}, 'description': 'Query parameters for parameterised execution'},
			{'name': 'readonly', 'type': 'bool', 'required': False, 'default': True, 'description': 'If True, reject any query not starting with SELECT, WITH, or EXPLAIN'},
			{'name': 'max_rows', 'type': 'int', 'required': False, 'default': 1000, 'description': 'Maximum number of rows to return; excess rows set truncated=True'},
		],
		'deps': ['db_handler'],
		'module': 'tools.sql_executor',
		'class': 'SQLExecutor',
	},
	'browser_agent': {
		'description': 'Headless Chromium browser agent — navigate to a URL, perform actions (click, fill, scroll, press, wait), extract page title and body text, optionally capture a base64-encoded PNG screenshot.',
		'method': 'navigate',
		'params': [
			{'name': 'url', 'type': 'str', 'required': True, 'description': 'URL to navigate to'},
			{'name': 'actions', 'type': 'list', 'required': False, 'default': [], 'description': 'Ordered list of action dicts; each has "type" (click/fill/wait/scroll/press) plus type-specific keys'},
			{'name': 'screenshot', 'type': 'bool', 'required': False, 'default': False, 'description': 'If True, capture a PNG screenshot and return it as base64'},
			{'name': 'timeout', 'type': 'int', 'required': False, 'default': 30, 'description': 'Page load timeout in seconds'},
		],
		'deps': [],
		'module': 'tools.browser_agent',
		'class': 'BrowserAgent',
	},
	'fx_rates_tool': {
		'description': 'Fetch live foreign exchange rates from the ECB XML feed (free, no key) with automatic fallback to exchangerate-api. Supports arbitrary base currency via cross-rate calculation and optional currency filtering.',
		'method': 'get_rates',
		'params': [
			{'name': 'base', 'type': 'str', 'required': False, 'default': 'USD', 'description': 'Base currency code (e.g. USD, EUR, GBP). Cross-rates are computed from the EUR-denominated ECB feed.'},
			{'name': 'currencies', 'type': 'list', 'required': False, 'default': [], 'description': 'Optional list of currency codes to return. Empty list returns all available currencies.'},
			{'name': 'include_metals', 'type': 'bool', 'required': False, 'default': False, 'description': 'If True, adds a note that ECB does not provide metals and points to an alternative source.'},
		],
		'deps': [],
		'module': 'tools.fx_rates',
		'class': 'FXRatesTool',
	},
	# ── World-class additions ─────────────────────────────────────────────────
	'proposal_win_probability': {
		'description': 'Predict win probability for an RFP using historical bid outcomes and AI analysis. Returns predicted win %, confidence, risk factors, and suggested win themes.',
		'method': 'predict',
		'params': [
			{'name': 'scope_summary',  'type': 'str',   'required': True,  'description': 'RFP scope summary'},
			{'name': 'issuer',         'type': 'str',   'required': True,  'description': 'Issuing agency or company'},
			{'name': 'naics',          'type': 'str',   'required': False, 'default': '', 'description': 'NAICS code'},
			{'name': 'bid_score',      'type': 'float', 'required': False, 'default': 0,  'description': 'Bid score from evaluator (0-100)'},
			{'name': 'win_themes',     'type': 'list',  'required': False, 'default': [], 'description': 'Proposed win themes'},
			{'name': 'budget_est',     'type': 'float', 'required': False, 'default': 0,  'description': 'Estimated contract value'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.proposal_win_probability',
		'class': 'ProposalWinProbability',
	},
	'capability_judge': {
		'description': 'A/B test judge: evaluate two capability outputs blind, score both, declare a winner, and auto-promote when one variant has enough wins.',
		'method': 'run_trial',
		'params': [
			{'name': 'capability_name', 'type': 'str', 'required': True,  'description': 'Capability being A/B tested'},
			{'name': 'input_text',      'type': 'str', 'required': True,  'description': 'Input given to both variants'},
			{'name': 'output_a',        'type': 'str', 'required': True,  'description': 'Output from variant A'},
			{'name': 'output_b',        'type': 'str', 'required': True,  'description': 'Output from variant B'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.capability_judge',
		'class': 'CapabilityJudge',
	},
	'pipeline_planner': {
		'description': 'Adaptive pipeline compiler: given a plain-language task description, select and sequence capabilities dynamically. Returns an executable pipeline plan.',
		'method': 'plan',
		'params': [
			{'name': 'task',              'type': 'str',  'required': True,  'description': 'What needs to be accomplished'},
			{'name': 'context',           'type': 'dict', 'required': False, 'default': {}, 'description': 'Known input values and additional context'},
			{'name': 'max_steps',         'type': 'int',  'required': False, 'default': 10},
			{'name': 'pipeline_name',     'type': 'str',  'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.pipeline_planner',
		'class': 'PipelinePlanner',
	},
	'corporate_strategy': {
		'description': 'Corporate strategy analysis grounded in a named framework from the 110-framework strategy catalog (SWOT, Porter, VRIO, BCG, GE-McKinsey, Ansoff, Blue Ocean, ...).',
		'method': 'analyse',
		'params': [
			{'name': 'company_context', 'type': 'str',  'required': True,  'description': 'Company situation, capabilities and position'},
			{'name': 'framework',       'type': 'str',  'required': False, 'default': 'swot', 'description': 'Catalog framework id or short name'},
			{'name': 'industry',        'type': 'str',  'required': False, 'default': '', 'description': 'Industry context'},
			{'name': 'competitors',     'type': 'str',  'required': False, 'default': '', 'description': 'Known competitors'},
			{'name': 'horizon_years',   'type': 'int',  'required': False, 'default': 3, 'description': 'Planning horizon in years (1-10)'},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.corporate_strategy',
		'class': 'CorporateStrategyAnalyst',
	},
	'lead_discovery': {
		'description': 'Prospect lead discovery from Lipa opc-lead-gen4 (55 TTPs): search-driven signal extraction classified by customer forces (push/pull/inertia/friction), quote-grounded evidence, deterministic scoring with the Tier-3 push gate.',
		'method': 'discover',
		'params': [
			{'name': 'offer_description', 'type': 'str',  'required': True,  'description': 'What we sell and to whom'},
			{'name': 'target_segments',   'type': 'list', 'required': True,  'description': 'Target customer segments'},
			{'name': 'locations',         'type': 'list', 'required': False, 'default': ['Kenya'], 'description': 'Geographies to search'},
			{'name': 'max_candidates',    'type': 'int',  'required': False, 'default': 10, 'description': 'Max ranked candidates (1-25)'},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.lead_discovery',
		'class': 'LeadDiscovery',
	},
	'market_entry': {
		'description': 'Market-entry assessment grounded in a named framework from the strategy catalog (Ansoff, CAGE distance, Blue Ocean, coopetition, diversification). Entry modes scored and ranked.',
		'method': 'assess',
		'params': [
			{'name': 'target_market',   'type': 'str',  'required': True,  'description': 'Market/geography/segment to enter'},
			{'name': 'company_context', 'type': 'str',  'required': True,  'description': 'Company capabilities and current position'},
			{'name': 'framework',       'type': 'str',  'required': False, 'default': 'ansoff', 'description': 'Catalog framework id or short name'},
			{'name': 'current_markets', 'type': 'str',  'required': False, 'default': '', 'description': 'Markets already served'},
		],
		'deps': ['ai_engine', 'search_engine'],
		'module': 'capabilities.market_entry',
		'class': 'MarketEntryAnalyst',
	},
	'strategic_planning': {
		'description': 'Strategic planning grounded in a named framework from the strategy catalog (Hoshin Kanri, Balanced Scorecard, 4DX, EOS/Traction). Cascaded objectives with measurable KPIs and a review cadence.',
		'method': 'plan',
		'params': [
			{'name': 'strategy_context', 'type': 'str',  'required': True,  'description': 'Agreed strategy and situation to plan from'},
			{'name': 'framework',        'type': 'str',  'required': False, 'default': 'hoshin-kanri', 'description': 'Catalog framework id or short name'},
			{'name': 'horizon_months',   'type': 'int',  'required': False, 'default': 12, 'description': 'Planning horizon in months (1-60)'},
			{'name': 'objectives',       'type': 'list', 'required': False, 'default': [], 'description': 'Pre-agreed objectives to cascade'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.strategic_planning',
		'class': 'StrategicPlanner',
	},
	'proposal_red_team': {
		'description': 'Adversarial proposal evaluation: play the government evaluator, score the proposal, find weaknesses, identify ghosting vulnerabilities before submission.',
		'method': 'evaluate',
		'params': [
			{'name': 'proposal_sections',   'type': 'dict', 'required': True,  'description': 'Dict of {section_name: content}'},
			{'name': 'evaluation_criteria', 'type': 'list', 'required': True,  'description': 'Evaluation criteria from RFP'},
			{'name': 'rfp_requirements',    'type': 'list', 'required': False, 'default': [], 'description': 'Full requirements list'},
			{'name': 'company_context',     'type': 'str',  'required': False, 'default': '', 'description': 'Company KB context'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.proposal_red_team',
		'class': 'ProposalRedTeam',
	},
	'bid_calendar_builder': {
		'description': 'Build a 12-month forward pipeline of likely solicitations by analyzing USASpending.gov contract end-dates and predicting recompetes.',
		'method': 'build_calendar',
		'params': [
			{'name': 'naics_codes',   'type': 'list', 'required': True,  'description': 'NAICS codes to search (e.g. ["541511","541512"])'},
			{'name': 'keywords',      'type': 'list', 'required': False, 'default': [], 'description': 'Additional keywords to filter contracts'},
			{'name': 'months_ahead',  'type': 'int',  'required': False, 'default': 12, 'description': 'How many months forward to look'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.bid_calendar_builder',
		'class': 'BidCalendarBuilder',
	},
	'knowledge_reviewer': {
		'description': 'Review proposed additions to the company knowledge base for consistency and quality before merging. Supports federated team contributions.',
		'method': 'review_contribution',
		'params': [
			{'name': 'file_name',         'type': 'str', 'required': True,  'description': 'Target company KB file (e.g. capabilities.md)'},
			{'name': 'proposed_content',  'type': 'str', 'required': True,  'description': 'New or updated content to review'},
			{'name': 'contributor',       'type': 'str', 'required': False, 'default': 'unknown', 'description': 'Who is submitting this'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.knowledge_reviewer',
		'class': 'KnowledgeReviewer',
	},

	# ── Sysadmin cluster ──────────────────────────────────────────────────────

	'fleet_health_monitor': {
		'description': 'Poll all fleet servers in parallel via SSH and return CPU/RAM/disk/load snapshots with anomaly flags and an AI summary.',
		'method': 'check',
		'params': [
			{'name': 'hosts',              'type': 'str',  'required': False, 'default': 'all', 'description': 'all | hostname | role:X | tag:X'},
			{'name': 'ram_warn',           'type': 'int',  'required': False, 'default': 70,    'description': 'RAM % alert threshold'},
			{'name': 'disk_warn',          'type': 'int',  'required': False, 'default': 70,    'description': 'Disk % alert threshold'},
			{'name': 'include_ai_summary', 'type': 'bool', 'required': False, 'default': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.fleet_health_monitor',
		'class': 'FleetHealthMonitor',
		'model_tier': 'fast',
	},

	'security_auditor': {
		'description': 'Audit fleet servers for cryptominers, failed SSH attempts, authorized_keys count, and open ports. Returns critical findings with AI analysis.',
		'method': 'audit',
		'params': [
			{'name': 'hosts',                'type': 'str',  'required': False, 'default': 'all'},
			{'name': 'include_ai_analysis',  'type': 'bool', 'required': False, 'default': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.security_auditor',
		'class': 'SecurityAuditor',
	},

	'service_status_checker': {
		'description': 'Check systemd service status across the fleet. Returns active/inactive/failed counts and per-host details.',
		'method': 'check',
		'params': [
			{'name': 'service', 'type': 'str', 'required': True,  'description': 'systemd unit name (e.g. caddy, postgresql)'},
			{'name': 'hosts',   'type': 'str', 'required': False, 'default': 'all'},
		],
		'deps': [],
		'module': 'capabilities.service_status_checker',
		'class': 'ServiceStatusChecker',
		'model_tier': 'fast',
	},

	'log_analyzer': {
		'description': 'Tail and analyse logs from a remote server via SSH + LLM. Supports journald units and log files.',
		'method': 'analyze',
		'params': [
			{'name': 'host',     'type': 'str', 'required': True,  'description': 'hostname or IP'},
			{'name': 'source',   'type': 'str', 'required': False, 'default': 'journald:caddy', 'description': 'journald:<unit> or file:/path'},
			{'name': 'lines',    'type': 'int', 'required': False, 'default': 100},
			{'name': 'pattern',  'type': 'str', 'required': False, 'default': ''},
			{'name': 'question', 'type': 'str', 'required': False, 'default': 'Are there any errors or anomalies?'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.log_analyzer',
		'class': 'LogAnalyzer',
	},

	'service_manager': {
		'description': 'Start, stop, restart, reload, enable, or disable systemd services on remote hosts. Defaults to dry_run=True.',
		'method': 'manage',
		'params': [
			{'name': 'action',        'type': 'str',  'required': True,  'description': 'start|stop|restart|reload|enable|disable|status|journal'},
			{'name': 'service',       'type': 'str',  'required': True,  'description': 'systemd unit name'},
			{'name': 'host',          'type': 'str',  'required': False, 'default': ''},
			{'name': 'dry_run',       'type': 'bool', 'required': False, 'default': True},
			{'name': 'journal_lines', 'type': 'int',  'required': False, 'default': 50},
		],
		'deps': [],
		'module': 'capabilities.service_manager',
		'class': 'ServiceManager',
		'model_tier': 'fast',
	},

	'deployment_runner': {
		'description': 'Deploy to a remote server: git pull, run deploy script, reload services. Defaults to dry_run=True.',
		'method': 'deploy',
		'params': [
			{'name': 'host',                'type': 'str',  'required': True},
			{'name': 'repo_path',           'type': 'str',  'required': False, 'default': ''},
			{'name': 'deploy_script',       'type': 'str',  'required': False, 'default': ''},
			{'name': 'services_to_reload',  'type': 'str',  'required': False, 'default': ''},
			{'name': 'branch',              'type': 'str',  'required': False, 'default': 'main'},
			{'name': 'dry_run',             'type': 'bool', 'required': False, 'default': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.deployment_runner',
		'class': 'DeploymentRunner',
	},

	'postgres_operator': {
		'description': 'PostgreSQL operations: health check, replication lag, list databases, dump, bloat analysis.',
		'method': 'operate',
		'params': [
			{'name': 'action',    'type': 'str',  'required': True,  'description': 'health|replication_lag|list_databases|dump|pg_stat_activity|bloat_check'},
			{'name': 'host',      'type': 'str',  'required': False, 'default': 'db-main'},
			{'name': 'database',  'type': 'str',  'required': False, 'default': ''},
			{'name': 'dump_dir',  'type': 'str',  'required': False, 'default': '/var/backups/postgres'},
			{'name': 'dry_run',   'type': 'bool', 'required': False, 'default': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.postgres_operator',
		'class': 'PostgresOperator',
	},

	'openbao_operator': {
		'description': 'Inspect OpenBao (Vault) status and get guided unseal instructions. Never stores or logs unseal keys.',
		'method': 'operate',
		'params': [
			{'name': 'action',     'type': 'str', 'required': True,  'description': 'status|seal_status|check_health|list_mounts|unseal_instructions|token_lookup'},
			{'name': 'host',       'type': 'str', 'required': False, 'default': 'ml'},
			{'name': 'vault_addr', 'type': 'str', 'required': False, 'default': 'http://127.0.0.1:8200'},
		],
		'deps': [],
		'module': 'capabilities.openbao_operator',
		'class': 'OpenBaoOperator',
		'model_tier': 'fast',
	},

	'backup_operator': {
		'description': 'Backup operations: dump PostgreSQL databases, verify dump integrity, check rsync status.',
		'method': 'operate',
		'params': [
			{'name': 'action',          'type': 'str',  'required': True,  'description': 'dump_database|verify_dump|rsync_status|list_dumps|check_disk_space|dump_and_verify'},
			{'name': 'host',            'type': 'str',  'required': False, 'default': 'db-main'},
			{'name': 'database',        'type': 'str',  'required': False, 'default': ''},
			{'name': 'dump_dir',        'type': 'str',  'required': False, 'default': '/var/backups/postgres'},
			{'name': 'offsite_target',  'type': 'str',  'required': False, 'default': ''},
			{'name': 'dry_run',         'type': 'bool', 'required': False, 'default': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.backup_operator',
		'class': 'BackupOperator',
	},

	'firewall_manager': {
		'description': 'Manage UFW firewall rules. Read status or list rules without confirmation; allow/deny/enable default to dry_run=True.',
		'method': 'manage',
		'params': [
			{'name': 'action',   'type': 'str',  'required': True,  'description': 'status|list_rules|audit|allow|deny|delete|enable|disable'},
			{'name': 'host',     'type': 'str',  'required': False, 'default': ''},
			{'name': 'port',     'type': 'str',  'required': False, 'default': ''},
			{'name': 'proto',    'type': 'str',  'required': False, 'default': 'tcp'},
			{'name': 'from_ip',  'type': 'str',  'required': False, 'default': 'any'},
			{'name': 'comment',  'type': 'str',  'required': False, 'default': ''},
			{'name': 'dry_run',  'type': 'bool', 'required': False, 'default': True},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.firewall_manager',
		'class': 'FirewallManager',
	},

	'incident_analyst': {
		'description': 'Gather diagnostics from a host (load, failed services, recent errors, OOM events) and produce an AI root-cause analysis with remediation steps.',
		'method': 'analyze',
		'params': [
			{'name': 'host',               'type': 'str', 'required': True},
			{'name': 'symptom',            'type': 'str', 'required': False, 'default': ''},
			{'name': 'affected_service',   'type': 'str', 'required': False, 'default': ''},
			{'name': 'gather_extra_logs',  'type': 'str', 'required': False, 'default': ''},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.incident_analyst',
		'class': 'IncidentAnalyst',
		'model_tier': 'frontier',
	},

	'linux_admin_assistant': {
		'description': 'Natural-language Linux admin assistant. Ask any sysadmin question; it gathers data from the fleet and returns analysis + recommended commands.',
		'method': 'ask',
		'params': [
			{'name': 'question',      'type': 'str',  'required': True,  'description': 'Plain English sysadmin question or instruction'},
			{'name': 'host',          'type': 'str',  'required': False, 'default': ''},
			{'name': 'execute_safe',  'type': 'bool', 'required': False, 'default': False, 'description': 'If True, runs read-only diagnostic commands'},
		],
		'deps': ['ai_engine'],
		'module': 'capabilities.linux_admin_assistant',
		'class': 'LinuxAdminAssistant',
		'model_tier': 'frontier',
	},
}


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

_CATEGORY_MAP = {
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
}


def create_app() -> Flask:
	settings = get_settings()
	app = Flask(__name__, template_folder='templates')
	# A fixed default secret means every install shares one signing key, so a
	# session cookie could be forged. Generate a per-process key instead: only
	# flash messages ride on the session, so losing it on restart is harmless.
	_secret = settings.get_setting('flask.secret_key', '')
	if not _secret:
		_secret = secrets.token_hex(32)
		logger.warning('flask.secret_key unset; using an ephemeral per-process key')
	app.secret_key = _secret
	app.permanent_session_lifetime = 30 * 24 * 3600  # 'remember this device'
	# Same-origin only. Thuon's API includes capabilities that SSH into the
	# fleet as root; a wildcard CORS policy lets any page in the browser drive
	# them. Opt into extra origins explicitly via flask.cors_origins.
	_origins = settings.get_setting('flask.cors_origins', []) or []
	if isinstance(_origins, str):
		_origins = [_origins]
	if isinstance(_origins, (list, tuple)) and _origins:
		CORS(app, origins=list(_origins))

	from core.capability_support import CapabilityInputError

	@app.errorhandler(CapabilityInputError)
	def _capability_input_error(exc: CapabilityInputError):
		"""JSON 400 contract for bad capability/query input (was HTML 500)."""
		return jsonify({'status': 'error', 'error': str(exc)}), 400

	def _arg_int(name: str, default: int) -> int:
		raw = request.args.get(name)
		if raw is None or raw == '':
			return default
		try:
			return int(raw)
		except (TypeError, ValueError):
			raise CapabilityInputError(f'{name} must be an integer') from None

	# The API is unauthenticated and reaches capabilities that execute code
	# and SSH to the fleet, so browser-driven requests need two extra checks
	# that CORS alone cannot provide.
	_LOOPBACK_HOSTS = {'localhost', '127.0.0.1', '::1'}

	@app.before_request
	def _same_origin_guard():
		# The Telegram webhook is machine-to-machine (no browser Origin,
		# public Host via tunnel/proxy) and is authenticated by its
		# mandatory shared-secret header instead — fail-closed there.
		if request.path in ('/api/telegram/webhook', '/api/whatsapp/webhook'):
			return None
		# 1) DNS-rebinding defence: while the server is loopback-bound, only
		#    loopback Host headers are legitimate. A public bind is an
		#    explicit opt-in (flask.allow_public_bind), matching run_app().
		hostname = urlparse(f'//{request.host}').hostname or ''
		if (hostname not in _LOOPBACK_HOSTS
				and not settings.get_setting('flask.allow_public_bind', False)):
			abort(403)
		# 2) CSRF defence: a cross-site page can send a "simple" POST
		#    (text/plain, no preflight) and request.get_json(force=True)
		#    would still parse it. Reject foreign Origins on state changes.
		#    Browser extensions post from chrome-extension:// origins;
		#    /api/clip accepts those (token auth still applies there).
		if request.method not in ('GET', 'HEAD', 'OPTIONS'):
			origin = request.headers.get('Origin')
			if origin and urlparse(origin).netloc != request.host:
				if not (request.path == '/api/clip' and origin.startswith('chrome-extension://')):
					abort(403)

	# Optional token auth. Off by default for loopback-only single-user use;
	# set flask.auth_token (or THUON_AUTH_TOKEN) before exposing the API.
	_raw_auth_token = (
		os.environ.get('THUON_AUTH_TOKEN')
		or settings.get_setting('flask.auth_token', '')
		or ''
	)
	# A non-string config value (misconfig) must not become a truthy
	# token like True/"True" that locks every client out.
	_auth_token = _raw_auth_token if isinstance(_raw_auth_token, str) else ''
	# Scoped token for the clip endpoint only (browser extension / hotkey
	# capture should hold this, not the full API token).
	_clip_token = (os.environ.get('THUON_CLIP_TOKEN') or '').strip()
	_wearable_token = (os.environ.get('THUON_WEARABLE_TOKEN') or '').strip()
	# Thuon is personal/single-user: one shared token (or passkey/SSO
	# session, which stores that same token) is the whole auth model.
	# There is intentionally no multi-user RBAC.

	@app.before_request
	def _require_token():
		if not _auth_token:
			return None
		if (request.path in ('/login', '/health') or request.path.startswith('/static')
				or request.path.startswith('/api/auth/passkey/login')
				or request.path == '/login/sso' or request.path.startswith('/login/sso/')
				or request.path.startswith('/api/connectors/google/')
				or request.path.startswith('/api/connectors/microsoft/')
				or request.path in ('/api/telegram/webhook', '/api/whatsapp/webhook')):
			return None
		auth_header = request.headers.get('Authorization', '')
		supplied = (
			request.headers.get('X-API-Token')
			or (auth_header[7:] if auth_header.startswith('Bearer ') else '')
			or str(session.get('thuon_token') or '')
		)
		if supplied and hmac.compare_digest(supplied, _auth_token):
			return None
		if _clip_token and request.path in ('/api/clip', '/api/import') and supplied and hmac.compare_digest(supplied, _clip_token):
			return None
		if _wearable_token and request.method == 'POST' and request.path == '/api/wearables/events' and supplied and hmac.compare_digest(supplied, _wearable_token):
			return None
		if request.method == 'GET' and request.accept_mimetypes.accept_html and not request.path.startswith('/api/'):
			_kwargs = {'next': request.path}
			if session.get('thuon_token'):
				_kwargs['expired'] = '1'
			return redirect(url_for('login', **_kwargs))
		return jsonify({'error': 'unauthorized'}), 401

	@app.route('/login', methods=['GET', 'POST'])
	def login():
		with _login_attempts_lock:
			import time as _time

			error = ''
			expired = request.args.get('expired') == '1'
			attempts = _load_login_attempts()
			_trust_proxy = settings.get_setting('flask.trust_proxy', False)
			ip = (request.headers.get('X-Forwarded-For', '').split(',')[0].strip()
			      if _trust_proxy else '') or request.remote_addr or 'local'
			now = _time.time()
			recent = [ts for ts in attempts.get(ip, []) if now - ts < 60]
			attempts[ip] = recent
			_save_login_attempts(attempts)
			if request.method == 'POST':
				if len(recent) >= 5:
					wait = int(60 - (now - min(recent))) + 1
					return render_template('login.html', error=f'Too many attempts — try again in {wait}s'), 429
				supplied = request.form.get('token', '')
				if hmac.compare_digest(supplied, _auth_token):
					attempts.pop(ip, None)
					_save_login_attempts(attempts)
					session['thuon_token'] = _auth_token
					if request.form.get('remember'):
						session.permanent = True
					nxt = request.args.get('next') or '/'
					# Only ever redirect within this app.
					return redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') else '/')
				recent.append(now)
				attempts[ip] = recent
				_save_login_attempts(attempts)
				error = 'Invalid token'
			return render_template(
				'login.html', error=error, expired=expired,
				sso_url=os.environ.get('THUON_SSO_URL') or settings.get_setting('flask.sso_url', ''),
				sso_enabled=_sso_enabled(),
				passkey_enabled=_passkey_enabled(),
				passkey_options_url=os.environ.get('THUON_PASSKEY_OPTIONS_URL') or settings.get_setting('flask.passkey_options_url', ''),
			)

	# ── Passkey (WebAuthn) + OIDC SSO ─────────────────────────────────────
	def _passkey_enabled() -> bool:
		return (os.environ.get('THUON_PASSKEY_ENABLED', '').lower() in ('1', 'true', 'yes')
		        or settings.get_setting('flask.passkey_enabled', False))

	def _sso_config() -> dict:
		return {
			'issuer': (os.environ.get('THUON_SSO_ISSUER') or settings.get_setting('flask.sso_issuer', '')).rstrip('/'),
			'client_id': os.environ.get('THUON_SSO_CLIENT_ID') or settings.get_setting('flask.sso_client_id', ''),
			'client_secret': os.environ.get('THUON_SSO_CLIENT_SECRET') or settings.get_setting('flask.sso_client_secret', ''),
		}

	def _sso_enabled() -> bool:
		cfg = _sso_config()
		return bool(cfg['issuer'] and cfg['client_id'] and cfg['client_secret'])

	def _rp_id() -> str:
		return os.environ.get('THUON_PASSKEY_RP_ID') or (request.host or 'localhost').split(':')[0]

	def _origin() -> str:
		return os.environ.get('THUON_PASSKEY_ORIGIN') or f'{request.scheme}://{request.host}'

	def _passkey_authed() -> bool:
		if not _auth_token:
			return True
		header = request.headers.get('Authorization', '')
		supplied = (request.headers.get('X-API-Token')
		            or (header[7:] if header.startswith('Bearer ') else '')
		            or str(session.get('thuon_token') or ''))
		return bool(supplied and hmac.compare_digest(supplied, _auth_token))

	@app.route('/api/auth/passkey/register/options', methods=['POST'])
	def passkey_register_options():
		import secrets as _secrets

		from webauthn.helpers import bytes_to_base64url as _b64

		from core import passkey_auth

		if not _passkey_enabled():
			return jsonify({'error': 'passkeys are not enabled (set THUON_PASSKEY_ENABLED=1)'}), 403
		if not _passkey_authed():
			return jsonify({'error': 'unauthorized'}), 401
		body = request.get_json(force=True, silent=True) or {}
		user_handle = session.get('pk_user_handle')
		if not user_handle:
			user_handle = _b64(_secrets.token_bytes(32))
			session['pk_user_handle'] = user_handle
		existing = [c['credential_id'] for c in passkey_auth.list_credentials(user_handle)]
		try:
			opts = passkey_auth.gen_registration_options(
				_rp_id(), 'Thuon', _b64decode(user_handle), 'thuon-user', existing)
		except Exception as exc:
			return jsonify({'error': f'could not create options: {exc}'}), 500
		parsed = json.loads(opts) if isinstance(opts, str) else opts
		if isinstance(parsed, dict) and parsed.get('challenge'):
			session['pk_reg_challenge'] = str(parsed['challenge'])
		session['pk_pending_name'] = str(body.get('name') or 'Passkey')[:80]
		return jsonify(parsed)

	@app.route('/api/auth/passkey/register/verify', methods=['POST'])
	def passkey_register_verify():
		from webauthn.helpers import bytes_to_base64url as _b64

		from core import passkey_auth

		if not _passkey_enabled():
			return jsonify({'error': 'passkeys are not enabled'}), 403
		if not _passkey_authed():
			return jsonify({'error': 'unauthorized'}), 401
		# Single-use: consume the challenge on ANY attempt so a failed
		# verification cannot be retried/replayed with the same assertion.
		challenge = session.pop('pk_reg_challenge', None) or session.pop('pk_challenge', None) or ''
		user_handle = session.get('pk_user_handle') or ''
		if not challenge or not user_handle:
			return jsonify({'error': 'no registration in progress — request options first'}), 400
		body = request.get_json(force=True, silent=True) or {}
		credential = body.get('credential') or {}
		try:
			verified = passkey_auth.verify_registration(credential, challenge, _rp_id(), _origin())
		except Exception as exc:
			return jsonify({'error': f'verification failed: {exc}'}), 400
		session.pop('pk_challenge', None)
		rec = passkey_auth.add_credential(
			_b64(verified.credential_id), user_handle, _b64(verified.credential_public_key),
			sign_count=int(getattr(verified, 'sign_count', 0) or 0),
			name=session.pop('pk_pending_name', 'Passkey'))
		return jsonify({'ok': True, 'credential': rec}), 201

	@app.route('/api/auth/passkey/credentials', methods=['GET'])
	def passkey_list_credentials():
		from core import passkey_auth

		if not _passkey_authed():
			return jsonify({'error': 'unauthorized'}), 401
		creds = passkey_auth.list_credentials()
		for c in creds:
			c.pop('public_key', None)
		return jsonify({'credentials': creds, 'enabled': _passkey_enabled()})

	@app.route('/api/auth/passkey/credentials/<credential_id>', methods=['DELETE'])
	def passkey_delete_credential(credential_id):
		from core import passkey_auth

		if not _passkey_authed():
			return jsonify({'error': 'unauthorized'}), 401
		if not passkey_auth.delete_credential(credential_id):
			return jsonify({'error': 'unknown credential'}), 404
		return jsonify({'deleted': credential_id})

	@app.route('/api/auth/passkey/login/options', methods=['POST'])
	def passkey_login_options():
		from core import passkey_auth

		if not _passkey_enabled():
			return jsonify({'error': 'passkeys are not enabled'}), 403
		allow = [c['credential_id'] for c in passkey_auth.list_credentials()]
		try:
			opts = passkey_auth.gen_authentication_options(_rp_id(), allow)
		except Exception as exc:
			return jsonify({'error': f'could not create options: {exc}'}), 500
		parsed = json.loads(opts) if isinstance(opts, str) else opts
		if isinstance(parsed, dict) and parsed.get('challenge'):
			session['pk_login_challenge'] = str(parsed['challenge'])
		return jsonify(parsed)

	@app.route('/api/auth/passkey/login/verify', methods=['POST'])
	def passkey_login_verify():

		from core import passkey_auth

		if not _passkey_enabled():
			return jsonify({'error': 'passkeys are not enabled'}), 403
		challenge = session.pop('pk_login_challenge', None) or session.pop('pk_challenge', None) or ''
		if not challenge:
			return jsonify({'error': 'no login in progress — request options first'}), 400
		body = request.get_json(force=True, silent=True) or {}
		credential = body.get('credential') or {}
		cred_id_b64 = str((credential.get('id') if isinstance(credential, dict) else '') or '')
		stored = passkey_auth.get_credential(cred_id_b64) if cred_id_b64 else None
		if stored is None:
			return jsonify({'error': 'unknown credential'}), 404
		try:
			verified = passkey_auth.verify_authentication(
				credential, challenge, _rp_id(), _origin(),
				stored['public_key'], int(stored.get('sign_count') or 0))
		except Exception as exc:
			return jsonify({'error': f'verification failed: {exc}'}), 400
		session.pop('pk_challenge', None)
		passkey_auth.update_sign_count(cred_id_b64, int(getattr(verified, 'new_sign_count', 0) or 0))
		session['thuon_token'] = _auth_token
		session['thuon_passkey_user'] = stored.get('user_handle') or ''
		if body.get('remember'):
			session.permanent = True
		return jsonify({'ok': True})

	@app.route('/login/sso')
	def sso_login():
		import secrets as _secrets
		import urllib.parse as _up

		cfg = _sso_config()
		if not _sso_enabled():
			return jsonify({'error': 'SSO is not configured (set THUON_SSO_ISSUER, THUON_SSO_CLIENT_ID, THUON_SSO_CLIENT_SECRET)'}), 503
		try:
			doc = _sso_discovery(cfg['issuer'])
		except Exception as exc:
			return jsonify({'error': f'SSO discovery failed: {exc}'}), 502
		state = _secrets.token_urlsafe(24)
		session['sso_state'] = state
		nxt = request.args.get('next') or '/'
		session['sso_next'] = nxt if nxt.startswith('/') and not nxt.startswith('//') else '/'
		redirect_uri = os.environ.get('THUON_SSO_REDIRECT_URI') or _up.urljoin(request.url_root, 'login/sso/callback')
		q = _up.urlencode({
			'response_type': 'code', 'client_id': cfg['client_id'], 'redirect_uri': redirect_uri,
			'scope': 'openid profile email', 'state': state,
		})
		return redirect(doc['authorization_endpoint'] + '?' + q)

	@app.route('/login/sso/callback')
	def sso_callback():
		import urllib.parse as _up

		cfg = _sso_config()
		if not _sso_enabled():
			return jsonify({'error': 'SSO is not configured'}), 503
		if not request.args.get('code') or request.args.get('state') != session.get('sso_state'):
			return jsonify({'error': 'invalid SSO callback (state mismatch)'}), 400
		session.pop('sso_state', None)
		try:
			doc = _sso_discovery(cfg['issuer'])
			redirect_uri = os.environ.get('THUON_SSO_REDIRECT_URI') or _up.urljoin(request.url_root, 'login/sso/callback')
			token_resp = _sso_post(doc['token_endpoint'], {
				'grant_type': 'authorization_code', 'code': request.args['code'],
				'redirect_uri': redirect_uri, 'client_id': cfg['client_id'],
				'client_secret': cfg['client_secret'],
			})
			access_token = token_resp.get('access_token') or ''
			if not access_token:
				return jsonify({'error': 'SSO token response had no access_token'}), 502
			userinfo = _sso_get(doc['userinfo_endpoint'], access_token)
		except Exception as exc:
			return jsonify({'error': f'SSO exchange failed: {exc}'}), 502
		identity = userinfo.get('email') or userinfo.get('sub') or ''
		if not identity:
			return jsonify({'error': 'SSO userinfo had no identity'}), 502
		session['thuon_token'] = _auth_token
		session['thuon_sso_user'] = str(identity)
		session.permanent = True
		return redirect(session.pop('sso_next', '/') or '/')

	def _sso_discovery(issuer: str) -> dict:
		cache = app.config.setdefault('sso_discovery_cache', {})
		now = time.time()
		if cache.get('issuer') == issuer and now - float(cache.get('ts') or 0) < 600:
			return cache['doc']
		import requests as _rq

		resp = _rq.get(issuer.rstrip('/') + '/.well-known/openid-configuration', timeout=10)
		resp.raise_for_status()
		doc = resp.json()
		cache.update({'issuer': issuer, 'ts': now, 'doc': doc})
		return doc

	def _sso_post(url: str, data: dict) -> dict:
		import requests as _rq

		resp = _rq.post(url, data=data, timeout=15)
		resp.raise_for_status()
		return resp.json()

	def _sso_get(url: str, access_token: str) -> dict:
		import requests as _rq

		resp = _rq.get(url, headers={'Authorization': f'Bearer {access_token}'}, timeout=15)
		resp.raise_for_status()
		return resp.json()

	def _b64decode(s: str) -> bytes:
		from webauthn import base64url_to_bytes

		return base64url_to_bytes(s)

	# Bootstrap unified skill registry from both hardcoded dicts + SKILL.md discovery
	from core.skill_registry import SkillRegistry
	SkillRegistry.get_instance().bootstrap(CAPABILITY_REGISTRY, _CATEGORY_MAP)

	# Start background scheduler (idempotent)
	from core.scheduler import start as _start_scheduler
	_start_scheduler(app)

	_ICON_MAP = {
		'research':  ('○', 'rgba(124,106,247,0.15)', '#7c6af7'),
		'content':   ('◇', 'rgba(62,207,207,0.12)',  '#3ecfcf'),
		'analytics': ('△', 'rgba(251,191,36,0.12)',  '#d97706'),
		'hr':        ('◎', 'rgba(52,211,153,0.12)',  '#059669'),
		'risk':      ('◈', 'rgba(248,113,113,0.12)', '#dc2626'),
		'strategy':  ('◆', 'rgba(167,139,250,0.12)', '#7c3aed'),
		'data':      ('□', 'rgba(96,165,250,0.12)',  '#2563eb'),
		'dev':       ('◻', 'rgba(100,116,139,0.12)', '#475569'),
		'sysadmin':  ('◉', 'rgba(20,184,166,0.12)',  '#0f766e'),
		'other':     ('·', 'rgba(100,116,139,0.12)', '#64748b'),
	}

	@app.context_processor
	def _inject_sidebar():
		from collections import defaultdict
		cats: dict[str, list[str]] = defaultdict(list)
		for name in CAPABILITY_REGISTRY:
			cat = _CATEGORY_MAP.get(name, 'other')
			cats[cat].append(name)
		_CAT_ORDER = ['research', 'content', 'strategy', 'analytics', 'hr', 'risk', 'data', 'dev', 'sysadmin', 'other']
		sidebar_groups = [
			(cat, sorted(cats[cat]))
			for cat in _CAT_ORDER
			if cat in cats
		]
		return dict(
			sidebar_groups=sidebar_groups,
			current_path=request.path,
			icon_map=_ICON_MAP,
		)

	@app.template_filter('categorize')
	def categorize_filter(cap_name: str) -> str:
		return _CATEGORY_MAP.get(cap_name, 'other')

	@app.template_filter('cap_icon')
	def cap_icon_filter(cap_name: str) -> str:
		cat = _CATEGORY_MAP.get(cap_name, 'other')
		return _ICON_MAP.get(cat, _ICON_MAP['other'])[0]

	@app.template_filter('cap_icon_style')
	def cap_icon_style_filter(cap_name: str) -> str:
		cat = _CATEGORY_MAP.get(cap_name, 'other')
		_, bg, color = _ICON_MAP.get(cat, _ICON_MAP['other'])
		return f'background:{bg};border-color:{color}33;'

	# Shared service instances (lazy — created once per process)
	_services: dict = {}

	def _get_services() -> dict:
		if _services:
			return _services
		_services['ai_engine'] = OllamaModel()
		_services['search_engine'] = DuckDuckGoSearch()
		_services['template_manager'] = TemplateManager()
		try:
			_services['db_handler'] = DatabaseHandler()
			_services['db_handler'].connect()
		except Exception:
			_services['db_handler'] = None
		try:
			_services['kg_manager'] = KnowledgeGraphManager.from_settings()
			_services['rag_engine'] = RAGEngine(_services['ai_engine'], _services['kg_manager'])
		except Exception:
			_services['rag_engine'] = None
		try:
			from core.company_profile import get_company_profile
			_services['company_profile'] = get_company_profile()
		except Exception:
			_services['company_profile'] = None
		try:
			from core.memory_store import get_memory_store
			_services['memory_store'] = get_memory_store()
		except Exception:
			_services['memory_store'] = None
		try:
			from core.calendar_store import CalendarStore
			_services['calendar_store'] = CalendarStore()
		except Exception:
			_services['calendar_store'] = None
		try:
			from core.notification_bus import get_notification_bus
			_services['notification_bus'] = get_notification_bus()
		except Exception:
			_services['notification_bus'] = None
		try:
			from core.session_store import SessionStore
			_services['session_store'] = SessionStore(data_handler=_services.get('db_handler'))
		except Exception:
			_services['session_store'] = None
		try:
			from core.market_signal_provider import get_market_signal_provider
			_services['market_signal_provider'] = get_market_signal_provider(
				search_engine=_services.get('search_engine'),
			)
		except Exception:
			_services['market_signal_provider'] = None
		return _services

	def _build_instance(cap_name: str, ai_engine_override=None):
		cfg = CAPABILITY_REGISTRY[cap_name]
		svc = _get_services()
		import importlib
		mod = importlib.import_module(cfg['module'])
		cls = getattr(mod, cfg['class'])

		# Route to the correct model tier when the skill declares one
		if ai_engine_override is None:
			try:
				from core.skill_registry import SkillRegistry
				from core.ai_engine import get_ai_engine
				manifest = SkillRegistry.get_instance().get(cap_name)
				tier = getattr(manifest, 'model_tier', 'standard') if manifest else 'standard'
				if tier and tier != 'standard':
					ai_engine_override = get_ai_engine(tier)
			except Exception:
				pass

		dep_map = {
			'ai_engine': ai_engine_override or svc.get('ai_engine'),
			'search_engine': svc.get('search_engine'),
			'db_handler': svc.get('db_handler'),
			'rag_engine': svc.get('rag_engine'),
			'template_manager': svc.get('template_manager'),
			'company_profile': svc.get('company_profile'),
			'market_signal_provider': svc.get('market_signal_provider'),
		}
		needed = {d: dep_map[d] for d in cfg['deps'] if d in dep_map and dep_map[d] is not None}

		# Map dep keys to constructor param names
		param_rename: dict[str, str] = {'db_handler': 'data_handler'}
		kwargs: dict[str, Any] = {
			param_rename.get(k, k): v for k, v in needed.items()
		}
		return cls(**kwargs)

	def _execute_tool(cap_name: str, args: dict):
		"""Execute one capability by name with the same semantics as POST /api/<cap>."""
		cfg = CAPABILITY_REGISTRY[cap_name]
		params = dict(args or {})
		for p in cfg['params']:
			if params.get(p['name']) is None and not p.get('required') and 'default' in p:
				params[p['name']] = p['default']
		instance = _build_instance(cap_name)
		method = getattr(instance, cfg['method'])
		import inspect as _inspect
		sig = _inspect.signature(method)
		call_kwargs = {k: v for k, v in params.items() if k in sig.parameters}
		result = method(**call_kwargs)
		return result if isinstance(result, dict) else {'result': result}

	class _CapProxy:
		"""Callable proxy for one capability instance.

		Calling it runs the registry default method; attribute access
		delegates to a named method on the instance (signature-filtered),
		which is what PipelineRunner step ``method:`` dispatch needs.
		A plain closure has no ``.brief``/``.approval`` attributes, so
		non-default builder methods previously validated then failed.
		"""
		def __init__(self, instance, default_method_name: str):
			self._instance = instance
			self._default = default_method_name

		def _filtered(self, method):
			import inspect

			try:
				sig = inspect.signature(method)
				allowed = set(sig.parameters)
			except (TypeError, ValueError):
				allowed = None

			def _call(**kwargs):
				if allowed is None:
					return method(**kwargs)
				return method(**{k: v for k, v in kwargs.items() if k in allowed})

			return _call

		def __call__(self, **kwargs):
			return self._filtered(getattr(self._instance, self._default))(**kwargs)

		def __getattr__(self, name):
			if name.startswith('_'):
				raise AttributeError(name)
			method = getattr(self._instance, name, None)
			if not callable(method):
				raise AttributeError(name)
			return self._filtered(method)

	class _PlatformShim:
		"""
		Thin shim so PipelineRunner can call capabilities via _build_instance.

		PipelineRunner is annotated against Thuon; this duck-types the one
		method it uses (attribute access returning a callable proxy), so
		the cast at the construction site is deliberate rather than a
		widening.
		"""
		def __getattr__(self, name):
			if name in CAPABILITY_REGISTRY:
				cfg = CAPABILITY_REGISTRY[name]
				instance = _build_instance(name)
				return _CapProxy(instance, str(cfg['method']))
			raise AttributeError(name)

	def _make_pipeline_runner():
		from core.pipeline_runner import PipelineRunner
		return PipelineRunner(_PlatformShim())  # type: ignore[arg-type]

	def _record_run(cap_name: str, params: dict, result, status: str, elapsed, http_status):
		"""Persist a capability run so it can be restored/exported later."""
		try:
			from core.chat_store import get_chat_store
			clean_params = {k: v for k, v in (params or {}).items() if not str(k).startswith('_')}
			return get_chat_store().record_capability_run(
				cap_name, clean_params, result, status=status,
				elapsed=elapsed, http_status=http_status,
				project_id=str((params or {}).get('_project_id') or ''),
			)
		except Exception:
			return None

	def _execute_scheduled_job(job: dict) -> dict:
		"""Run one scheduled job and store its output as a project artifact."""
		from core.chat_store import get_chat_store
		kind = str(job.get('kind') or '')
		target = str(job.get('target') or '')
		params = job.get('params') or {}
		if not isinstance(params, dict):
			params = {}
		metadata: dict = {'job_id': job.get('id'), 'job_name': job.get('name'), 'kind': kind, 'target': target, 'params': params}
		if kind == 'pipeline':
			import yaml as _yaml
			pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
			spec = None
			for ext in ('.yaml', '.yml'):
				path = os.path.join(pipelines_dir, os.path.basename(target) + ext)
				if os.path.exists(path):
					with open(path) as f:
						spec = _yaml.safe_load(f)
					break
			if spec is None:
				raise ValueError(f'Pipeline {target!r} not found')
			result = _make_pipeline_runner().run(spec, params)
			if hasattr(result, 'to_dict'):
				result = result.to_dict()
			content = json.dumps(result if isinstance(result, dict) else {'result': result}, indent=2, default=str)
		elif kind == 'capability':
			result = _execute_tool(target, params)
			content = json.dumps(result, indent=2, default=str)
		elif kind == 'chat_query':
			prompt = str(params.get('prompt') or target or '').strip()
			if not prompt:
				raise ValueError('chat_query job needs a prompt (target or params.prompt)')
			events = list(_chat_events({'messages': [{'role': 'user', 'content': prompt}]}))
			done = next((e for e in reversed(events) if e.get('type') == 'done'), None)
			if done is None:
				raise RuntimeError('chat query produced no result')
			content = str(done.get('reply') or '')
			_raw_calls = done.get('calls') or []
			metadata['calls'] = [c.get('name') for c in _raw_calls if isinstance(c, dict)] if isinstance(_raw_calls, list) else []
			metadata['model'] = done.get('model')
		else:
			raise ValueError(f'Unknown job kind {kind!r}')
		artifact_id = None
		if job.get('project_id'):
			art = get_chat_store().add_artifact(
				job['project_id'], 'scheduled_run', f"{job.get('name') or target} — run", content, metadata=metadata,
			)
			artifact_id = art['id'] if art else None
		return {'artifact_id': artifact_id, 'kind': kind, 'target': target}

	# Register and start the user-schedule runner (idempotent per process)
	try:
		from core.job_scheduler import get_job_runner
		_runner = get_job_runner()
		_runner.register_executor(_execute_scheduled_job)
		_runner.start()
	except Exception:
		pass

	# Register MCP blueprint — exposes all capabilities as MCP tools at POST /mcp
	from core.mcp_server import build_mcp_blueprint
	app.register_blueprint(build_mcp_blueprint(_build_instance))
	# Expose factory so the stdio MCP transport (main.py mcp) can reuse it
	app.instance_factory = _build_instance  # type: ignore[attr-defined]

	# ---------------------------------------------------------------------------
	# Routes
	# ---------------------------------------------------------------------------

	@app.route('/')
	def index():
		return render_template('index.html', capabilities=CAPABILITY_REGISTRY, category_map=_CATEGORY_MAP)

	@app.route('/capability/<cap_name>')
	def capability_page(cap_name):
		if cap_name not in CAPABILITY_REGISTRY:
			flash(f'Capability "{cap_name}" not found.', 'error')
			return render_template('index.html', capabilities=CAPABILITY_REGISTRY), 404
		from datetime import date as _date
		from core.skill_registry import SkillRegistry as _SR

		_manifest = _SR.get_instance().get(cap_name)
		_tier = (_manifest.model_tier if _manifest else None) or CAPABILITY_REGISTRY[cap_name].get('model_tier') or 'standard'
		return render_template('capability.html', cap_name=cap_name, cap_info=CAPABILITY_REGISTRY[cap_name], today=_date.today().isoformat(), model_tier=_tier)

	@app.route('/api/capabilities')
	def list_capabilities():
		from core.skill_registry import SkillRegistry

		registry = SkillRegistry.get_instance()
		out = {}
		for name, cfg in CAPABILITY_REGISTRY.items():
			manifest = registry.get(name) if registry is not None else None
			out[name] = {
				'description': cfg['description'],
				'method': cfg['method'],
				'params': cfg['params'],
				'endpoint': f'/api/{name}',
				'model_tier': (manifest.model_tier if manifest else None) or cfg.get('model_tier') or 'standard',
			}
		return jsonify(out)

	@app.route('/api/<cap_name>', methods=['POST'])
	def run_capability(cap_name):
		if cap_name not in CAPABILITY_REGISTRY:
			return jsonify({'error': f'Capability "{cap_name}" not found'}), 404

		cfg = CAPABILITY_REGISTRY[cap_name]
		body = request.get_json(force=True, silent=True) or {}

		# Coerce types for list params that arrive as JSON strings
		for p in cfg['params']:
			val = body.get(p['name'])
			if val is not None and p['type'] == 'list' and isinstance(val, str):
				try:
					body[p['name']] = json.loads(val)
				except Exception:
					body[p['name']] = [v.strip() for v in val.split(',') if v.strip()]
				val = body[p['name']]
			elif p['name'] == 'contact_details' and isinstance(val, str):
				try:
					body[p['name']] = json.loads(val)
				except Exception:
					body[p['name']] = {}
			elif p['name'] == 'connection_parameters' and isinstance(val, str):
				try:
					body[p['name']] = json.loads(val)
				except Exception:
					body[p['name']] = {}
			if val is None and not p['required'] and 'default' in p:
				body[p['name']] = p['default']

		t0 = time.time()
		try:
			instance = _build_instance(cap_name)
			# Builder-method dispatch: caps in _BUILDER_METHOD_CAPS expose
			# their non-default methods over HTTP via {"method": "..."} so
			# e.g. POST /api/notebook {method:'audio_overview', ...} works
			# outside pipelines (the notebook page relies on this).
			method_name = str(body.pop('method', '') or '')
			if method_name:
				if cap_name not in _BUILDER_METHOD_CAPS or method_name not in _capability_methods(cap_name):
					raise CapabilityInputError(f'capability {cap_name!r} has no method {method_name!r}')
			else:
				method_name = cfg['method']
			method = getattr(instance, method_name)
			import inspect
			sig = inspect.signature(method)
			call_kwargs = {k: v for k, v in body.items() if k in sig.parameters}
			result = method(**call_kwargs)
			elapsed = round(time.time() - t0, 2)

			# Annotate with a confidence block. Results are plain dicts; a
			# capability returning something else is left untouched.
			if isinstance(result, dict) and '_confidence' not in result:
				try:
					from core.confidence import ConfidenceCalibrator
					result = ConfidenceCalibrator().annotate(result)
				except Exception as exc:  # noqa: BLE001
					logger.debug('Confidence scoring skipped for %s: %s', cap_name, exc)

			_run_history.appendleft({
				'cap_name': cap_name, 'params': body,
				'status': 'success', 'elapsed': elapsed,
				'ts': time.time(),
			})
			run_rec = _record_run(cap_name, body, result, 'success', elapsed, 200)
			if isinstance(result, dict) and run_rec:
				result = {**result, '_run_id': run_rec['id']}
			return jsonify(result)
		except CapabilityInputError as exc:
			return jsonify({'status': 'error', 'error': str(exc), 'capability': cap_name}), 400
		except Exception as exc:
			elapsed = round(time.time() - t0, 2)
			_run_history.appendleft({
				'cap_name': cap_name, 'params': body,
				'status': 'error', 'elapsed': elapsed,
				'ts': time.time(),
			})
			_record_run(cap_name, body, {'error': str(exc)}, 'error', elapsed, 500)
			return jsonify({'error': str(exc), 'capability': cap_name}), 500

	@app.route('/api/auth-state', methods=['GET'])
	def auth_state():
		return jsonify({'auth_enabled': bool(_auth_token)})

	@app.route('/logout', methods=['GET', 'POST'])
	def logout():
		session.pop('thuon_token', None)
		return redirect(url_for('login', next='/') if _auth_token else '/')

	@app.route('/api/feedback', methods=['POST'])
	def submit_feedback():
		body = request.get_json(force=True, silent=True) or {}
		message = str(body.get('message') or '').strip()[:5000]
		if not message:
			return jsonify({'error': 'message is required'}), 400
		contact = str(body.get('contact') or '').strip()[:200]
		from core.bundle import writable_data_dir
		fb_dir = writable_data_dir() / 'feedback'
		fb_dir.mkdir(parents=True, exist_ok=True)
		stamp = time.strftime('%Y%m%d-%H%M%S')
		path = fb_dir / f'{stamp}.md'
		path.write_text(
			f'# Feedback\n\nContact: {contact or "(none)"}\n\n{message}\n',
			encoding='utf-8',
		)
		return jsonify({'saved': str(path)}), 201

	@app.route('/api/usage', methods=['GET'])
	def usage_stats():
		from core.chat_store import get_chat_store
		from core.job_scheduler import get_job_store
		_days = request.args.get('days')
		stats = get_chat_store().usage_stats()
		try:
			_days_int = int(_days) if _days else None
			if _days_int is not None and not (0 < _days_int <= 3650):
				_days_int = None
		except Exception:
			_days_int = None
		try:
			stats['ollama'] = get_chat_store().ollama_usage_stats(days=_days_int)
		except Exception:
			pass
		try:
			jobs = get_job_store().list()
			stats['schedules_total'] = len(jobs)
			stats['schedules_enabled'] = sum(1 for j in jobs if j.get('enabled'))
		except Exception:
			stats['schedules_total'] = 0
			stats['schedules_enabled'] = 0
		from core.ollama_usage import is_cloud_model
		stats['model'] = get_settings().get_setting('ollama.model', '')
		stats['model_cloud'] = is_cloud_model(stats['model'],
		                                       get_settings().get_setting('ollama.endpoint', ''))
		stats['billing'] = 'Local-first: Thuon does not bill per token. Cloud models are billed by their provider (e.g. your Ollama Cloud subscription); local models cost only electricity.'
		return jsonify(stats)

	@app.route('/settings')
	def settings_page():
		return render_template('settings.html', passkey_enabled=_passkey_enabled())

	@app.route('/api/models', methods=['GET'])
	def list_models():
		import requests as _requests
		settings = get_settings()
		endpoint = settings.get_setting('ollama.endpoint', 'http://localhost:11434').rstrip('/')
		current = settings.get_setting('ollama.model', '')
		try:
			resp = _requests.get(endpoint + '/api/tags', timeout=10)
			resp.raise_for_status()
			raw = resp.json().get('models') or []
		except Exception as exc:
			return jsonify({'error': f'Ollama unreachable: {exc}', 'models': [], 'current': current}), 502
		models = []
		for m in raw:
			name = str(m.get('name') or '')
			if not name:
				continue
			lower = name.lower()
			kind = 'embedding' if any(k in lower for k in ('embed', 'bge-', 'nomic', 'paraphrase', 'minilm')) else 'chat'
			models.append({
				'name': name,
				'size': m.get('size'),
				'modified_at': m.get('modified_at', ''),
				'kind': kind,
				'cloud': name.endswith(':cloud'),
			})
		models.sort(key=lambda m: (m['kind'] != 'chat', not m['cloud'], m['name']))
		return jsonify({'models': models, 'current': current, 'ollama': 'connected'})

	def _persist_ollama_model(name: str) -> bool:
		"""Update ollama.model/chat_model in config.yaml preserving comments."""
		settings = get_settings()
		path = getattr(settings, 'settings_file_path', None)
		if path is None:
			return False
		try:
			lines = Path(path).read_text(encoding='utf-8').splitlines()
		except Exception:
			return False
		in_ollama = False
		changed = False
		for i, line in enumerate(lines):
			if re.match(r'^ollama:\s*$', line):
				in_ollama = True
				continue
			if in_ollama and re.match(r'^[A-Za-z_][\w-]*:', line):
				break
			if in_ollama:
				m = re.match(r'^(\s*)(model|chat_model):(\s*).*$', line)
				if m:
					lines[i] = f"{m.group(1)}{m.group(2)}: '{name}'"
					changed = True
		if not changed:
			return False
		Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')
		settings.settings.setdefault('ollama', {})['model'] = name
		settings.settings['ollama']['chat_model'] = name
		return True

	@app.route('/api/settings/model', methods=['POST'])
	def set_model():
		import requests as _requests
		body = request.get_json(force=True, silent=True) or {}
		model = str(body.get('model') or '').strip()
		if not model:
			return jsonify({'error': 'model is required'}), 400
		settings = get_settings()
		previous = settings.get_setting('ollama.model', '')
		endpoint = settings.get_setting('ollama.endpoint', 'http://localhost:11434').rstrip('/')
		try:
			resp = _requests.get(endpoint + '/api/tags', timeout=10)
			resp.raise_for_status()
			available = {str(m.get('name') or '') for m in (resp.json().get('models') or [])}
		except Exception as exc:
			return jsonify({'error': f'Ollama unreachable: {exc}'}), 502
		if model not in available:
			return jsonify({'error': f'model {model!r} is not installed/available on Ollama'}), 400
		if not _persist_ollama_model(model):
			return jsonify({'error': 'failed to persist model to config.yaml'}), 500
		# Invalidate cached AI engine so the next call uses the new model.
		try:
			_services['ai_engine'] = OllamaModel()
			if _services.get('rag_engine') is not None and _services.get('kg_manager') is not None:
				_services['rag_engine'] = RAGEngine(_services['ai_engine'], _services['kg_manager'])
		except Exception:
			_services.pop('ai_engine', None)
		return jsonify({'model': model, 'previous': previous})

	@app.route('/health')
	def health():
		svc = _get_services()
		settings = get_settings()
		from core.ollama_usage import is_cloud_model
		_model_name = settings.get_setting('ollama.model', '')
		_ollama_ok = False
		if svc.get('ai_engine'):
			_cache = app.config.setdefault('ollama_ping_cache', {})
			_now = time.time()
			if _now - float(_cache.get('ts') or 0) >= 10:
				try:
					import requests as _rq

					_ep = settings.get_setting('ollama.endpoint', 'http://localhost:11434').rstrip('/')
					_ollama_ok = _rq.get(_ep + '/api/tags', timeout=1.5).ok
				except Exception:
					_ollama_ok = False
				_cache['ts'] = _now
				_cache['ok'] = _ollama_ok
			else:
				_ollama_ok = bool(_cache.get('ok'))
		status: dict[str, Any] = {
			'uptime_s': int(time.time() - _APP_STARTED_AT),
			'status': 'ok',
			'ollama': 'connected' if _ollama_ok else 'unavailable',
			'model': _model_name,
			'model_cloud': is_cloud_model(_model_name, settings.get_setting('ollama.endpoint', '')),
			'postgres': 'connected' if svc.get('db_handler') else 'unavailable',
			'weaviate': 'connected' if svc.get('rag_engine') else 'unavailable',
			'capabilities_registered': len(CAPABILITY_REGISTRY),
		}
		_failures = app.config.setdefault('health_down_since', {})
		for _svc, _key in (('ollama', 'ollama'), ('postgres', 'postgres'), ('weaviate', 'weaviate')):
			_is_up = status.get(_key) == 'connected'
			if _is_up:
				_failures.pop(_svc, None)
			else:
				_failures.setdefault(_svc, time.time())
				status[f'{_key}_down_since'] = int(_failures[_svc])
		try:
			from core.chat_store import get_chat_store
			_u = get_chat_store().ollama_usage_stats()
			status['ollama_usage'] = {
				'events': _u['events'], 'total_tokens': _u['total_tokens'],
				'output_tokens': _u['output_tokens'], 'cloud_output_tokens': _u['cloud_output_tokens'],
				'avg_output_tok_per_sec': _u['avg_output_tok_per_sec'],
				'cache_hit_ratio': _u['cache_hit_ratio'],
			}
		except Exception:
			status['ollama_usage'] = None
		if 'text/html' in (request.headers.get('Accept') or ''):
			return render_template('health.html', health=status)
		return jsonify(status)

	# ── Natural-language dispatch ──────────────────────────────────────────

	@app.route('/api/do', methods=['POST'])
	def nl_dispatch():
		import inspect
		from core.skill_context import build_context
		from core.skill_router import SkillRouter

		body = request.get_json(force=True, silent=True) or {}
		instruction = (body.get('instruction') or '').strip()
		if not instruction:
			return jsonify({'error': 'instruction is required'}), 400

		svc = _get_services()
		router = SkillRouter(ai_engine=svc.get('ai_engine'))

		# Single call returns both name and params atomically — avoids the split-brain
		# where route() and route_with_params() could independently resolve different caps.
		cap_name, params = router.route_with_params(
			instruction,
			allowed_names=set(CAPABILITY_REGISTRY),
		)

		from core.skill_registry import SkillRegistry
		manifest = SkillRegistry.get_instance().get(cap_name)
		skill_only = manifest is not None and bool(manifest.body) and cap_name not in CAPABILITY_REGISTRY
		if cap_name not in CAPABILITY_REGISTRY and not skill_only:
			return jsonify({
				'error': 'Could not route instruction to a known capability',
				'instruction': instruction,
			}), 422

		cfg = CAPABILITY_REGISTRY[cap_name]
		for p in cfg['params']:
			if p['name'] not in params and not p.get('required') and 'default' in p:
				params[p['name']] = p['default']

		# Render SKILL.md body — substitute $ARGUMENTS with the original instruction
		# and inject into any 'prompt' param the capability accepts.
		from core.skill_registry import SkillRegistry
		manifest   = SkillRegistry.get_instance().get(cap_name)
		skill_prompt: str | None = None
		if manifest and manifest.body:
			skill_prompt = manifest.body.replace('$ARGUMENTS', instruction)

		t0 = time.time()
		if skill_only:
			from core.skill_runner import SkillRunner
			try:
				svc = _get_services()
				ai = svc.get('ai_engine')
				res = SkillRunner(cap_name, ai).run(instruction=instruction)
				skill_prompt = manifest.body.replace('$ARGUMENTS', instruction) if manifest and manifest.body else None
				return jsonify({'capability': cap_name, 'params': params, 'result': res, 'elapsed': round(time.time() - t0, 2), 'routed_by': 'markdown_skill', 'skill_prompt': skill_prompt})
			except Exception as exc:
				return jsonify({'error': str(exc), 'capability': cap_name}), 500

		try:
			instance = _build_instance(cap_name)
			method   = getattr(instance, cfg['method'])
			sig      = inspect.signature(method)

			# Inject SkillContext if the method declares a `context` parameter
			call_kwargs = {k: v for k, v in params.items() if k in sig.parameters}
			# Inject rendered SKILL.md body as 'prompt' without polluting params
			if skill_prompt and 'prompt' in sig.parameters and 'prompt' not in call_kwargs:
				call_kwargs['prompt'] = skill_prompt
			if 'context' in sig.parameters:
				session_id = request.headers.get('X-Session-Id', '')
				call_kwargs['context'] = build_context(svc, session_id=session_id)

			result  = method(**call_kwargs)
			elapsed = round(time.time() - t0, 2)
			_run_history.appendleft({
				'cap_name': cap_name, 'params': params,
				'status': 'success', 'elapsed': elapsed,
				'ts': time.time(),
			})
			return jsonify({
				'capability':   cap_name,
				'params':       params,
				'result':       result,
				'elapsed':      elapsed,
				'routed_by':    'skill_router',
				'skill_prompt': skill_prompt,
			})
		except Exception as exc:
			elapsed = round(time.time() - t0, 2)
			_run_history.appendleft({
				'cap_name': cap_name, 'params': params,
				'status': 'error', 'elapsed': elapsed,
				'ts': time.time(),
			})
			return jsonify({'error': str(exc), 'capability': cap_name}), 500

	# ── Model tool-calling chat ────────────────────────────────────────────
	# The model (not the platform router) chooses tools and arguments;
	# stream_chat yields tool_start/tool_end/done events as it works.

	def _chat_events(body: dict):
		from core.chat_tools import stream_chat
		settings = get_settings()
		endpoint = settings.get_setting('ollama.endpoint', 'http://localhost:11434')
		model = settings.get_setting('ollama.model', 'deepseek-r1')
		messages = body.get('messages') or []
		conversation_id = str(body.get('conversation_id') or '')
		system_extra = str(body.get('system_extra') or '')
		store = None
		project_id = ''
		if conversation_id:
			try:
				from core.chat_store import get_chat_store
				store = get_chat_store()
				conv = store.get_conversation(conversation_id)
				if conv:
					project_id = conv['project_id']
					project = store.get_project(project_id)
					parts: list[str] = []
					if project and (project.get('instructions') or '').strip():
						parts.append('Project instructions:\n' + project['instructions'].strip())
					parts.append(store.project_context_text(conv['project_id']))
					context = '\n\n'.join(p for p in parts if p and p.strip())
					if context:
						system_extra = (system_extra + '\n\n' + context).strip()
			except Exception:
				store = None
		try:
			from core.rag_index import format_context, search_system
			last_user_text = next(
				(str(m.get('content') or '') for m in reversed(messages)
				 if isinstance(m, dict) and m.get('role') == 'user'),
				'',
			)
			wants_rag = bool(body.get('rag')) or bool(re.search(
				r'\b(capabilit|skills?|architect|how does|how do|which|workflow|pipeline|module|rag|config|endpoint|where is)\b',
				last_user_text.lower(),
			))
			if wants_rag and last_user_text:
				cap_name = str(body.get('capability_name') or '')
				rag_query = f'{cap_name} {last_user_text}'.strip() if cap_name else last_user_text
				hits = [h for h in search_system(rag_query, top_k=5) if h['score'] >= 2.0]
				if hits:
					system_extra = (
						system_extra
						+ '\n\nRetrieved Thuon system knowledge for this question (cite by title):\n'
						+ format_context(hits)
					).strip()
		except Exception:
			pass
		for event in stream_chat(
			messages, CAPABILITY_REGISTRY, _execute_tool, endpoint, model,
			system_extra=system_extra,
		):
			if event.get('type') == 'done' and store is not None and conversation_id:
				try:
					last_user = next(
						(str(m.get('content') or '') for m in reversed(messages)
						 if isinstance(m, dict) and m.get('role') == 'user'),
						'',
					)
					if last_user:
						store.append_message(conversation_id, 'user', last_user)
					_raw_calls = event.get('calls') or []
					calls = [c for c in _raw_calls if isinstance(c, dict) and not c.get('meta')] if isinstance(_raw_calls, list) else []
					store.append_message(conversation_id, 'assistant', str(event.get('reply') or ''), tool_calls=calls)
					# Substantive tool results become project artifacts (documents).
					for call in calls:
						encoded = json.dumps(call.get('result'), default=str)
						if project_id and len(encoded) > 800:
							store.add_artifact(
								project_id, 'tool_result',
								f"{str(call.get('name') or 'tool').replace('_', ' ').title()} result",
								encoded,
								metadata={
									'capability': call.get('name'), 'status': call.get('status'),
									'elapsed': call.get('elapsed'), 'arguments': call.get('arguments'),
									'conversation_id': conversation_id,
								},
							)
				except Exception:
					pass
			yield event

	@app.route('/api/chat', methods=['POST'])
	def chat_tool_calling():
		body = request.get_json(force=True, silent=True) or {}
		try:
			events = list(_chat_events(body))
		except Exception as exc:
			return jsonify({'error': f'Chat model call failed: {exc}'}), 502
		done = next((e for e in reversed(events) if e.get('type') == 'done'), None)
		return jsonify(done or {'error': 'Chat produced no result'}), 200 if done else 502

	@app.route('/api/chat/stream', methods=['POST'])
	def chat_tool_calling_stream():
		body = request.get_json(force=True, silent=True) or {}

		def _gen():
			try:
				for event in _chat_events(body):
					yield 'data: ' + json.dumps(event, default=str) + '\n\n'
			except Exception as exc:
				yield 'data: ' + json.dumps({'type': 'error', 'message': f'Chat model call failed: {exc}'}) + '\n\n'

		return Response(_gen(), mimetype='text/event-stream')

	# ── Chat organisation: projects, conversations, attachments ───────────

	@app.route('/api/chat/projects', methods=['GET', 'POST'])
	def chat_projects():
		from core.chat_store import get_chat_store
		store = get_chat_store()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			project = store.create_project(str(body.get('name') or 'Untitled project'), str(body.get('instructions') or ''))
			return jsonify(project), 201
		return jsonify({'projects': store.list_projects()})

	@app.route('/api/chat/projects/<project_id>', methods=['GET'])
	def chat_project_detail(project_id):
		from core.chat_store import get_chat_store
		project = get_chat_store().get_project(project_id)
		if project is None:
			return jsonify({'error': 'Project not found'}), 404
		return jsonify(project)

	@app.route('/api/chat/projects/<project_id>/update', methods=['POST'])
	def chat_project_update(project_id):
		from core.chat_store import get_chat_store
		body = request.get_json(force=True, silent=True) or {}
		project = get_chat_store().update_project(
			project_id,
			name=str(body['name']) if 'name' in body else None,
			instructions=str(body['instructions']) if 'instructions' in body else None,
		)
		if project is None:
			return jsonify({'error': 'Project not found'}), 404
		return jsonify(project)

	@app.route('/api/chat/projects/<project_id>/delete', methods=['POST'])
	def chat_project_delete(project_id):
		from core.chat_store import get_chat_store
		if not get_chat_store().delete_project(project_id):
			return jsonify({'error': 'Project not found'}), 404
		return jsonify({'deleted': project_id})

	@app.route('/api/chat/conversations', methods=['GET', 'POST'])
	def chat_conversations():
		from core.chat_store import get_chat_store
		store = get_chat_store()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			conv = store.create_conversation(str(body.get('project_id') or ''), str(body.get('title') or ''))
			if conv is None:
				return jsonify({'error': 'Project not found'}), 404
			return jsonify(conv), 201
		return jsonify({'conversations': store.list_conversations(request.args.get('project_id') or None)})

	@app.route('/api/chat/conversations/<conversation_id>', methods=['GET'])
	def chat_conversation_detail(conversation_id):
		from core.chat_store import get_chat_store
		conv = get_chat_store().get_conversation(conversation_id)
		if conv is None:
			return jsonify({'error': 'Conversation not found'}), 404
		return jsonify(conv)

	@app.route('/api/chat/conversations/<conversation_id>/rename', methods=['POST'])
	def chat_conversation_rename(conversation_id):
		from core.chat_store import get_chat_store
		body = request.get_json(force=True, silent=True) or {}
		conv = get_chat_store().rename_conversation(conversation_id, str(body.get('title') or ''))
		if conv is None:
			return jsonify({'error': 'Conversation not found'}), 404
		return jsonify(conv)

	@app.route('/api/chat/conversations/<conversation_id>/duplicate', methods=['POST'])
	def chat_conversation_duplicate(conversation_id):
		from core.chat_store import get_chat_store
		body = request.get_json(force=True, silent=True) or {}
		conv = get_chat_store().duplicate_conversation(conversation_id, str(body.get('title') or ''))
		if conv is None:
			return jsonify({'error': 'Conversation not found'}), 404
		return jsonify(conv), 201

	@app.route('/api/chat/projects/<project_id>/export.zip')
	def chat_project_export(project_id):
		import io
		import json as _json
		import zipfile

		from flask import send_file

		from core.chat_store import get_chat_store

		store = get_chat_store()
		project = store.get_project(project_id)
		if project is None:
			return jsonify({'error': 'Project not found'}), 404
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
			zf.writestr('project.json', _json.dumps(project, indent=2, default=str))
			for conv in store.list_conversations(project_id):
				full = store.get_conversation(conv['id'])
				if full is None:
					continue
				lines = ['# ' + (full.get('title') or 'Conversation'), '']
				for m in full.get('messages') or []:
					lines.append('## ' + str(m.get('role') or ''))
					lines.append('')
					lines.append(str(m.get('content') or ''))
					lines.append('')
				safe = ''.join(c if c.isalnum() or c in ' _-' else '_' for c in (full.get('title') or 'conversation'))[:60]
				zf.writestr(f'conversations/{conv["id"]}-{safe}.md', '\n'.join(lines))
			for art in store.list_artifacts(project_id):
				safe = ''.join(c if c.isalnum() or c in ' _-' else '_' for c in (art.get('title') or 'artifact'))[:60]
				zf.writestr(f'artifacts/{art["id"]}-{safe}.md', str(art.get('content') or ''))
		buf.seek(0)
		return send_file(buf, mimetype='application/zip', as_attachment=True,
		                 download_name=f'thuon-project-{project_id}.zip')

	@app.route('/api/chat/conversations/<conversation_id>/delete', methods=['POST'])
	def chat_conversation_delete(conversation_id):
		from core.chat_store import get_chat_store
		if not get_chat_store().delete_conversation(conversation_id):
			return jsonify({'error': 'Conversation not found'}), 404
		return jsonify({'deleted': conversation_id})

	@app.route('/api/chat/attachments', methods=['GET', 'POST'])
	def chat_attachments():
		from core.chat_store import get_chat_store
		store = get_chat_store()
		if request.method == 'POST':
			project_id = (request.form.get('project_id') or '')
			upload = request.files.get('file')
			if upload is None or not upload.filename:
				return jsonify({'error': 'No file provided'}), 400
			blob = upload.read()
			if len(blob) > 25 * 1024 * 1024:
				return jsonify({'error': 'Attachment exceeds the 25 MB limit'}), 413
			att = store.add_attachment(project_id, upload.filename, upload.mimetype or '', blob)
			if att is None:
				return jsonify({'error': 'Project not found'}), 404
			att.pop('extracted_text', None)
			return jsonify(att), 201
		return jsonify({'attachments': store.list_attachments(request.args.get('project_id') or None)})

	@app.route('/api/chat/attachments/<attachment_id>/delete', methods=['POST'])
	def chat_attachment_delete(attachment_id):
		from core.chat_store import get_chat_store
		if not get_chat_store().delete_attachment(attachment_id):
			return jsonify({'error': 'Attachment not found'}), 404
		return jsonify({'deleted': attachment_id})

	@app.route('/api/chat/attachments/<attachment_id>/file', methods=['GET'])
	def chat_attachment_file(attachment_id):
		from core.chat_store import get_chat_store
		from flask import send_file
		att = get_chat_store().get_attachment(attachment_id, include_text=True)
		if att is None:
			return jsonify({'error': 'Attachment not found'}), 404
		return send_file(att['stored_path'], download_name=att['filename'])

	# ── Project artifacts: documents, pipeline output, saved answers ──────

	def _artifact_markdown(art: dict) -> str:
		content = art.get('content') or ''
		lines = [f"# {art.get('title') or 'Artifact'}", '']
		try:
			data = json.loads(content)
		except Exception:
			return '\n'.join(lines) + content
		if isinstance(data, dict):
			used = False
			for key, value in data.items():
				if isinstance(value, str) and len(value) > 40:
					lines += [f'## {str(key).replace("_", " ").title()}', '', value, '']
					used = True
			if not used:
				lines += ['```json', json.dumps(data, indent=2, default=str)[:20000], '```']
		else:
			lines.append(content[:20000])
		return '\n'.join(lines)

	@app.route('/api/chat/projects/<project_id>/artifacts', methods=['GET', 'POST'])
	def chat_project_artifacts(project_id):
		from core.chat_store import get_chat_store
		store = get_chat_store()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			content = body.get('content')
			if not isinstance(content, str):
				content = json.dumps(content, indent=2, default=str) if content is not None else ''
			art = store.add_artifact(
				project_id,
				str(body.get('kind') or 'document'),
				str(body.get('title') or 'Untitled document'),
				content,
				metadata=body.get('metadata') if isinstance(body.get('metadata'), dict) else {},
			)
			if art is None:
				return jsonify({'error': 'Project not found'}), 404
			return jsonify(art), 201
		if store.get_project(project_id) is None:
			return jsonify({'error': 'Project not found'}), 404
		return jsonify({'artifacts': store.list_artifacts(project_id)})

	@app.route('/api/chat/artifacts/<artifact_id>', methods=['GET'])
	def chat_artifact_detail(artifact_id):
		from core.chat_store import get_chat_store
		art = get_chat_store().get_artifact(artifact_id)
		if art is None:
			return jsonify({'error': 'Artifact not found'}), 404
		return jsonify(art)

	@app.route('/api/chat/artifacts/<artifact_id>/download', methods=['GET'])
	def chat_artifact_download(artifact_id):
		from core.chat_store import get_chat_store
		art = get_chat_store().get_artifact(artifact_id)
		if art is None:
			return jsonify({'error': 'Artifact not found'}), 404
		fmt = (request.args.get('format') or 'md').lower()
		stem = re.sub(r'[^A-Za-z0-9._-]+', '-', str(art.get('title') or 'artifact')).strip('-')[:60] or 'artifact'
		if fmt == 'json':
			payload, mime, ext = art.get('content') or '{}', 'application/json', 'json'
		elif fmt == 'txt':
			payload, mime, ext = art.get('content') or '', 'text/plain', 'txt'
		else:
			payload, mime, ext = _artifact_markdown(art), 'text/markdown', 'md'
		return Response(payload, mimetype=mime, headers={'Content-Disposition': f'attachment; filename="{stem}.{ext}"'})

	@app.route('/api/chat/artifacts/<artifact_id>/delete', methods=['POST'])
	def chat_artifact_delete(artifact_id):
		from core.chat_store import get_chat_store
		if not get_chat_store().delete_artifact(artifact_id):
			return jsonify({'error': 'Artifact not found'}), 404
		return jsonify({'deleted': artifact_id})

	# ── User schedules: pipelines, capabilities, chat queries ─────────────

	@app.route('/api/chat/schedules', methods=['GET', 'POST'])
	def chat_schedules():
		from core.job_scheduler import get_job_store
		store = get_job_store()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			kind = str(body.get('kind') or '')
			if kind not in ('pipeline', 'capability', 'chat_query'):
				return jsonify({'error': "kind must be 'pipeline', 'capability' or 'chat_query'"}), 400
			params = body.get('params') if isinstance(body.get('params'), dict) else {}
			job = store.create(
				str(body.get('project_id') or ''), str(body.get('name') or 'Untitled schedule'),
				kind, str(body.get('target') or ''), params,
				str(body.get('schedule') or ''), enabled=bool(body.get('enabled', True)),
			)
			if job is None:
				return jsonify({'error': 'Invalid schedule spec (use every:30m, every:6h, daily:08:00, weekly:monday:09:00 or cron:m h dom mon dow)'}), 400
			return jsonify(job), 201
		return jsonify({'schedules': store.list(request.args.get('project_id') or None)})

	@app.route('/api/chat/schedules/<job_id>/update', methods=['POST'])
	def chat_schedule_update(job_id):
		from core.job_scheduler import get_job_store
		body = request.get_json(force=True, silent=True) or {}
		fields = {}
		for key in ('name', 'kind', 'target', 'params', 'schedule', 'enabled'):
			if key in body:
				fields[key] = body[key]
		job = get_job_store().update(job_id, **fields)
		if job is None:
			return jsonify({'error': 'Schedule not found or invalid spec'}), 404
		return jsonify(job)

	@app.route('/api/chat/schedules/<job_id>/run', methods=['POST'])
	def chat_schedule_run_now(job_id):
		from core.job_scheduler import get_job_runner, get_job_store
		job = get_job_store().get(job_id)
		if job is None:
			return jsonify({'error': 'Schedule not found'}), 404
		outcome = get_job_runner().run_job(job, scheduled=False)
		return jsonify({'outcome': outcome, 'schedule': get_job_store().get(job_id)})

	@app.route('/api/chat/schedules/<job_id>/delete', methods=['POST'])
	def chat_schedule_delete(job_id):
		from core.job_scheduler import get_job_store
		if not get_job_store().delete(job_id):
			return jsonify({'error': 'Schedule not found'}), 404
		return jsonify({'deleted': job_id})

	# ── Agent terminals (tmux-backed coding-agent sessions) ────────────────

	def _term_manager():
		from core.agent_terminal import get_agent_terminal_manager
		return get_agent_terminal_manager()

	def _term_error(exc):
		if isinstance(exc, ValueError):
			return jsonify({'error': str(exc)}), 400
		return jsonify({'error': str(exc)}), 502

	def _term_bool(value: Any, default: bool = False) -> bool:
		if value is None:
			return default
		if isinstance(value, bool):
			return value
		return str(value).strip().lower() in ('true', '1', 'yes', 'on')

	@app.route('/terminals')
	def terminals_page():
		return render_template('terminals.html')

	@app.route('/terminals/share/<session_id>')
	def terminals_share_page(session_id):
		return render_template('terminals.html')

	@app.route('/api/fs/list-dir', methods=['GET'])
	def fs_list_dir():
		"""List subdirectories of a path (for the anchored folder picker)."""
		raw = (request.args.get('path') or '~').strip() or '~'
		target = Path(raw).expanduser()
		prefix = ''
		if not target.is_dir():
			prefix = target.name
			target = target.parent
		if not target.is_dir():
			return jsonify({'error': f'not a directory: {target}'}), 400
		include_files = (request.args.get('files') or '').lower() in ('1', 'true', 'yes')
		entries = []
		try:
			for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
				if child.name.startswith('.'):
					continue
				if prefix and not child.name.lower().startswith(prefix.lower()):
					continue
				try:
					if child.is_dir():
						entries.append({'name': child.name, 'path': str(child), 'type': 'dir'})
					elif include_files and child.is_file():
						entries.append({'name': child.name, 'path': str(child), 'type': 'file'})
				except OSError:
					continue
		except OSError as exc:
			return jsonify({'error': str(exc)}), 400
		return jsonify({
			'path': str(target),
			'parent': str(target.parent) if target.parent != target else '',
			'prefix': prefix,
			'entries': entries[:200],
		})

	@app.route('/api/fs/open', methods=['POST'])
	def fs_open():
		"""Open a local path in Finder or the editor (local-first app)."""
		import subprocess
		body = request.get_json(force=True, silent=True) or {}
		raw = str(body.get('path') or '').strip()
		if not raw:
			return jsonify({'error': 'path is required'}), 400
		target = Path(raw).expanduser()
		if not target.exists():
			return jsonify({'error': f'path does not exist: {target}'}), 404
		mode = str(body.get('target') or 'finder').lower()
		try:
			if mode == 'editor':
				editor = str(body.get('editor') or 'Visual Studio Code')
				try:
					subprocess.run(['open', '-a', editor, str(target)], timeout=10, check=True,
					               capture_output=True, text=True)
				except Exception:
					subprocess.run(['code', str(target)], timeout=10, check=True,
					               capture_output=True, text=True)
			elif mode == 'reveal':
				subprocess.run(['open', '-R', str(target)], timeout=10, check=True,
				               capture_output=True, text=True)
			else:
				subprocess.run(['open', str(target)], timeout=10, check=True,
				               capture_output=True, text=True)
		except Exception as exc:
			return jsonify({'error': str(exc)[:300]}), 502
		return jsonify({'opened': str(target), 'target': mode})

	@app.route('/api/agent-terminals', methods=['GET', 'POST'])
	def agent_terminals():
		mgr = _term_manager()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			if not mgr.available():
				return jsonify({'error': 'tmux is not available on this machine'}), 503
			try:
				common: dict[str, Any] = dict(
					label=str(body.get('label') or ''),
					command=body.get('command') or None, cwd=str(body.get('cwd') or ''),
					worktree=_term_bool(body.get('worktree'), False),
					branch=str(body.get('branch') or ''),
					cols=int(body.get('cols') or 120), rows=int(body.get('rows') or 36),
					env=body.get('env') if isinstance(body.get('env'), dict) else None,
					project_id=str(body.get('project_id') or ''),
					harness_session_id=str(body.get('harness_session_id') or ''),
					auto_continue=_term_bool(body.get('auto_continue'), False),
					auto_continue_text=str(body.get('auto_continue_text') or 'continue'),
					auto_resume_goal=_term_bool(body.get('auto_resume_goal'), True),
					idle_seconds=int(body.get('idle_seconds') if body.get('idle_seconds') is not None else 20),
					auto_resume_dead=_term_bool(body.get('auto_resume_dead'), False),
					stalled_seconds=int(body.get('stalled_seconds') if body.get('stalled_seconds') is not None else 180),
					max_auto_per_hour=int(body.get('max_auto_per_hour') if body.get('max_auto_per_hour') is not None else 20),
					initial_prompt=str(body.get('initial_prompt') or ''),
					supervisor_enabled=_term_bool(body.get('supervisor_enabled'), False),
					supervisor_threshold=float(body.get('supervisor_threshold') if body.get('supervisor_threshold') is not None else 0.75),
					supervisor_dry_run=_term_bool(body.get('supervisor_dry_run'), False),
					supervisor_model=str(body.get('supervisor_model') or ''),
					supervisor_proactive=_term_bool(body.get('supervisor_proactive'), True),
					plan_first=_term_bool(body.get('plan_first'), False),
					plan_max_rounds=int(body.get('plan_max_rounds') if body.get('plan_max_rounds') is not None else 3),
					plan_ready_threshold=float(body.get('plan_ready_threshold') if body.get('plan_ready_threshold') is not None else 0.75),
					spec_first=_term_bool(body.get('spec_first'), False),
					spec_max_rounds=int(body.get('spec_max_rounds') if body.get('spec_max_rounds') is not None else 4),
					spec_ready_threshold=float(body.get('spec_ready_threshold') if body.get('spec_ready_threshold') is not None else 0.8),
					competitive_research_level=str(body.get('competitive_research_level') or 'deep'),
					domain_research_level=str(body.get('domain_research_level') or 'deep'),
				)
				kind = str(body.get('kind') or 'shell')
				if body.get('template_id'):
					overrides = {k: body[k] for k in mgr._TEMPLATE_KEYS if k in body}
					overrides.pop('initial_prompt', None)
					if body.get('initial_prompt'):
						overrides['initial_prompt'] = body['initial_prompt']
					rec = mgr.create_from_template(str(body['template_id']), overrides)
				else:
					rec = mgr.create_session(kind=kind, **common)
				sessions = [rec]
				for extra_kind in body.get('matrix_kinds') or []:
					extra_kind = str(extra_kind).strip()
					if not extra_kind or extra_kind == kind:
						continue
					kw: dict[str, Any] = {**common, 'label': f"{common['label'] or kind} · {extra_kind}"}
					sessions.append(mgr.create_session(kind=extra_kind, **kw))
				if len(sessions) > 1:
					rec = {**rec, 'sessions': sessions}
			except ValueError as exc:
				return _term_error(exc)
			except Exception as exc:
				return _term_error(exc)
			return jsonify(rec), 201
		sessions = mgr.list_sessions(
			request.args.get('project_id') or None,
			q=(request.args.get('q') or ''), state=(request.args.get('state') or ''),
			harness=(request.args.get('harness') or ''),
			include_archived=_term_bool(request.args.get('include_archived'), False),
			include_deleted=_term_bool(request.args.get('include_deleted'), False),
		)
		return jsonify({'sessions': sessions, 'tmux_available': mgr.available(),
		                'harnesses': mgr.available_harnesses(),
		                'autopilot_paused': mgr.get_autopilot_paused()})

	@app.route('/api/agent-terminals/<session_id>', methods=['GET'])
	def agent_terminal_detail(session_id):
		try:
			return jsonify(_term_manager().capture(session_id))
		except ValueError as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/prompt', methods=['POST'])
	def agent_terminal_prompt(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().prompt(session_id, str(body.get('text') or ''), enter=body.get('enter', True) is not False))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/keys', methods=['POST'])
	def agent_terminal_keys(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().send_keys(session_id, list(body.get('keys') or [])))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/type', methods=['POST'])
	def agent_terminal_type(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().send_text(session_id, str(body.get('text') or '')))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/select-options', methods=['POST'])
	def agent_terminal_select_options(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().apply_selection(
				session_id, list(body.get('indexes') or []), source='manual'))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/interrupt', methods=['POST'])
	def agent_terminal_interrupt(session_id):
		try:
			return jsonify(_term_manager().interrupt(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/resize', methods=['POST'])
	def agent_terminal_resize(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().resize(session_id, int(body.get('cols') or 120), int(body.get('rows') or 36)))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/kill', methods=['POST'])
	def agent_terminal_kill(session_id):
		try:
			return jsonify(_term_manager().kill_session(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/resume', methods=['POST'])
	def agent_terminal_resume(session_id):
		try:
			return jsonify(_term_manager().resume(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/restart', methods=['POST'])
	def agent_terminal_restart(session_id):
		try:
			return jsonify(_term_manager().restart(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/clear-history', methods=['POST'])
	def agent_terminal_clear_history(session_id):
		try:
			return jsonify(_term_manager().clear_history(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/restore', methods=['POST'])
	def agent_terminal_restore(session_id):
		try:
			return jsonify(_term_manager().restore_session(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/delete', methods=['POST'])
	def agent_terminal_delete(session_id):
		body = request.get_json(force=True, silent=True) or {}
		if not _term_manager().delete_session(session_id, purge=_term_bool(body.get('purge'), False)):
			return jsonify({'error': 'Session not found'}), 404
		return jsonify({'deleted': session_id, 'purged': _term_bool(body.get('purge'), False)})

	@app.route('/api/agent-terminals/<session_id>/events', methods=['POST'])
	def agent_terminal_event(session_id):
		# Structured harness events (e.g. Claude Code hooks curling in).
		body = request.get_json(force=True, silent=True) or {}
		try:
			rec = _term_manager().record_event(
				session_id, str(body.get('type') or 'event'),
				label=str(body.get('label') or ''), data=body.get('data') if isinstance(body.get('data'), dict) else {},
			)
			return jsonify({'ok': True, 'state': rec.get('state')})
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/settings', methods=['POST'])
	def agent_terminal_settings(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			rec = _term_manager().update_settings(
				session_id,
				auto_continue=_term_bool(body.get('auto_continue')),
				auto_continue_text=body.get('auto_continue_text'),
				auto_resume_goal=_term_bool(body.get('auto_resume_goal')),
				idle_seconds=body.get('idle_seconds'),
				auto_resume_dead=_term_bool(body.get('auto_resume_dead')),
				stalled_seconds=body.get('stalled_seconds'),
				max_auto_per_hour=body.get('max_auto_per_hour'),
				supervisor_enabled=_term_bool(body.get('supervisor_enabled')),
				supervisor_threshold=body.get('supervisor_threshold'),
				supervisor_dry_run=_term_bool(body.get('supervisor_dry_run')),
				supervisor_model=body.get('supervisor_model'),
				supervisor_proactive=_term_bool(body.get('supervisor_proactive')),
				plan_first=_term_bool(body.get('plan_first')),
				plan_max_rounds=body.get('plan_max_rounds'),
				plan_ready_threshold=body.get('plan_ready_threshold'),
				spec_first=_term_bool(body.get('spec_first')),
				spec_max_rounds=body.get('spec_max_rounds'),
				spec_ready_threshold=body.get('spec_ready_threshold'),
				competitive_research_level=body.get('competitive_research_level'),
				domain_research_level=body.get('domain_research_level'),
			)
			return jsonify(rec)
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/log', methods=['GET'])
	def agent_terminal_log(session_id):
		try:
			text = _term_manager().log_text(session_id)
		except Exception as exc:
			return _term_error(exc)
		return Response(text, mimetype='text/plain; charset=utf-8',
		                headers={'Content-Disposition': f'attachment; filename="{session_id}.log"'})

	@app.route('/api/agent-terminals/<session_id>/meta', methods=['POST'])
	def agent_terminal_meta(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().update_session_meta(
				session_id, label=body.get('label'), project_id=body.get('project_id'),
				pinned=_term_bool(body.get('pinned')), archived=_term_bool(body.get('archived'))))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/git-status', methods=['GET'])
	def agent_terminal_git_status(session_id):
		try:
			return jsonify(_term_manager().git_status(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/cleanup-worktree', methods=['POST'])
	def agent_terminal_cleanup_worktree(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().cleanup_worktree(session_id, force=_term_bool(body.get('force'), False)))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/export.zip', methods=['GET'])
	def agent_terminal_export(session_id):
		try:
			blob = _term_manager().export_bundle(session_id)
		except Exception as exc:
			return _term_error(exc)
		return Response(blob, mimetype='application/zip',
		                headers={'Content-Disposition': f'attachment; filename="{session_id}-bundle.zip"'})

	@app.route('/api/agent-terminals/<session_id>/summary', methods=['GET'])
	def agent_terminal_summary(session_id):
		try:
			text = _term_manager().share_summary(session_id)
		except Exception as exc:
			return _term_error(exc)
		return Response(text, mimetype='text/markdown; charset=utf-8')

	@app.route('/api/agent-terminals/<session_id>/attach-project', methods=['POST'])
	def agent_terminal_attach_project(session_id):
		from core.chat_store import get_chat_store
		body = request.get_json(force=True, silent=True) or {}
		project_id = str(body.get('project_id') or '')
		if not project_id:
			return jsonify({'error': 'project_id is required'}), 400
		try:
			text = _term_manager().share_summary(session_id)
			rec = _term_manager().get_session(session_id) or {}
			art = get_chat_store().add_artifact(
				project_id, 'terminal-session', f"Agent session {rec.get('label') or session_id}",
				text, metadata={'session_id': session_id, 'kind': rec.get('kind')})
		except Exception as exc:
			return _term_error(exc)
		if art is None:
			return jsonify({'error': 'Project not found'}), 404
		return jsonify(art), 201

	@app.route('/api/agent-terminals/supervisor-log', methods=['GET'])
	def agent_supervisor_log_all():
		try:
			entries = _term_manager().list_supervisor_log(
				request.args.get('session_id') or None,
				limit=int(request.args.get('limit') or 100))
			return jsonify({'entries': entries})
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/supervisor-log', methods=['GET'])
	def agent_terminal_supervisor_log(session_id):
		try:
			entries = _term_manager().list_supervisor_log(
				session_id, limit=int(request.args.get('limit') or 100))
			return jsonify({'session_id': session_id, 'entries': entries})
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/intent', methods=['GET', 'POST'])
	def agent_terminal_intent(session_id):
		mgr = _term_manager()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			try:
				return jsonify(mgr.save_intent(session_id, body)), 201
			except Exception as exc:
				return _term_error(exc)
		return jsonify({'intent': mgr.get_intent(session_id)})

	@app.route('/api/agent-terminals/<session_id>/intent/delete', methods=['POST'])
	def agent_terminal_intent_delete(session_id):
		if not _term_manager().delete_intent(session_id):
			return jsonify({'error': 'No intent for this session'}), 404
		return jsonify({'deleted': session_id})

	@app.route('/api/agent-terminals/<session_id>/intent/interview/start', methods=['POST'])
	def agent_intent_interview_start(session_id):
		try:
			return jsonify(_term_manager().start_interview(session_id)), 201
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/intent/interview/answer', methods=['POST'])
	def agent_intent_interview_answer(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().interview_answer(session_id, str(body.get('answer') or '')))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/plan', methods=['GET'])
	def agent_terminal_plan_get(session_id):
		try:
			return jsonify({'plan': _term_manager().get_plan(session_id)})
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/plan/request', methods=['POST'])
	def agent_terminal_plan_request(session_id):
		try:
			return jsonify(_term_manager().request_plan(session_id, source='manual')), 201
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/plan/approve', methods=['POST'])
	def agent_terminal_plan_approve(session_id):
		try:
			return jsonify(_term_manager().approve_plan(session_id, source='manual'))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/plan/revise', methods=['POST'])
	def agent_terminal_plan_revise(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().revise_plan(session_id, issues=body.get('issues')))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/plan/abandon', methods=['POST'])
	def agent_terminal_plan_abandon(session_id):
		try:
			return jsonify(_term_manager().abandon_plan(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/spec', methods=['GET'])
	def agent_terminal_spec_get(session_id):
		try:
			return jsonify({'spec': _term_manager().get_spec(session_id)})
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/spec/request', methods=['POST'])
	def agent_terminal_spec_request(session_id):
		try:
			return jsonify(_term_manager().request_spec(session_id, source='manual')), 201
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/spec/approve', methods=['POST'])
	def agent_terminal_spec_approve(session_id):
		try:
			return jsonify(_term_manager().approve_spec(session_id, source='manual'))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/spec/revise', methods=['POST'])
	def agent_terminal_spec_revise(session_id):
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(_term_manager().revise_spec(session_id, issues=body.get('issues')))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/spec/abandon', methods=['POST'])
	def agent_terminal_spec_abandon(session_id):
		try:
			return jsonify(_term_manager().abandon_spec(session_id))
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/spec/research', methods=['GET', 'POST'])
	def agent_terminal_competitive_research(session_id):
		mgr = _term_manager()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			try:
				rec = mgr.get_session(session_id)
				if rec is None:
					return jsonify({'error': f'unknown agent session {session_id!r}'}), 400
				cached = mgr.get_competitive_research(session_id)
				if cached and not _term_bool(body.get('force'), False):
					return jsonify({**cached, 'cached': True})
				if mgr.competitive_research_fn is not None:
					return jsonify(mgr.run_competitive_research(
						session_id, level=str(body.get('level') or '') or None,
						force=_term_bool(body.get('force'), False)))
				started = mgr._start_competitive_research(rec)
				return jsonify({'started': started == 'started', 'cached': started == 'cached',
				                'research': mgr.get_competitive_research(session_id)}), 202
			except Exception as exc:
				return _term_error(exc)
		return jsonify({'research': mgr.get_competitive_research(session_id)})

	@app.route('/api/agent-terminals/<session_id>/spec/domain-research', methods=['GET', 'POST'])
	def agent_terminal_domain_research(session_id):
		mgr = _term_manager()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			try:
				rec = mgr.get_session(session_id)
				if rec is None:
					return jsonify({'error': f'unknown agent session {session_id!r}'}), 400
				cached = mgr.get_domain_research(session_id)
				if cached and not _term_bool(body.get('force'), False):
					return jsonify({**cached, 'cached': True})
				if mgr.domain_research_fn is not None:
					return jsonify(mgr.run_domain_research(
						session_id, level=str(body.get('level') or '') or None,
						force=_term_bool(body.get('force'), False)))
				started = mgr._start_competitive_research(rec)
				return jsonify({'started': started == 'started', 'cached': started == 'cached',
				                'research': mgr.get_domain_research(session_id)}), 202
			except Exception as exc:
				return _term_error(exc)
		return jsonify({'research': mgr.get_domain_research(session_id)})

	@app.route('/api/agent-terminals/<session_id>/attachments', methods=['POST'])
	def agent_terminal_attachment(session_id):
		upload = request.files.get('file')
		if upload is None or not upload.filename:
			return jsonify({'error': 'No file provided'}), 400
		blob = upload.read()
		if len(blob) > 25 * 1024 * 1024:
			return jsonify({'error': 'Attachment exceeds the 25 MB limit'}), 413
		try:
			return jsonify(_term_manager().save_attachment(session_id, upload.filename, blob)), 201
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/<session_id>/followups', methods=['GET', 'POST'])
	def agent_terminal_followups(session_id):
		mgr = _term_manager()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			try:
				rec = mgr.create_followup(
					session_id, trigger=str(body.get('trigger') or 'after_seconds'),
					text=str(body.get('text') or ''), pattern=str(body.get('pattern') or ''),
					delay_seconds=int(body.get('delay_seconds') if body.get('delay_seconds') is not None else 2),
					action_kind=str(body.get('action_kind') or 'prompt'),
					template_id=str(body.get('template_id') or ''))
				return jsonify(rec), 201
			except Exception as exc:
				return _term_error(exc)
		return jsonify({'followups': mgr.list_followups(session_id)})

	@app.route('/api/agent-terminals/followups/<followup_id>/delete', methods=['POST'])
	def agent_followup_delete(followup_id):
		if not _term_manager().delete_followup(followup_id):
			return jsonify({'error': 'Follow-up not found'}), 404
		return jsonify({'deleted': followup_id})

	@app.route('/api/agent-terminals/templates', methods=['GET', 'POST'])
	def agent_templates():
		mgr = _term_manager()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			try:
				rec = mgr.create_template(str(body.get('name') or 'Template'),
				                          body.get('payload') if isinstance(body.get('payload'), dict) else {},
				                          project_id=str(body.get('project_id') or ''),
				                          is_default=_term_bool(body.get('is_default'), False))
				return jsonify(rec), 201
			except Exception as exc:
				return _term_error(exc)
		return jsonify({'templates': mgr.list_templates(request.args.get('project_id') or None)})

	@app.route('/api/agent-terminals/templates/<template_id>/delete', methods=['POST'])
	def agent_template_delete(template_id):
		if not _term_manager().delete_template(template_id):
			return jsonify({'error': 'Template not found'}), 404
		return jsonify({'deleted': template_id})

	@app.route('/api/agent-terminals/templates/<template_id>/default', methods=['POST'])
	def agent_template_default(template_id):
		rec = _term_manager().set_default_template(template_id)
		if rec is None:
			return jsonify({'error': 'Template not found'}), 404
		return jsonify(rec)

	@app.route('/api/agent-terminals/rules', methods=['GET', 'POST'])
	def agent_rules():
		mgr = _term_manager()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			try:
				rec = mgr.create_rule(str(body.get('pattern') or ''), action=str(body.get('action') or 'notify'),
				                      action_text=str(body.get('action_text') or ''),
				                      name=str(body.get('name') or ''),
				                      scope_session_id=str(body.get('scope_session_id') or ''),
				                      enabled=_term_bool(body.get('enabled'), True),
				                      cooldown_seconds=int(body.get('cooldown_seconds') if body.get('cooldown_seconds') is not None else 60))
				return jsonify(rec), 201
			except Exception as exc:
				return _term_error(exc)
		return jsonify({'rules': mgr.list_rules(request.args.get('session_id') or None)})

	@app.route('/api/agent-terminals/rules/<rule_id>/delete', methods=['POST'])
	def agent_rule_delete(rule_id):
		if not _term_manager().delete_rule(rule_id):
			return jsonify({'error': 'Rule not found'}), 404
		return jsonify({'deleted': rule_id})

	@app.route('/api/agent-terminals/rules/<rule_id>/toggle', methods=['POST'])
	def agent_rule_toggle(rule_id):
		body = request.get_json(force=True, silent=True) or {}
		if not _term_manager().set_rule_enabled(rule_id, _term_bool(body.get('enabled'), True)):
			return jsonify({'error': 'Rule not found'}), 404
		return jsonify({'id': rule_id, 'enabled': _term_bool(body.get('enabled'), True)})

	@app.route('/api/agent-terminals/autopilot-pause', methods=['GET', 'POST'])
	def agent_autopilot_pause():
		mgr = _term_manager()
		if request.method == 'POST':
			body = request.get_json(force=True, silent=True) or {}
			return jsonify({'autopilot_paused': mgr.set_autopilot_paused(_term_bool(body.get('paused'), True))})
		return jsonify({'autopilot_paused': mgr.get_autopilot_paused()})

	@app.route('/api/agent-terminals/doctor', methods=['GET'])
	def agent_doctor():
		try:
			return jsonify(_term_manager().doctor())
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/reconcile', methods=['POST'])
	def agent_reconcile():
		try:
			return jsonify(_term_manager().reconcile())
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/tmux/discover', methods=['GET'])
	def agent_tmux_discover():
		try:
			return jsonify({'sessions': _term_manager().discover_tmux_sessions()})
		except Exception as exc:
			return _term_error(exc)

	@app.route('/api/agent-terminals/tmux/adopt', methods=['POST'])
	def agent_tmux_adopt():
		body = request.get_json(force=True, silent=True) or {}
		try:
			rec = _term_manager().adopt_tmux_session(
				str(body.get('tmux_name') or ''), label=str(body.get('label') or ''),
				project_id=str(body.get('project_id') or ''))
			return jsonify(rec), 201
		except Exception as exc:
			return _term_error(exc)

	# ── Capability run history (restore + export all) ─────────────────────

	@app.route('/api/capability-runs', methods=['GET'])
	def capability_runs_list():
		from core.chat_store import get_chat_store
		limit = int(request.args.get('limit') or 50)
		q = (request.args.get('q') or '').strip().lower()
		runs = get_chat_store().list_capability_runs(
			request.args.get('capability') or None,
			limit=min(limit * 4, 500) if q else limit,
		)
		if q:
			import json as _json

			def _hay(run) -> str:
				return (
					str(run.get('capability') or '') + ' '
					+ _json.dumps(run.get('params') or {}, default=str) + ' '
					+ _json.dumps(run.get('result') or '', default=str)[:20000]
				).lower()

			runs = [r for r in runs if q in _hay(r)][:limit]
		return jsonify({'runs': runs})

	@app.route('/api/capability-runs/<run_id>', methods=['GET'])
	def capability_run_detail(run_id):
		from core.chat_store import get_chat_store
		run = get_chat_store().get_capability_run(run_id)
		if run is None:
			return jsonify({'error': 'Run not found'}), 404
		return jsonify(run)

	@app.route('/api/capability-runs/<run_id>/delete', methods=['POST'])
	def capability_run_delete(run_id):
		from core.chat_store import get_chat_store
		if not get_chat_store().delete_capability_run(run_id):
			return jsonify({'error': 'Run not found'}), 404
		return jsonify({'deleted': run_id})

	@app.route('/api/capability-runs/<run_id>/download', methods=['GET'])
	def capability_run_download(run_id):
		from core.chat_store import get_chat_store
		run = get_chat_store().get_capability_run(run_id)
		if run is None:
			return jsonify({'error': 'Run not found'}), 404
		payload = json.dumps(run.get('result'), indent=2, default=str)
		return Response(payload, mimetype='application/json',
		                headers={'Content-Disposition': f'attachment; filename="{run["capability"]}-{run_id}.json"'})

	@app.route('/api/system-search', methods=['GET'])
	def system_search_endpoint():
		from core.rag_index import search_system
		q = (request.args.get('q') or '')
		try:
			top_k = max(1, min(20, int(request.args.get('limit') or 8)))
		except Exception:
			top_k = 8
		return jsonify({'query': q, 'results': search_system(q, top_k=top_k)})

	@app.route('/interactions')
	def interactions_page():
		return render_template('interactions.html')

	@app.route('/projects')
	def projects_page():
		return render_template('projects.html')

	def _merged_connectors():
		"""Catalog JSON + live registry status + GUI credential sources.

		The single merge used by both the /connectors page and the
		per-connector config API, so what the page shows is what the
		form edits.
		"""
		import json as _json
		from pathlib import Path as _P

		catalog_path = _P(__file__).resolve().parent.parent / 'data' / 'connectors.json'
		try:
			connectors = _json.loads(catalog_path.read_text(encoding='utf-8'))
		except Exception:
			connectors = []
		try:
			from core.connectors import GoogleWorkspace, MicrosoftGraph, SlackApi, ZoomClient, build_connector_catalog

			_statuses = {
				'google_workspace': GoogleWorkspace().status(),
				'microsoft_graph': MicrosoftGraph().status(),
				'slack_api': SlackApi().status(),
				'zoom_meetings': ZoomClient().status(),
				'singer_tap': {'configured': True},
			}
			connectors = build_connector_catalog(
				connectors if isinstance(connectors, list) else [],
				{cap: {'configured': bool(s.get('configured'))} for cap, s in _statuses.items()
				 if cap in CAPABILITY_REGISTRY})
		except Exception:
			pass
		return connectors if isinstance(connectors, list) else []

	@app.route('/connectors')
	def connectors_page():
		connectors = _merged_connectors()
		from core.connectors import google_client_configured, google_refresh_token
		from core.connectors import microsoft_client_configured, microsoft_refresh_token

		return render_template('connectors.html', connectors=connectors,
		                       google_oauth_ready=google_client_configured(),
		                       google_connected=bool(google_refresh_token()),
		                       microsoft_oauth_ready=microsoft_client_configured(),
		                       microsoft_connected=bool(microsoft_refresh_token()))

	@app.route('/api/connectors/google/login')
	def google_oauth_login():
		import secrets as _secrets
		import urllib.parse as _up

		from core.connectors import google_authorization_url, google_client_configured

		if not google_client_configured():
			return jsonify({'error': 'Google OAuth client not configured. Set THUON_GOOGLE_CLIENT_ID and THUON_GOOGLE_CLIENT_SECRET (Google Cloud Console -> OAuth 2.0 client), then try Connect Google again.'}), 503
		state = _secrets.token_urlsafe(24)
		session['google_oauth_state'] = state
		next_url = request.args.get('next') or '/connectors'
		session['google_oauth_next'] = next_url if next_url.startswith('/') and not next_url.startswith('//') else '/connectors'
		redirect_uri = _up.urljoin(request.url_root, 'api/connectors/google/callback')
		return redirect(google_authorization_url(redirect_uri, state))

	@app.route('/api/connectors/google/callback')
	def google_oauth_callback():
		import urllib.parse as _up

		from core.connectors import ConnectorError, google_exchange_code

		code = request.args.get('code') or ''
		if not code or request.args.get('state') != session.get('google_oauth_state'):
			return jsonify({'error': 'invalid Google OAuth callback (state mismatch or missing code)'}), 400
		session.pop('google_oauth_state', None)
		redirect_uri = _up.urljoin(request.url_root, 'api/connectors/google/callback')
		try:
			google_exchange_code(code, redirect_uri)
		except ConnectorError as exc:
			return jsonify({'error': str(exc)}), 502
		except Exception as exc:
			return jsonify({'error': f'Google token exchange failed: {exc}'}), 502
		nxt = session.pop('google_oauth_next', '/connectors') or '/connectors'
		return redirect(nxt)

	@app.route('/api/connectors/microsoft/login')
	def microsoft_oauth_login():
		import secrets as _secrets
		import urllib.parse as _up

		from core.connectors import microsoft_authorization_url, microsoft_client_configured

		if not microsoft_client_configured():
			return jsonify({'error': 'Microsoft OAuth client not configured. Set THUON_MS_CLIENT_ID and THUON_MS_CLIENT_SECRET (Azure portal -> App registration), then try Connect Microsoft again.'}), 503
		state = _secrets.token_urlsafe(24)
		session['microsoft_oauth_state'] = state
		next_url = request.args.get('next') or '/connectors'
		session['microsoft_oauth_next'] = next_url if next_url.startswith('/') and not next_url.startswith('//') else '/connectors'
		redirect_uri = _up.urljoin(request.url_root, 'api/connectors/microsoft/callback')
		return redirect(microsoft_authorization_url(redirect_uri, state))

	@app.route('/api/connectors/microsoft/callback')
	def microsoft_oauth_callback():
		import urllib.parse as _up

		from core.connectors import ConnectorError, microsoft_exchange_code

		code = request.args.get('code') or ''
		if not code or request.args.get('state') != session.get('microsoft_oauth_state'):
			return jsonify({'error': 'invalid Microsoft OAuth callback (state mismatch or missing code)'}), 400
		session.pop('microsoft_oauth_state', None)
		redirect_uri = _up.urljoin(request.url_root, 'api/connectors/microsoft/callback')
		try:
			microsoft_exchange_code(code, redirect_uri)
		except ConnectorError as exc:
			return jsonify({'error': str(exc)}), 502
		except Exception as exc:
			return jsonify({'error': f'Microsoft token exchange failed: {exc}'}), 502
		nxt = session.pop('microsoft_oauth_next', '/connectors') or '/connectors'
		return redirect(nxt)

	@app.route('/api/connectors/microsoft/disconnect', methods=['POST'])
	def microsoft_oauth_disconnect():
		from core.connectors import microsoft_token_path

		try:
			microsoft_token_path().unlink(missing_ok=True)
		except Exception:
			pass
		return jsonify({'disconnected': True})

	@app.route('/api/connectors/google/disconnect', methods=['POST'])
	def google_oauth_disconnect():
		from core.connectors import google_token_path

		try:
			google_token_path().unlink(missing_ok=True)
		except Exception:
			pass
		return jsonify({'disconnected': True})

	def _connector_config_entry(connector_id: str):
		for entry in _merged_connectors():
			if entry.get('id') == connector_id:
				return entry
		return None

	@app.route('/api/connectors/<connector_id>/config', methods=['GET'])
	def connector_config_get(connector_id: str):
		# Reports field SOURCES only ('env' | 'stored' | '') — secret
		# values are never sent back to the browser.
		entry = _connector_config_entry(connector_id)
		if entry is None:
			return jsonify({'error': f'unknown connector {connector_id!r}'}), 404
		cap = entry.get('capability', '')
		provider = {'google_workspace': 'google', 'microsoft_graph': 'microsoft'}.get(cap, '')
		return jsonify({
			'status': 'success', 'id': connector_id, 'name': entry.get('name', ''),
			'capability': cap,
			'configured': bool(entry.get('configured')),
			'fields': entry.get('config_fields') or [],
			'help_links': entry.get('help_links') or [],
			'install_hint': entry.get('install_hint') or '',
			'connect_url': f'/api/connectors/{provider}/login?next=/connectors' if provider else '',
			'redirect_path': f'/api/connectors/{provider}/callback' if provider else '',
		})

	@app.route('/api/connectors/<connector_id>/config', methods=['POST'])
	def connector_config_post(connector_id: str):
		from core.connectors import set_stored_credentials

		entry = _connector_config_entry(connector_id)
		if entry is None:
			return jsonify({'error': f'unknown connector {connector_id!r}'}), 404
		body = request.get_json(silent=True) or {}
		values = body.get('values') if isinstance(body, dict) else None
		if not isinstance(values, dict):
			return jsonify({'error': 'expected JSON body {"values": {NAME: value}}'}), 400
		allowed = {f['name'] for f in (entry.get('config_fields') or [])}
		unknown = sorted(str(k) for k in values if str(k) not in allowed)
		if unknown:
			return jsonify({'error': f'unknown field(s) for {connector_id}: {", ".join(unknown)}'}), 400
		if any(not isinstance(v, str) for v in values.values()):
			return jsonify({'error': 'credential values must be strings'}), 400
		try:
			saved = set_stored_credentials({str(k): v for k, v in values.items()})
		except ValueError as exc:
			return jsonify({'error': str(exc)}), 400
		fresh = _connector_config_entry(connector_id) or entry
		return jsonify({
			'status': 'success', 'id': connector_id, 'saved': saved,
			'configured': bool(fresh.get('configured')),
			'fields': fresh.get('config_fields') or [],
		})

	@app.route('/api/connectors/<connector_id>/config', methods=['DELETE'])
	def connector_config_delete(connector_id: str):
		from core.connectors import clear_stored_credentials

		entry = _connector_config_entry(connector_id)
		if entry is None:
			return jsonify({'error': f'unknown connector {connector_id!r}'}), 404
		names = [f['name'] for f in (entry.get('config_fields') or [])]
		clear_stored_credentials(names)
		fresh = _connector_config_entry(connector_id) or entry
		return jsonify({
			'status': 'success', 'id': connector_id, 'cleared': names,
			'configured': bool(fresh.get('configured')),
			'fields': fresh.get('config_fields') or [],
		})

	@app.route('/api/connectors/<connector_id>/verify', methods=['POST'])
	def connector_verify(connector_id: str):
		"""Live-check a connector: configured? reachable with those credentials?

		For capability-backed connectors this makes the cheapest real read
		(one message / one channel / one meeting). Tap-only entries never
		call the vendor — they only report credential presence.
		"""
		entry = _connector_config_entry(connector_id)
		if entry is None:
			return jsonify({'error': f'unknown connector {connector_id!r}'}), 404
		cap = entry.get('capability', '')
		configured = bool(entry.get('configured'))
		base = {'id': connector_id, 'name': entry.get('name', ''), 'capability': cap, 'configured': configured}
		if not configured:
			return jsonify({**base, 'status': 'success', 'ok': False,
			                'detail': 'Not configured yet — add credentials with Configure.'})
		try:
			if cap == 'google_workspace':
				from capabilities.connectors import GoogleWorkspaceCap

				r = GoogleWorkspaceCap().gmail_list(max_results=1)
				if r.get('status') != 'success':
					return jsonify({**base, 'status': 'success', 'ok': False, 'detail': str(r.get('error') or r)[:300]})
				items = r.get('messages') or []
				return jsonify({**base, 'status': 'success', 'ok': True,
				                'detail': f'Gmail reachable ({len(items)} message(s) in sample).'})
			if cap == 'microsoft_graph':
				from capabilities.connectors import MicrosoftGraphCap

				r = MicrosoftGraphCap().mail_list(top=1)
				if r.get('status') != 'success':
					return jsonify({**base, 'status': 'success', 'ok': False, 'detail': str(r.get('error') or r)[:300]})
				items = r.get('value') or []
				return jsonify({**base, 'status': 'success', 'ok': True,
				                'detail': f'Microsoft Graph reachable ({len(items)} message(s) in sample).'})
			if cap == 'slack_api':
				from capabilities.connectors import SlackApiCap

				r = SlackApiCap().channels_list(limit=1)
				if r.get('status') != 'success':
					return jsonify({**base, 'status': 'success', 'ok': False, 'detail': str(r.get('error') or r)[:300]})
				items = r.get('channels') or []
				return jsonify({**base, 'status': 'success', 'ok': True,
				                'detail': f'Slack reachable ({len(items)} channel(s) in sample).'})
			if cap == 'zoom_meetings':
				from capabilities.connectors import ZoomCap

				r = ZoomCap().list_meetings(page_size=1)
				if r.get('status') != 'success':
					return jsonify({**base, 'status': 'success', 'ok': False, 'detail': str(r.get('error') or r)[:300]})
				items = r.get('meetings') or []
				return jsonify({**base, 'status': 'success', 'ok': True,
				                'detail': f'Zoom reachable ({len(items)} meeting(s) in sample).'})
		except Exception as exc:
			return jsonify({**base, 'status': 'success', 'ok': False, 'detail': f'verify failed: {exc}'[:300]})
		hint = entry.get('install_hint') or ''
		detail = 'Credentials present.' + (f' Install the tap first: {hint}.' if hint else ' Run a sync to confirm end-to-end.')
		return jsonify({**base, 'status': 'success', 'ok': True, 'detail': detail})

	@app.route('/capabilities')
	def capabilities_page():
		try:
			from thuon import _REGISTRY as _facade
		except Exception:
			_facade = {}
		_fallback_use = {
			'research': 'Research, intelligence and market questions',
			'content': 'Drafting, optimising or publishing content',
			'strategy': 'Proposals, bids and business strategy',
			'analytics': 'Numbers, forecasts and financial analysis',
			'hr': 'Hiring, people and project staffing',
			'risk': 'Compliance, legal and security checks',
			'data': 'Moving, cleaning or querying data',
			'dev': 'Code, deploys and developer tooling',
			'sysadmin': 'Server and fleet operations',
		}
		enriched = {}
		for name, cfg in CAPABILITY_REGISTRY.items():
			keywords = list((_facade.get(name) or {}).get('keywords') or [])
			use_when = ', '.join(keywords) if keywords else _fallback_use.get(_CATEGORY_MAP.get(name, 'other'), 'General business tasks')
			enriched[name] = {**cfg, 'use_when': use_when, 'keywords': keywords}
		return render_template('capabilities.html', capabilities=enriched, category_map=_CATEGORY_MAP)

	# ── Visual workflow IDE backend ───────────────────────────────────────

	# Capabilities whose non-default methods the Workflow Builder exposes
	# as selectable node operations (connectors act through methods:
	# reads feed steps, writes consume them). Params are derived from the
	# live signatures so the builder form can never drift from the code.
	_BUILDER_METHOD_CAPS = {'google_workspace', 'microsoft_graph', 'slack_api', 'zoom_meetings', 'singer_tap', 'webhook_trigger', 'http_request', 'code_node', 'loop_items', 'merge_items', 'wait_node', 'human_approval', 'sub_workflow', 'poll_source', 'transform', 'data_table', 'ai_agent', 'browser_automation', 'chat_trigger', 'form_trigger', 'desktop_automation', 'situation_picture', 'action_extract', 'decision_log', 'news_radar', 'subscription_radar', 'vault_export', 'usage_stats', 'hybrid_search', 'agent_terminal', 'telegram_notify', 'travel_brief', 'whatsapp', 'google_chat', 'imessage', 'discord_bot', 'voice', 'system_optimize', 'wearable_events', 'finance_intelligence', 'extract_to_table', 'vector_search', 'bookmark_import', 'directory_import', 'image_index', 'narration_edit', 'kb_query', 'notebook'}

	def _capability_methods(cap: str) -> dict:
		import importlib as _il
		import inspect as _insp

		cfg = CAPABILITY_REGISTRY.get(cap) or {}
		if cap not in _BUILDER_METHOD_CAPS or not cfg.get('module'):
			return {}
		try:
			cls = getattr(_il.import_module(cfg['module']), cfg['class'])
		except Exception:
			return {}
		out: dict = {}
		for mname in dir(cls):
			if mname.startswith('_') or mname == 'status':
				continue
			fn = getattr(cls, mname, None)
			if not callable(fn):
				continue
			try:
				sig = _insp.signature(fn)
			except (TypeError, ValueError):
				continue
			params = []
			for pname, prm in sig.parameters.items():
				if pname == 'self' or prm.kind in (_insp.Parameter.VAR_KEYWORD, _insp.Parameter.VAR_POSITIONAL):
					continue
				required = prm.default is _insp.Parameter.empty
				default = '' if required else prm.default
				params.append({'name': pname, 'required': required,
				               'default': default if isinstance(default, (str, int, float, bool)) else '',
				               'type': 'int' if isinstance(default, int) and not isinstance(default, bool) else 'str',
				               'description': ''})
			out[mname] = params
		return out

	def _clean_triggers(raw) -> list:
		"""Sanitize a pipeline triggers list (webhook/schedule entries)."""
		out: list = []
		if not isinstance(raw, list):
			return out
		for entry in raw:
			if not isinstance(entry, dict):
				continue
			typ = str(entry.get('type') or '')
			if typ == 'webhook':
				respond = str(entry.get('respond') or 'result')
				out.append({'type': 'webhook', 'secret': str(entry.get('secret') or '')[:200],
				            'respond': respond if respond in ('result', 'immediate') else 'result'})
			elif typ == 'schedule':
				out.append({'type': 'schedule', 'spec': str(entry.get('spec') or entry.get('schedule') or '')[:200]})
		return out

	def _clean_destinations(raw) -> list:
		"""Sanitize post-run destinations: [{type: webhook, url} | {type: file, path}]."""
		out: list = []
		if not isinstance(raw, list):
			return out
		for entry in raw:
			if not isinstance(entry, dict):
				continue
			typ = str(entry.get('type') or '')
			if typ == 'webhook' and str(entry.get('url') or '').strip():
				out.append({'type': 'webhook', 'url': str(entry.get('url')).strip()[:2000]})
			elif typ == 'file' and str(entry.get('path') or '').strip():
				out.append({'type': 'file', 'path': str(entry.get('path')).strip()[:2000]})
		return out

	def _workflow_ordered_steps(body: dict):
		"""Validate builder steps and topologically order them by edges.

		Returns (steps, error): steps are spec-ready dicts with unique slug
		names; edges may reference nodes by id (preferred) or label.
		"""
		def _delay_of(v):
			try:
				return max(0.0, min(float(v or 0), 86400.0))
			except (TypeError, ValueError):
				return 0.0

		flow_window = str(body.get('active_window') or '').strip()
		environment = re.sub(r'[^A-Za-z0-9_-]', '', str(body.get('environment') or '').strip())
		if flow_window:
			try:
				from core.pipeline_runner import parse_active_window as _pawf
				_pawf(flow_window)
			except Exception as exc:
				return None, f'invalid active_window: {exc}'
		if body.get('environment') and not environment:
			return None, 'invalid environment name (allowed: letters, digits, underscore, hyphen)'
		raw_steps = body.get('steps') or []
		if not isinstance(raw_steps, list) or not raw_steps:
			return None, 'steps must be a non-empty list'
		steps: list[dict] = []
		by_key: dict[str, dict] = {}
		used_names: set[str] = set()
		for i, step in enumerate(raw_steps):
			if not isinstance(step, dict):
				return None, f'step {i} is not an object'
			cap = str(step.get('capability') or '')
			if cap not in CAPABILITY_REGISTRY:
				return None, f'unknown capability {cap!r}'
			params = step.get('params') if isinstance(step.get('params'), dict) else {}
			method = str(step.get('method') or '')
			if method and method not in _capability_methods(cap):
				return None, f'capability {cap!r} has no builder-selectable method {method!r}'
			when = str(step.get('when') or '').strip()
			on_false = str(step.get('on_false') or 'skip').strip().lower() or 'skip'
			if on_false not in ('skip', 'stop', 'fail'):
				return None, f'step {i}: on_false must be skip|stop|fail, got {on_false!r}'
			if len(when) > 500:
				return None, f'step {i}: when condition too long (max 500 chars)'
			_retry_raw = step.get('retry') if isinstance(step.get('retry'), dict) else {}
			try:
				_retry_attempts = max(1, min(10, int(_retry_raw.get('max_attempts') or step.get('retry_attempts') or 1)))
			except (TypeError, ValueError):
				_retry_attempts = 1
			try:
				_retry_delay = max(0.0, min(float(_retry_raw.get('delay_s') or step.get('retry_delay_s') or 0), 3600.0))
			except (TypeError, ValueError):
				_retry_delay = 0.0
			_backoff = str(_retry_raw.get('backoff') or 'fixed').lower()
			if _backoff not in ('fixed', 'exponential'):
				return None, f'step {i}: retry backoff must be fixed|exponential'
			_continue_on_error = bool(step.get('continue_on_error'))
			_for_each = str(step.get('for_each') or '').strip()
			if len(_for_each) > 500:
				return None, f'step {i}: for_each too long (max 500 chars)'
			active_window = str(step.get('active_window') or '').strip()
			if active_window:
				if len(active_window) > 64:
					return None, f'step {i}: active_window too long'
				try:
					from core.pipeline_runner import parse_active_window as _paw
					_paw(active_window)
				except Exception as exc:
					return None, f'step {i}: invalid active_window: {exc}'
			base_label = str(step.get('label') or step.get('name') or cap)
			slug = re.sub(r'[^a-z0-9]+', '_', base_label.lower()).strip('_') or f'step_{i}'
			name, suffix = slug, 2
			while name in used_names:
				name = f'{slug}_{suffix}'
				suffix += 1
			used_names.add(name)
			rec = {'id': str(step.get('id') or name), 'name': name, 'label': base_label,
			       'capability': cap, 'method': method, 'when': when, 'on_false': on_false,
			       'active_window': active_window,
			       'retry': {'max_attempts': _retry_attempts, 'delay_s': _retry_delay, 'backoff': _backoff},
			       'continue_on_error': _continue_on_error, 'for_each': _for_each,
			       'params': params, 'delay_before_s': _delay_of(step.get('delay_before_s'))}
			steps.append(rec)
			by_key[rec['id']] = rec
			by_key[name] = rec
			by_key[base_label] = rec
		edges_in = body.get('edges') or []
		deps: dict[str, set[str]] = {s['name']: set() for s in steps}
		delays: dict[str, float] = {}
		for edge in edges_in if isinstance(edges_in, list) else []:
			if not isinstance(edge, dict):
				continue
			src = by_key.get(str(edge.get('from') or ''))
			dst = by_key.get(str(edge.get('to') or ''))
			if src is not None and dst is not None and src['name'] != dst['name']:
				deps[dst['name']].add(src['name'])
				_d = _delay_of(edge.get('delay_s'))
				if _d > delays.get(dst['name'], 0.0):
					delays[dst['name']] = _d
		for s in steps:
			if delays.get(s['name'], 0.0) > s.get('delay_before_s', 0.0):
				s['delay_before_s'] = delays[s['name']]

		ordered: list[dict] = []
		done: set[str] = set()
		remaining = list(steps)
		while remaining:
			ready = [s for s in remaining if deps[s['name']] <= done]
			if not ready:
				return None, 'Workflow connections contain a cycle'
			for s in ready:
				ordered.append(s)
				done.add(s['name'])
				remaining.remove(s)
		return ordered, None

	def _load_pipeline_spec(name: str):
		"""(spec, slug) for a saved pipeline by name, or (None, slug)."""
		import yaml as _yaml

		base = (name or '').replace('\\', '/').split('/')[-1]
		d = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		for ext in ('.yaml', '.yml'):
			path = os.path.join(d, base + ext)
			if os.path.exists(path):
				with open(path) as f:
					return _yaml.safe_load(f), base
		return None, base

	def _trigger_params(spec: dict, kind: str) -> dict | None:
		"""Trigger params from step-form or top-level-form for `kind`
		('webhook' | 'chat' | 'form'), or None when absent."""
		for s in spec.get('steps') or []:
			if isinstance(s, dict) and (s.get('trigger') == kind or s.get('capability') == f'{kind}_trigger'):
				return s.get('params') or {}
		for entry in spec.get('triggers') or []:
			if isinstance(entry, dict) and entry.get('type') == kind:
				return entry
		return None

	def _webhook_trigger_params(spec: dict) -> dict | None:
		return _trigger_params(spec, 'webhook')

	@app.route('/api/webhooks/<pipeline_name>', methods=['POST'])
	def pipeline_webhook(pipeline_name: str):
		"""Run a pipeline from an authenticated webhook POST.

		The pipeline must declare a webhook trigger (step-form
		(`trigger: webhook` / capability `webhook_trigger`) or top-level
		`triggers: [{type: webhook, ...}]`); the JSON body becomes the
		workflow inputs and is captured for replay. Trigger params:
		`secret` (requires X-Thuon-Webhook-Secret header),
		`respond: result` (sync, returns run output) or `immediate`
		(202 ack, runs in a background thread).
		"""
		import threading as _threading

		spec, slug = _load_pipeline_spec(pipeline_name)
		if not spec:
			return jsonify({'error': f'pipeline {slug!r} not found'}), 404
		tparams = _webhook_trigger_params(spec)
		if tparams is None:
			return jsonify({'error': f'pipeline {slug!r} has no webhook trigger'}), 400
		secret = str(tparams.get('secret') or '')
		if secret and not hmac.compare_digest(request.headers.get('X-Thuon-Webhook-Secret', ''), secret):
			return jsonify({'error': 'invalid webhook secret'}), 401
		body = request.get_json(force=True, silent=True)
		inputs = body if isinstance(body, dict) else {'body': body if body is not None else request.get_data(as_text=True)}
		from core.webhook_events import get_webhook_event_store

		event_id = get_webhook_event_store().record(slug, inputs, bool(secret))
		runner = _make_pipeline_runner()
		if str(tparams.get('respond') or 'result') == 'immediate':
			def _bg_run():
				try:
					runner.run(spec, inputs)
				except Exception:
					import logging as _logging

					_logging.getLogger('thuon.webhooks').exception('background webhook run failed for %s', slug)

			_threading.Thread(target=_bg_run, daemon=True).start()
			return jsonify({'received': True, 'pipeline': slug, 'event_id': event_id}), 202
		result = runner.run(spec, inputs)
		data = result.to_dict() if hasattr(result, 'to_dict') else result
		if isinstance(data, dict):
			data['webhook_event_id'] = event_id
		return jsonify(data if isinstance(data, dict) else {'result': data})

	@app.route('/api/webhooks/<pipeline_name>/replay/<event_id>', methods=['POST'])
	def pipeline_webhook_replay(pipeline_name: str, event_id: str):
		"""Re-execute a pipeline with a previously captured webhook payload."""
		spec, slug = _load_pipeline_spec(pipeline_name)
		if not spec:
			return jsonify({'error': f'pipeline {slug!r} not found'}), 404
		if _webhook_trigger_params(spec) is None:
			return jsonify({'error': f'pipeline {slug!r} has no webhook trigger'}), 400
		from core.webhook_events import get_webhook_event_store

		event = get_webhook_event_store().get(event_id)
		if event is None or event.get('pipeline') != slug:
			return jsonify({'error': f'unknown webhook event {event_id!r} for {slug!r}'}), 404
		result = _make_pipeline_runner().run(spec, event.get('payload') or {})
		data = result.to_dict() if hasattr(result, 'to_dict') else result
		if isinstance(data, dict):
			data['replayed_from'] = event_id
		return jsonify(data if isinstance(data, dict) else {'result': data})

	@app.route('/api/chat-triggers/<pipeline_name>', methods=['POST'])
	def pipeline_chat_trigger(pipeline_name: str):
		"""Run a pipeline from a chat message: JSON body becomes inputs
		(`message` key normalised from `text` when absent)."""
		spec, slug = _load_pipeline_spec(pipeline_name)
		if not spec:
			return jsonify({'error': f'pipeline {slug!r} not found'}), 404
		if _trigger_params(spec, 'chat') is None:
			return jsonify({'error': f'pipeline {slug!r} has no chat trigger'}), 400
		body = request.get_json(force=True, silent=True)
		if isinstance(body, dict):
			inputs = dict(body)
			if 'message' not in inputs and 'text' in inputs:
				inputs['message'] = inputs['text']
		else:
			inputs = {'message': '' if body is None else str(body)}
		result = _make_pipeline_runner().run(spec, inputs)
		data = result.to_dict() if hasattr(result, 'to_dict') else result
		return jsonify(data if isinstance(data, dict) else {'result': data})

	def _form_fields(spec: dict) -> list[str]:
		return sorted(set(re.findall(r'\{input\.(\w+)\}', str(spec))))

	@app.route('/api/forms/<pipeline_name>', methods=['GET', 'POST'])
	def pipeline_form(pipeline_name: str):
		"""Generated form surface for a pipeline: GET renders fields from
		its {input.*} references; POST (form data or JSON) runs it."""
		spec, slug = _load_pipeline_spec(pipeline_name)
		if not spec:
			return jsonify({'error': f'pipeline {slug!r} not found'}), 404
		if _trigger_params(spec, 'form') is None:
			return jsonify({'error': f'pipeline {slug!r} has no form trigger'}), 400
		fields = _form_fields(spec)
		if request.method == 'GET':
			return render_template('forms.html', pipeline=slug, fields=fields, result=None)
		is_json = request.is_json
		inputs = (request.get_json(force=True, silent=True) or {}) if is_json else dict(request.form)
		if not isinstance(inputs, dict):
			inputs = {'value': inputs}
		result = _make_pipeline_runner().run(spec, inputs)
		data = result.to_dict() if hasattr(result, 'to_dict') else result
		if is_json:
			return jsonify(data if isinstance(data, dict) else {'result': data})
		return render_template('forms.html', pipeline=slug, fields=fields,
		                       result=data if isinstance(data, dict) else {'result': data})

	def _run_detail_data(run_id: str) -> dict | None:
		from core.pipeline_checkpoint_store import get_checkpoint_store

		store = get_checkpoint_store()
		run = store.get_run(run_id)
		if run is None:
			return None
		steps = []
		for sname, row in (store.get_step_results(run_id) or {}).items():
			steps.append({'step_name': sname, 'capability': row.get('cap_name'),
			              'elapsed': row.get('elapsed'), 'completed_at': row.get('completed_at'),
			              'result': row.get('result'), 'params': row.get('params') or {}})
		steps.sort(key=lambda s: s.get('completed_at') or 0)
		return {'run_id': run_id, 'pipeline': run.get('pipeline_name'), 'status': run.get('status'),
		        'current_step': run.get('current_step'), 'error': run.get('error'),
		        'started_at': run.get('started_at'), 'updated_at': run.get('updated_at'),
		        'inputs': run.get('inputs') or {}, 'steps': steps}

	@app.route('/api/pipeline-runs/<run_id>', methods=['GET'])
	def pipeline_run_detail(run_id: str):
		detail = _run_detail_data(run_id)
		if detail is None:
			return jsonify({'error': f'unknown run {run_id!r}'}), 404
		return jsonify(detail)

	@app.route('/pipelines/runs/<run_id>')
	def pipeline_run_inspector(run_id: str):
		return render_template('run_inspector.html', detail=_run_detail_data(run_id))

	@app.route('/api/pipeline-runs/<run_id>/retry-from/<step_name>', methods=['POST'])
	def pipeline_run_retry_from(run_id: str, step_name: str):
		"""Re-run a checkpointed pipeline from a chosen step; earlier steps
		replay from checkpoint without re-executing."""
		from core.pipeline_checkpoint_store import get_checkpoint_store

		store = get_checkpoint_store()
		run = store.get_run(run_id)
		if run is None:
			return jsonify({'error': f'unknown run {run_id!r}'}), 404
		step_name = (step_name or '')
		spec = run.get('spec')
		if not isinstance(spec, dict) or not spec.get('steps'):
			return jsonify({'error': 'run has no stored spec to retry from'}), 400
		names = [(s.get('name') or s.get('capability')) for s in spec['steps'] if isinstance(s, dict)]
		if step_name not in names:
			return jsonify({'error': f'unknown step {step_name!r} (steps: {", ".join(str(n) for n in names)})'}), 400
		result = _make_pipeline_runner().run(spec, run.get('inputs') or {}, run_id=run_id, resume_from_step=step_name)
		data = result.to_dict() if hasattr(result, 'to_dict') else result
		return jsonify(data if isinstance(data, dict) else {'result': data})

	@app.route('/inbox')
	def inbox_page():
		"""Unified inbox: pending approvals, failed runs, due schedules, open decisions."""
		import time as _time

		approvals: list = []
		failed_runs: list = []
		schedules: list = []
		open_decisions: list = []
		try:
			from core.approvals import get_approval_store

			approvals = get_approval_store().pending()
		except Exception:
			pass
		try:
			from core.pipeline_checkpoint_store import get_checkpoint_store

			failed_runs = get_checkpoint_store().list_runs(status='failed', limit=10)
		except Exception:
			pass
		try:
			from core.job_scheduler import JobStore

			now = _time.time()
			for job in JobStore().list():
				if not job.get('enabled'):
					continue
				nxt = job.get('next_run_at')
				if nxt is not None and nxt <= now + 86400:
					job['overdue'] = nxt < now
					schedules.append(job)
		except Exception:
			pass
		try:
			from capabilities.decision_log import DecisionStore

			open_decisions = DecisionStore().list(status='open', limit=10)
		except Exception:
			pass
		return render_template('inbox.html', pending_approvals=approvals, failed_runs=failed_runs,
		                       schedules=schedules, open_decisions=open_decisions)

	@app.route('/api/telegram/webhook', methods=['POST'])
	def telegram_webhook():
		"""Telegram callback endpoint: inline Approve/Reject buttons decide
		pending approvals. FAILS CLOSED: without
		THUON_TELEGRAM_WEBHOOK_SECRET the route returns 503. The secret is
		the credential (Telegram echoes it in
		X-Telegram-Bot-Api-Secret-Token); THUON_TELEGRAM_CHAT_ID and
		THUON_TELEGRAM_USER_ID are additional allow-lists checked against
		message.chat.id / from.id (a group chat id admits every member —
		set THUON_TELEGRAM_USER_ID to pin a single approver)."""
		import hmac as _hmac

		from core import telegram as _tg

		def _d(value):
			return value if isinstance(value, dict) else {}

		secret = (os.environ.get('THUON_TELEGRAM_WEBHOOK_SECRET') or '').strip()
		if not secret:
			return jsonify({'error': 'telegram webhook not configured (set THUON_TELEGRAM_WEBHOOK_SECRET)'}), 503
		if not _hmac.compare_digest(request.headers.get('X-Telegram-Bot-Api-Secret-Token', ''), secret):
			return jsonify({'error': 'invalid webhook secret'}), 401
		update = _d(request.get_json(force=True, silent=True))
		cq = _d(update.get('callback_query'))
		if not cq.get('data'):
			return jsonify({'ok': True, 'ignored': True})
		# Decision logic shared with getUpdates polling (core.telegram).
		status, payload = _tg.decide_callback(cq)
		return jsonify(payload), status

	@app.route('/api/whatsapp/webhook', methods=['GET', 'POST'])
	def whatsapp_webhook():
		"""Meta WhatsApp Cloud webhook: GET hub verification handshake,
		POST inbound messages (HMAC-verified; fail-closed 503 without
		THUON_WHATSAPP_APP_SECRET). Events are published to the
		notification bus as 'whatsapp_message'."""
		from capabilities.whatsapp import verify_signature as _wa_verify

		if request.method == 'GET':
			expected = str(os.environ.get('THUON_WHATSAPP_VERIFY_TOKEN') or '').strip()
			if expected and request.args.get('hub.verify_token') == expected:
				return str(request.args.get('hub.challenge') or ''), 200
			return jsonify({'error': 'verification failed'}), 403
		if not str(os.environ.get('THUON_WHATSAPP_APP_SECRET') or '').strip():
			return jsonify({'error': 'whatsapp webhook not configured (set THUON_WHATSAPP_APP_SECRET)'}), 503
		if not _wa_verify(request.get_data(cache=True) or b'', request.headers.get('X-Hub-Signature-256', '')):
			return jsonify({'error': 'invalid signature'}), 401
		payload = request.get_json(force=True, silent=True) or {}
		count = 0
		try:
			from core.notification_bus import get_notification_bus

			bus = get_notification_bus()
		except Exception:
			bus = None
		for entry in payload.get('entry') or []:
			if not isinstance(entry, dict):
				continue
			for change in entry.get('changes') or []:
				if not isinstance(change, dict):
					continue
				value = change.get('value') if isinstance(change.get('value'), dict) else {}
				for msg in value.get('messages') or []:
					if not isinstance(msg, dict):
						continue
					count += 1
					text = ((msg.get('text') or {}).get('body') or '') if isinstance(msg.get('text'), dict) else ''
					if bus is not None:
						bus.publish('whatsapp_message', f"WhatsApp from {msg.get('from') or '?'}",
							body=str(text)[:300], url='/inbox')
		return jsonify({'ok': True, 'events': count})

	@app.route('/api/clip', methods=['POST'])
	def clip_ingest():
		"""Clip-to-KB: ingest {url,title,text} into the BM25 company KB via
		CompanyProfile.ingest_clip (persists a clip-*.md in the company dir
		so the hourly reload keeps it). Used by the browser extension and
		hotkey tool. Fields must be strings; body capped at ~1.1MB."""
		content_length = request.content_length or 0
		if content_length > 1_100_000:
			return jsonify({'error': 'clip body too large (max ~1.1MB)'}), 413
		body = request.get_json(force=True, silent=True)
		if not isinstance(body, dict):
			return jsonify({'error': 'JSON object body required'}), 400
		for field in ('text', 'url', 'title'):
			if field in body and body[field] is not None and not isinstance(body[field], str):
				return jsonify({'error': f'{field} must be a string'}), 400
		text = str(body.get('text') or '').strip()
		if not text:
			return jsonify({'error': 'text is required'}), 400
		url = str(body.get('url') or '').strip()
		if url and not url.startswith(('http://', 'https://')):
			return jsonify({'error': 'url must be http(s)'}), 400
		truncated = len(text) > 200_000
		text = text[:200_000]
		title = str(body.get('title') or 'Clip').strip()[:200] or 'Clip'
		from core.company_profile import get_company_profile

		try:
			result = get_company_profile().ingest_clip(title, url, text)
		except Exception as exc:
			return jsonify({'error': f'clip ingest failed: {exc}'}), 500
		return jsonify({'status': 'success', 'ingested': result.get('ingested'),
		                'chunks_added': result.get('chunks_added', 0),
			            'clip_file': result.get('clip_file'), 'truncated': truncated})

	@app.route('/api/wearables/events', methods=['GET', 'POST'])
	def wearable_events_endpoint():
		"""Wearable micro-interactions. POST {type, text?, approval_id?, audio_path?, source?}
		types: capture (ingest text as KB clip), approve/reject (decide approval),
		dictate (transcribe audio_path then capture), status (counts), note (store only).
		POST accepts the scoped THUON_WEARABLE_TOKEN or the full API token; GET needs full auth."""
		from core.wearables import get_wearable_store

		store = get_wearable_store()
		if request.method == 'GET':
			try:
				limit = max(1, min(200, int(request.args.get('limit') or 50)))
			except (TypeError, ValueError):
				limit = 50
			return jsonify({'events': store.recent(limit=limit), 'count': store.count()})
		body = request.get_json(force=True, silent=True)
		if not isinstance(body, dict):
			return jsonify({'error': 'JSON object body required'}), 400
		type_ = str(body.get('type') or 'note').strip().lower()
		text = str(body.get('text') or '') if isinstance(body.get('text'), str) else ''
		approval_id = str(body.get('approval_id') or '') if isinstance(body.get('approval_id'), str) else ''
		source = str(body.get('source') or 'wearable')[:80]
		action: dict = {}
		if type_ == 'capture':
			if not text.strip():
				return jsonify({'error': 'text is required for capture'}), 400
			from core.company_profile import get_company_profile

			try:
				action = get_company_profile().ingest_clip('Wearable capture', '', text.strip()[:200000])
			except Exception as exc:
				return jsonify({'error': f'capture ingest failed: {exc}'}), 500
		elif type_ in ('approve', 'reject'):
			if not approval_id:
				return jsonify({'error': 'approval_id is required'}), 400
			from core.approvals import get_approval_store

			decided = get_approval_store().decide(approval_id, type_ == 'approve')
			action = {'decided': decided, 'approval_id': approval_id}
		elif type_ == 'dictate':
			audio_path = str(body.get('audio_path') or '') if isinstance(body.get('audio_path'), str) else ''
			if not audio_path:
				return jsonify({'error': 'audio_path is required for dictate'}), 400
			from tools.whisper_transcribe import WhisperTranscriber

			tr = WhisperTranscriber().transcribe(audio_path)
			if tr.get('status') != 'success':
				return jsonify({'error': tr.get('error', 'transcription failed')}), 502
			text = str(tr.get('text') or '')
			action = {'transcribed_chars': len(text), 'engine': tr.get('engine')}
			if text.strip():
				from core.company_profile import get_company_profile

				action['clip'] = get_company_profile().ingest_clip('Wearable dictation', '', text.strip()[:200000])
		elif type_ == 'status':
			from core.approvals import get_approval_store

			try:
				pending = len(get_approval_store().pending())
			except Exception:
				pending = None
			action = {'pending_approvals': pending, 'events_stored': store.count()}
		event = store.record(type_, text=text, approval_id=approval_id, source=source,
		                   result_status='success', result_detail=str(action.get('clip_file') or action.get('decided') or '')[:500])
		return jsonify({'status': 'success', 'event': event, 'action': action})

	@app.route('/api/imessage/messages')
	def imessage_messages():
		"""Query iMessages (params: query, handle, from_me, since, order, limit, offset)."""
		from capabilities.imessage import query as _im_query

		return jsonify(_im_query(
			query=str(request.args.get('query') or ''), handle=str(request.args.get('handle') or ''),
			from_me=str(request.args.get('from_me') or ''), since=str(request.args.get('since') or ''),
			order=str(request.args.get('order') or 'date_desc'),
			limit=_arg_int('limit', 50), offset=_arg_int('offset', 0)))

	@app.route('/api/imessage/conversations')
	def imessage_conversations():
		"""Arrange iMessages by contact, latest activity first (params: limit, offset)."""
		from capabilities.imessage import conversations as _im_convs

		return jsonify(_im_convs(limit=_arg_int('limit', 20), offset=_arg_int('offset', 0)))

	@app.route('/api/import', methods=['POST'])
	def document_import():
		"""General document import into the local store + KB. JSON forms:
		{title, url, text} (same as /api/clip) or {filename, content_base64}
		for a file (txt/csv/md/pdf/docx; <=10MB decoded). The file is kept
		under data/imports/, its extracted text ingested via CompanyProfile
		(searchable via hybrid_search / company context afterwards).
		Accepts the scoped clip token or the full API token."""
		import base64 as _b64

		body = request.get_json(force=True, silent=True)
		if not isinstance(body, dict):
			return jsonify({'error': 'JSON object body required'}), 400
		for field in ('text', 'url', 'title', 'filename', 'content_base64'):
			if field in body and body[field] is not None and not isinstance(body[field], str):
				return jsonify({'error': f'{field} must be a string'}), 400
		from core.bundle import writable_data_dir as _wdd
		from core.company_profile import get_company_profile

		imports_dir = _wdd() / 'imports'
		imports_dir.mkdir(parents=True, exist_ok=True)
		stamp = time.strftime('%Y%m%d-%H%M%S')
		filename = str(body.get('filename') or '').strip()
		if body.get('content_base64'):
			try:
				raw = _b64.b64decode(str(body['content_base64']), validate=True)
			except Exception:
				return jsonify({'error': 'content_base64 is not valid base64'}), 400
			if len(raw) > 10_000_000:
				return jsonify({'error': 'file too large (max 10MB)'}), 413
			import re as _re_imp

			safe_name = _re_imp.sub(r'[^A-Za-z0-9_.-]+', '-', filename).strip('-') or 'import.bin'
			stored = imports_dir / f'{stamp}-{safe_name}'
			stored.write_bytes(raw)
			suffix = stored.suffix.lower()
			try:
				if suffix == '.pdf':
					from core.knowledge_ingestion import _extract_pdf

					text = _extract_pdf(str(stored))
				elif suffix in ('.docx', '.doc'):
					from core.knowledge_ingestion import _extract_docx

					text = _extract_docx(str(stored))
				else:
					text = raw.decode('utf-8', errors='replace')
			except Exception as exc:
				return jsonify({'error': f'could not extract text from file: {exc}'}), 422
			title = str(body.get('title') or stored.name).strip()[:200]
		else:
			text = str(body.get('text') or '').strip()
			if not text:
				return jsonify({'error': 'text or content_base64 is required'}), 400
			url = str(body.get('url') or '').strip()
			if url and not url.startswith(('http://', 'https://')):
				return jsonify({'error': 'url must be http(s)'}), 400
			title = str(body.get('title') or 'Import').strip()[:200] or 'Import'
			stored = imports_dir / f"{stamp}-{(title[:40] or 'import')}.md"
			stored.write_text(text[:200000], encoding='utf-8')
		truncated = len(text) > 200_000
		result = get_company_profile().ingest_clip(title, str(body.get('url') or ''), text[:200000])
		return jsonify({'status': 'success', 'import_file': stored.name,
			'clip_file': result.get('clip_file'), 'chunks_added': result.get('chunks_added', 0),
			'chars': len(text), 'truncated': truncated})

	@app.route('/notebook')
	def notebook_page():
		return render_template('notebook.html')

	@app.route('/api/kb/search')
	def kb_search():
		"""KB chunk search: ?query=&source=&order=relevance|source|newest|oldest&mode=hybrid|bm25|vector&limit=&offset="""
		from capabilities.kb_query import KbQueryCap

		return jsonify(KbQueryCap().search(
			query=str(request.args.get('query') or ''), source=str(request.args.get('source') or ''),
			order=str(request.args.get('order') or 'relevance'), mode=str(request.args.get('mode') or 'hybrid'),
			limit=_arg_int('limit', 20), offset=_arg_int('offset', 0)))

	@app.route('/api/kb/documents')
	def kb_documents():
		"""KB document listing: ?order=newest|oldest|name|chunks_desc&limit=&offset="""
		from capabilities.kb_query import KbQueryCap

		return jsonify(KbQueryCap().documents(
			order=str(request.args.get('order') or 'newest'),
			limit=_arg_int('limit', 50), offset=_arg_int('offset', 0)))

	@app.route('/api/kb/stats')
	def kb_stats():
		"""KB totals: chunks, documents, by-area (company/bookmarks/imports), vectors indexed."""
		from capabilities.kb_query import KbQueryCap

		return jsonify(KbQueryCap().stats())

	@app.route('/approvals')
	def approvals_page():
		from core.approvals import get_approval_store

		store = get_approval_store()
		return render_template('approvals.html', pending=store.pending(), recent=store.recent(limit=20))

	@app.route('/api/approvals', methods=['GET'])
	def approvals_list():
		from core.approvals import get_approval_store

		store = get_approval_store()
		return jsonify({'pending': store.pending(), 'recent': store.recent(limit=20)})

	@app.route('/api/approvals/<approval_id>/decision', methods=['POST'])
	def approval_decide(approval_id: str):
		from core.approvals import get_approval_store

		body = request.get_json(force=True, silent=True) or {}
		approve = body.get('approve', body.get('approved'))
		if approve is None:
			return jsonify({'error': 'expected {"approve": true|false}'}), 400
		ok = get_approval_store().decide(approval_id, bool(approve))
		if not ok:
			return jsonify({'error': f'unknown or already-decided approval {approval_id!r}'}), 404
		return jsonify({'decided': True, 'approval_id': approval_id, 'approve': bool(approve)})

	@app.route('/demo-editor')
	def demo_editor_page():
		return render_template('demo_editor.html', initial_dir=(request.args.get('dir') or ''))

	@app.route('/api/demo-captures', methods=['GET'])
	def demo_captures_list():
		from core.bundle import writable_data_dir as _wdd

		root = _wdd() / 'captures'
		items = []
		if root.is_dir():
			for d in sorted((p for p in root.iterdir() if p.is_dir()), reverse=True):
				has_sp = (d / 'screenplay.json').is_file()
				videos = sorted(d.glob('*.webm')) + sorted(d.glob('*.mp4'))
				if has_sp or videos:
					items.append({'dir': d.name, 'has_screenplay': has_sp,
					              'video': videos[0].name if videos else '',
					              'path': str(videos[0]) if videos else ''})
		return jsonify({'captures': items})

	@app.route('/api/demo-captures/<dir_name>/screenplay', methods=['GET'])
	def demo_capture_screenplay(dir_name: str):
		from pathlib import Path as _P

		from core.bundle import writable_data_dir as _wdd

		safe = _P(dir_name or '').name
		path = _wdd() / 'captures' / safe / 'screenplay.json'
		if not path.is_file():
			return jsonify({'error': f'no screenplay.json in capture {safe!r}'}), 404
		try:
			return jsonify(json.loads(path.read_text(encoding='utf-8')))
		except Exception as exc:
			return jsonify({'error': f'screenplay unreadable: {exc}'}), 400

	@app.route('/api/demo-capture/render', methods=['POST'])
	def demo_capture_render():
		"""Render an edited screenplay (editor save). Body: {screenplay: {...}}."""
		import urllib.parse as _uparse

		from core.bundle import writable_data_dir as _wdd
		from core.demo_capture_engine import CaptureError, render_screenplay

		body = request.get_json(silent=True) or {}
		screenplay = body.get('screenplay')
		if not isinstance(screenplay, dict):
			return jsonify({'error': 'expected {"screenplay": {...}}'}), 400
		out_dir = _wdd() / 'captures' / ('editor-' + time.strftime('%Y%m%d-%H%M%S'))
		out_dir.mkdir(parents=True, exist_ok=True)
		(out_dir / 'screenplay.json').write_text(json.dumps(screenplay, indent=2, default=str), encoding='utf-8')
		try:
			result = render_screenplay(screenplay, out_dir)
		except CaptureError as exc:
			return jsonify({'error': str(exc), 'dir': out_dir.name}), 400
		file_path = str(result.get('file') or '')
		return jsonify({**result, 'dir': out_dir.name,
		                'file_url': '/api/demo-capture/file?path=' + _uparse.quote(file_path)})

	@app.route('/api/demo-capture/file', methods=['GET'])
	def demo_capture_file():
		"""Serve a rendered capture file (path must live under data/captures)."""
		from flask import send_file as _send_file
		from pathlib import Path as _P

		from core.bundle import writable_data_dir as _wdd

		root = (_wdd() / 'captures').resolve()
		target = _P(request.args.get('path') or '').expanduser().resolve()
		if root not in target.parents and target != root:
			return jsonify({'error': 'path outside captures dir'}), 403
		if not target.is_file():
			return jsonify({'error': 'file not found'}), 404
		return _send_file(str(target))

	@app.route('/api/workflow/run', methods=['POST'])
	def workflow_run():
		body = request.get_json(force=True, silent=True) or {}
		project_id = str(body.pop('_project_id', '') or body.pop('project_id', '') or '')
		dry_run = bool(body.pop('dry_run', False) or body.pop('dry', False))
		ordered, error = _workflow_ordered_steps(body)
		flow_window = str(body.get('active_window') or '').strip()
		environment = re.sub(r'[^A-Za-z0-9_-]', '', str(body.get('environment') or '').strip())
		triggers = _clean_triggers(body.get('triggers'))
		destinations = _clean_destinations(body.get('destinations'))
		on_error_pipeline = re.sub(r'[^A-Za-z0-9_.-]', '', str(body.get('on_error_pipeline') or '')).strip()
		if error:
			return jsonify({'error': error}), 400
		inputs = body.get('inputs') if isinstance(body.get('inputs'), dict) else {}
		if dry_run:
			# Validate + plan only: no capability executes, no AI calls are made.
			plan: list[dict] = []
			errors: list[str] = []
			for s in ordered:
				if s.get('method'):
					_defs = _capability_methods(s['capability']).get(s['method']) or []
				else:
					_defs = CAPABILITY_REGISTRY[s['capability']]['params']
				missing = [
					p['name'] for p in _defs
					if p.get('required') and (s['params'].get(p['name']) in (None, '', []))
				]
				encoded = json.dumps(s['params'], default=str)
				refs = sorted(set(re.findall(r'\{(?:steps|input)\.([^}]+)\}', encoded)))
				if missing:
					errors.append(f"{s['label']}: missing required params {', '.join(missing)}")
				plan.append({
					'name': s['name'], 'label': s['label'], 'capability': s['capability'],
					'params': s['params'], 'missing_required': missing, 'references': refs,
					'delay_before_s': s.get('delay_before_s', 0),
					'when': s.get('when', ''), 'on_false': s.get('on_false', 'skip'),
					'active_window': s.get('active_window', ''),
					'retry': s.get('retry'), 'continue_on_error': s.get('continue_on_error', False),
					'for_each': s.get('for_each', ''),
				})
			return jsonify({
				'active_window': flow_window, 'on_error_pipeline': on_error_pipeline,
				'dry_run': True,
				'workflow': str(body.get('name') or 'visual_workflow'),
				'valid': not errors,
				'errors': errors,
				'steps': plan,
				'elapsed': 0,
			})
		spec = {
			'name': str(body.get('name') or 'visual_workflow'),
			'description': 'Built in the Thuon visual workflow IDE',
			**({'active_window': flow_window} if flow_window else {}),
			**({'on_error_pipeline': on_error_pipeline} if on_error_pipeline else {}),
			**({'triggers': triggers} if triggers else {}),
			**({'environment': environment} if environment else {}),
			**({'destinations': destinations} if destinations else {}),
			'steps': [{'name': s['name'], 'capability': s['capability'], **({'method': s['method']} if s.get('method') else {}), **({'delay_before_s': s['delay_before_s']} if s.get('delay_before_s') else {}), **({'when': s['when']} if s.get('when') else {}), **({'on_false': s['on_false']} if s.get('when') and s.get('on_false') != 'skip' else {}), **({'active_window': s['active_window']} if s.get('active_window') else {}), **({'retry': s['retry']} if s.get('retry') and (s['retry'].get('max_attempts', 1) > 1 or s['retry'].get('delay_s') or s['retry'].get('backoff') != 'fixed') else {}), **({'continue_on_error': True} if s.get('continue_on_error') else {}), **({'for_each': s['for_each']} if s.get('for_each') else {}), 'params': s['params']} for s in ordered],
		}
		inputs = body.get('inputs') if isinstance(body.get('inputs'), dict) else {}
		results: dict[str, object] = {}
		try:
			from core.pipeline_hooks import PipelineHooks
			from core.pipeline_runner import PipelineRunner
			hooks = PipelineHooks()
			hooks.after_step.append(lambda event: results.__setitem__(event.step_name, event.result))
			runner = PipelineRunner(_PlatformShim(), hooks=hooks)  # type: ignore[arg-type]
			t0 = time.time()
			runner.run(spec, inputs)
			elapsed = round(time.time() - t0, 2)
		except Exception as exc:
			return jsonify({'error': str(exc), 'steps': results}), 500
		out = {'workflow': spec['name'], 'steps': results, 'elapsed': elapsed}
		if project_id:
			try:
				from core.chat_store import get_chat_store
				art = get_chat_store().add_artifact(
					project_id, 'pipeline_output', f"{spec['name']} run",
					json.dumps(out, indent=2, default=str),
					metadata={'workflow': spec['name'], 'inputs': inputs, 'elapsed': elapsed, 'source': 'workflow_ide'},
				)
				if art:
					out['artifact_id'] = art['id']
			except Exception:
				pass
		return jsonify(out)

	@app.route('/api/workflow/save', methods=['POST'])
	def workflow_save():
		import yaml as _yaml
		body = request.get_json(force=True, silent=True) or {}
		ordered, error = _workflow_ordered_steps(body)
		flow_window = str(body.get('active_window') or '').strip()
		environment = re.sub(r'[^A-Za-z0-9_-]', '', str(body.get('environment') or '').strip())
		triggers = _clean_triggers(body.get('triggers'))
		destinations = _clean_destinations(body.get('destinations'))
		on_error_pipeline = re.sub(r'[^A-Za-z0-9_.-]', '', str(body.get('on_error_pipeline') or '')).strip()
		if error:
			return jsonify({'error': error}), 400
		slug = re.sub(r'[^a-z0-9]+', '-', str(body.get('name') or 'workflow').lower()).strip('-') or 'workflow'
		pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		os.makedirs(pipelines_dir, exist_ok=True)
		spec = {
			'name': slug,
			'description': 'Built in the Thuon visual workflow IDE',
			**({'active_window': flow_window} if flow_window else {}),
			**({'on_error_pipeline': on_error_pipeline} if on_error_pipeline else {}),
			**({'triggers': triggers} if triggers else {}),
			**({'environment': environment} if environment else {}),
			**({'destinations': destinations} if destinations else {}),
			'steps': [{'name': s['name'], 'capability': s['capability'], **({'method': s['method']} if s.get('method') else {}), **({'delay_before_s': s['delay_before_s']} if s.get('delay_before_s') else {}), **({'when': s['when']} if s.get('when') else {}), **({'on_false': s['on_false']} if s.get('when') and s.get('on_false') != 'skip' else {}), **({'active_window': s['active_window']} if s.get('active_window') else {}), **({'retry': s['retry']} if s.get('retry') and (s['retry'].get('max_attempts', 1) > 1 or s['retry'].get('delay_s') or s['retry'].get('backoff') != 'fixed') else {}), **({'continue_on_error': True} if s.get('continue_on_error') else {}), **({'for_each': s['for_each']} if s.get('for_each') else {}), 'params': s['params']} for s in ordered],
		}
		path = os.path.join(pipelines_dir, slug + '.yaml')
		with open(path, 'w') as f:
			_yaml.safe_dump(spec, f, sort_keys=False)
		layout = body.get('layout')
		if isinstance(layout, dict):
			with open(os.path.join(pipelines_dir, slug + '.builder.json'), 'w') as f:
				json.dump(layout, f)
		_snapshot_workflow(slug)
		return jsonify({'name': slug, 'path': path}), 201

	def _snapshot_workflow(slug: str) -> str | None:
		"""Copy the live YAML (+layout) into .versions/<slug>/<ms>.yaml."""
		import shutil as _shutil

		pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		src = os.path.join(pipelines_dir, slug + '.yaml')
		if not os.path.exists(src):
			return None
		ver = str(int(time.time() * 1000))
		dest_dir = os.path.join(pipelines_dir, '.versions', slug)
		os.makedirs(dest_dir, exist_ok=True)
		_shutil.copyfile(src, os.path.join(dest_dir, ver + '.yaml'))
		layout_src = os.path.join(pipelines_dir, slug + '.builder.json')
		if os.path.exists(layout_src):
			_shutil.copyfile(layout_src, os.path.join(dest_dir, ver + '.builder.json'))
		return ver

	@app.route('/api/workflows/<slug>/versions', methods=['GET'])
	def workflow_versions(slug: str):
		slug = re.sub(r'[^a-z0-9-]+', '-', slug.lower()).strip('-')
		d = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines', '.versions', slug)
		versions = []
		if os.path.isdir(d):
			for fname in sorted(os.listdir(d), reverse=True):
				if fname.endswith('.yaml'):
					ver = fname[:-len('.yaml')]
					if ver.isdigit():
						versions.append({'version': ver, 'created_at': int(ver) / 1000.0})
		return jsonify({'name': slug, 'versions': versions})

	@app.route('/api/workflows/<slug>/versions/<version>', methods=['GET'])
	def workflow_version_get(slug: str, version: str):
		import yaml as _yaml

		slug = re.sub(r'[^a-z0-9-]+', '-', slug.lower()).strip('-')
		version = (version or '')
		if not version.isdigit():
			return jsonify({'error': 'invalid version'}), 400
		path = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines', '.versions', slug, version + '.yaml')
		if not os.path.exists(path):
			return jsonify({'error': 'version not found'}), 404
		with open(path) as f:
			spec = _yaml.safe_load(f) or {}
		return jsonify({'name': slug, 'version': version, 'steps': spec.get('steps') or [],
		                'triggers': spec.get('triggers') or [],
		                'active_window': spec.get('active_window') or '',
		                'on_error_pipeline': spec.get('on_error_pipeline') or ''})

	@app.route('/api/workflows/<slug>/rollback/<version>', methods=['POST'])
	def workflow_rollback(slug: str, version: str):
		import shutil as _shutil

		slug = re.sub(r'[^a-z0-9-]+', '-', slug.lower()).strip('-')
		version = (version or '')
		if not version.isdigit():
			return jsonify({'error': 'invalid version'}), 400
		base = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		snap = os.path.join(base, '.versions', slug, version + '.yaml')
		if not os.path.exists(snap):
			return jsonify({'error': 'version not found'}), 404
		_snapshot_workflow(slug)  # preserve pre-rollback state first
		_shutil.copyfile(snap, os.path.join(base, slug + '.yaml'))
		snap_layout = os.path.join(base, '.versions', slug, version + '.builder.json')
		live_layout = os.path.join(base, slug + '.builder.json')
		if os.path.exists(snap_layout):
			_shutil.copyfile(snap_layout, live_layout)
		elif os.path.exists(live_layout):
			os.remove(live_layout)
		return jsonify({'name': slug, 'rolled_back_to': version})

	@app.route('/api/workflow/<name>', methods=['GET'])
	def workflow_load(name):
		import yaml as _yaml
		slug = re.sub(r'[^a-z0-9]+', '-', str(name).lower()).strip('-')
		pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		path = os.path.join(pipelines_dir, slug + '.yaml')
		if not os.path.exists(path):
			return jsonify({'error': f'Workflow {name!r} not found'}), 404
		with open(path) as f:
			spec = _yaml.safe_load(f) or {}
		layout = None
		layout_path = os.path.join(pipelines_dir, slug + '.builder.json')
		if os.path.exists(layout_path):
			try:
				with open(layout_path) as f:
					layout = json.load(f)
			except Exception:
				layout = None
		return jsonify({'name': slug, 'steps': spec.get('steps') or [], 'layout': layout,
		               'active_window': spec.get('active_window') or '',
		               'on_error_pipeline': spec.get('on_error_pipeline') or '',
		               'triggers': spec.get('triggers') or [],
		               'destinations': spec.get('destinations') or [],
		               'environment': spec.get('environment') or ''})

	@app.route('/api/workflows', methods=['GET'])
	def workflows_list():
		pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		names = []
		if os.path.isdir(pipelines_dir):
			for fname in sorted(os.listdir(pipelines_dir)):
				if fname.endswith(('.yaml', '.yml')):
					names.append(fname.rsplit('.', 1)[0])
		return jsonify({'workflows': names})

	@app.route('/workflow')
	def workflow_builder_page():
		return render_template('workflow.html', capabilities=CAPABILITY_REGISTRY, category_map=_CATEGORY_MAP,
		                       capability_methods={c: _capability_methods(c) for c in _BUILDER_METHOD_CAPS if c in CAPABILITY_REGISTRY})

	# ── Run history ────────────────────────────────────────────────────────

	@app.route('/api/history')
	def run_history():
		return jsonify(list(_run_history))

	# ── Streaming SSE ──────────────────────────────────────────────────────

	@app.route('/api/stream/<cap_name>', methods=['POST'])
	def stream_capability(cap_name):
		if cap_name not in CAPABILITY_REGISTRY:
			return jsonify({'error': f'Capability "{cap_name}" not found'}), 404

		cfg  = CAPABILITY_REGISTRY[cap_name]
		body = request.get_json(force=True, silent=True) or {}
		for p in cfg['params']:
			val = body.get(p['name'])
			if val is None and not p['required'] and 'default' in p:
				body[p['name']] = p['default']

		def _generate():
			import json as _json, inspect as _inspect

			class _StreamProxy:
				"""Wraps an AIModel; intercepts generate_text to emit live tokens."""
				def __init__(self, real_engine, token_buf: list):
					self._real    = real_engine
					self._buf     = token_buf
				def generate_text(self, prompt, generation_parameters={}):
					if hasattr(self._real, 'generate_stream'):
						full = ''
						for tok in self._real.generate_stream(prompt):
							full += tok
							self._buf.append(tok)
						return full
					return self._real.generate_text(prompt, generation_parameters)
				def __getattr__(self, name):
					return getattr(self._real, name)

			yield f"data: {_json.dumps({'type': 'start', 'capability': cap_name})}\n\n"
			t0 = time.time()
			token_buf: list[str] = []
			real_engine = _get_services().get('ai_engine')
			proxy = _StreamProxy(real_engine, token_buf) if real_engine is not None else None
			try:
				instance    = _build_instance(cap_name, ai_engine_override=proxy)
				method      = getattr(instance, cfg['method'])
				sig         = _inspect.signature(method)
				call_kwargs = {k: v for k, v in body.items() if k in sig.parameters}

				# For live streaming: run the capability and interleave tokens as they arrive
				# token_buf is populated by _StreamProxy.generate_text during method execution
				result = method(**call_kwargs)
				elapsed = round(time.time() - t0, 2)
				_run_history.appendleft({
					'cap_name': cap_name, 'params': body,
					'status': 'success', 'elapsed': elapsed,
					'ts': time.time(),
				})
				_record_run(cap_name, body, result, 'success', elapsed, 200)
				# Emit tokens collected during generation (live if model streamed, post-hoc otherwise)
				if token_buf:
					for tok in token_buf:
						if tok:
							yield f"data: {_json.dumps({'type': 'token', 'text': tok})}\n\n"
				elif isinstance(result, dict):
					# Fallback chunking for non-streaming engines
					for _k in ('content', 'report', 'analysis', 'result', 'text', 'summary', 'answer', 'brief'):
						_v = result.get(_k)
						if isinstance(_v, str) and _v:
							for _i in range(0, len(_v), 80):
								yield f"data: {_json.dumps({'type': 'token', 'text': _v[_i:_i+80]})}\n\n"
							break
				yield f"data: {_json.dumps({'type': 'done', 'result': result, 'elapsed': elapsed})}\n\n"
			except Exception as exc:
				yield f"data: {_json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

		from flask import Response
		return Response(_generate(), mimetype='text/event-stream',
		                headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

	# ── Export (download file) ─────────────────────────────────────────────

	@app.route('/api/export', methods=['POST'])
	def export_result():
		import tempfile, os as _os
		from flask import send_file
		body   = request.get_json(force=True, silent=True) or {}
		fmt    = body.get('format', 'docx').lower()
		data   = body.get('data') or {}
		allowed = {'docx', 'pdf', 'xlsx', 'pptx'}
		if fmt not in allowed:
			return jsonify({'error': f'Unsupported format: {fmt}'}), 400

		try:
			from core.result import ThuonResult
			from flask import after_this_request
			result = ThuonResult(data, 'export')
			import os as _os
			_fd, tmp = tempfile.mkstemp(suffix=f'.{fmt}')
			_os.close(_fd)
			@after_this_request
			def _remove_tmp(response):
				try: _os.unlink(tmp)
				except OSError: pass
				return response
			if fmt == 'docx':
				result.to_docx(tmp)
			elif fmt == 'pdf':
				result.to_pdf(tmp)
			elif fmt == 'xlsx':
				result.to_xlsx(output_path=tmp)
			elif fmt == 'pptx':
				result.to_slides(tmp)
			mime_map = {'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
			            'pdf':  'application/pdf',
			            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
			            'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation'}
			return send_file(tmp, mimetype=mime_map[fmt],
			                 as_attachment=True,
			                 download_name=f'thuon_export.{fmt}')
		except Exception as exc:
			return jsonify({'error': str(exc)}), 500

	# ── Pipelines UI ───────────────────────────────────────────────────────

	@app.route('/pipelines')
	def pipelines_index():
		import glob, yaml as _yaml
		pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		specs = []
		for path in sorted(glob.glob(os.path.join(pipelines_dir, '*.yaml')) +
		                   glob.glob(os.path.join(pipelines_dir, '*.yml'))):
			try:
				with open(path) as f:
					spec = _yaml.safe_load(f)
				import re as _re

				def _inputs_of(obj):
					found = []
					if isinstance(obj, dict):
						for v in obj.values():
							found.extend(_inputs_of(v))
					elif isinstance(obj, list):
						for v in obj:
							found.extend(_inputs_of(v))
					elif isinstance(obj, str):
						found.extend(_re.findall(r'\{input\.(\w+)\}', obj))
					return found

				_steps = spec.get('steps', []) or []
				specs.append({'name': spec.get('name', os.path.basename(path)),
				              'description': spec.get('description', ''),
				              'steps': _steps,
				              'inputs': sorted(set(_inputs_of(_steps)))})
			except Exception:
				pass
		last_runs: dict = {}
		try:
			from core.pipeline_checkpoint_store import get_checkpoint_store

			_durations: dict[str, list[float]] = {}
			for run in get_checkpoint_store().list_runs(limit=300):
				name = run.get('pipeline_name')
				if not name:
					continue
				if name not in last_runs:
					last_runs[name] = {'started_at': run.get('started_at'), 'status': run.get('status')}
				try:
					dur = float(run.get('updated_at') or 0) - float(run.get('started_at') or 0)
					if dur > 0:
						_durations.setdefault(name, []).append(dur)
				except Exception:
					pass
			for name, ds in _durations.items():
				if name in last_runs and ds:
					last_runs[name]['avg_s'] = round(sum(ds[:5]) / len(ds[:5]), 1)
		except Exception:
			pass
		return render_template('pipelines.html', pipelines=specs, last_runs=last_runs)

	@app.route('/pipeline/<pipe_name>')
	def pipeline_page(pipe_name):
		import yaml as _yaml
		# Defence in depth: the default converter already rejects slashes.
		pipe_name = os.path.basename(pipe_name)
		pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		for ext in ('.yaml', '.yml'):
			path = os.path.join(pipelines_dir, pipe_name + ext)
			if os.path.exists(path):
				with open(path) as f:
					spec = _yaml.safe_load(f)
				# Extract {input.x} template vars
				import re
				raw = str(spec)
				inputs = sorted(set(re.findall(r'\{input\.(\w+)\}', raw)))
				return render_template('pipeline_run.html', spec=spec, inputs=inputs, pipe_name=pipe_name)
		flash(f'Pipeline "{pipe_name}" not found.', 'error')
		return render_template('pipelines.html', pipelines=[]), 404

	@app.route('/api/pipeline/<pipe_name>', methods=['POST'])
	def run_pipeline(pipe_name):
		import yaml as _yaml
		pipe_name = os.path.basename(pipe_name)
		body = request.get_json(force=True, silent=True) or {}
		project_id = str(body.pop('_project_id', '') or body.pop('project_id', '') or '')
		pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
		spec = None
		for ext in ('.yaml', '.yml'):
			path = os.path.join(pipelines_dir, pipe_name + ext)
			if os.path.exists(path):
				with open(path) as f:
					spec = _yaml.safe_load(f)
				break
		if spec is None:
			return jsonify({'error': f'Pipeline "{pipe_name}" not found'}), 404

		try:
			runner = _make_pipeline_runner()
			t0 = time.time()
			step_results = runner.run(spec, body)
			# runner.run returns a ThuonResult wrapper; unwrap before
			# jsonify (previously real runs 500'd after succeeding).
			if hasattr(step_results, 'to_dict'):
				step_results = step_results.to_dict()
			elapsed = round(time.time() - t0, 2)
			out = {'pipeline': pipe_name, 'steps': step_results, 'elapsed': elapsed}
			_run_id = getattr(runner, 'last_run_id', None)
			if _run_id:
				out['run_id'] = _run_id
				try:
					from core.pipeline_checkpoint_store import get_checkpoint_store as _gcs

					_timings = _gcs().get_step_results(_run_id)
					out['step_timings'] = {
						n: round(float(d.get('elapsed') or 0), 3) for n, d in _timings.items()
					}
				except Exception:
					pass
			artifact_id = None
			if project_id:
				try:
					from core.chat_store import get_chat_store
					art = get_chat_store().add_artifact(
						project_id, 'pipeline_output', f'{pipe_name} run',
						json.dumps(out, indent=2, default=str),
						metadata={'pipeline': pipe_name, 'inputs': body, 'elapsed': elapsed},
					)
					artifact_id = art['id'] if art else None
				except Exception:
					artifact_id = None
			if artifact_id:
				out['artifact_id'] = artifact_id
			try:
				from core.notification_bus import get_notification_bus

				get_notification_bus().publish(
					'pipeline_done', f'Pipeline finished: {pipe_name}',
					body=f'{elapsed}s · {len(step_results) if isinstance(step_results, dict) else "?"} steps',
					url=f'/pipeline/{pipe_name}')
			except Exception:
				pass
			return jsonify(out)
		except Exception as exc:
			return jsonify({'error': str(exc), 'pipeline': pipe_name}), 500

	# ── RFP tracker ────────────────────────────────────────────────────────────

	@app.route('/rfps')
	def rfps_index():
		from core.rfp_tracker import get_rfp_tracker, RFPStatus
		tracker = get_rfp_tracker()
		by_status = {s.value: tracker.all(status=s.value) for s in RFPStatus}
		return render_template('rfps.html', by_status=by_status, RFPStatus=RFPStatus)

	@app.route('/rfp/<rfp_id>')
	def rfp_detail(rfp_id):
		from core.rfp_tracker import get_rfp_tracker
		tracker = get_rfp_tracker()
		record  = tracker.get(rfp_id)
		if record is None:
			flash(f'RFP {rfp_id!r} not found.', 'error')
			return render_template('rfps.html', by_status={}, RFPStatus=None), 404
		# Bid/no-bid checkpoint recommendation, so the detail page can show
		# whether the score already decides the call or needs a human.
		try:
			checkpoint = tracker.suggest_checkpoint_action(rfp_id)
		except Exception as exc:  # noqa: BLE001
			logger.debug('Checkpoint suggestion unavailable for %s: %s', rfp_id, exc)
			checkpoint = None
		return render_template('rfp_detail.html', record=record, checkpoint=checkpoint)

	@app.route('/api/rfp/discover', methods=['POST'])
	def rfp_discover():
		body   = request.get_json(force=True, silent=True) or {}
		source = body.get('rfp_source', '')
		if not source:
			return jsonify({'error': 'rfp_source required'}), 400
		from core.rfp_tracker import get_rfp_tracker
		from core.notification_bus import get_notification_bus
		tracker = get_rfp_tracker()
		bus     = get_notification_bus()
		try:
			instance = _build_instance('rfp_ingester')
			parsed   = instance.ingest(rfp_source=source)
			record   = tracker.create(
				title=parsed.get('title', 'Untitled RFP'),
				issuer=parsed.get('issuer', 'Unknown'),
				summary=parsed.get('scope_summary', ''),
				source_url=source,
				deadline=parsed.get('deadline'),
			)
			bus.publish('rfp_found', f'New RFP: {record.title}',
			            body=f'Issuer: {record.issuer}', url=f'/rfp/{record.id}')
			return jsonify({'rfp_id': record.id, 'title': record.title,
			                'issuer': record.issuer, 'status': record.status.value})
		except Exception as exc:
			return jsonify({'error': str(exc)}), 500

	@app.route('/api/rfp/<rfp_id>/approve', methods=['POST'])
	def rfp_approve(rfp_id):
		from core.rfp_tracker import get_rfp_tracker
		body   = request.get_json(force=True, silent=True) or {}
		phase  = body.get('phase', '')
		tracker = get_rfp_tracker()
		record  = tracker.get(rfp_id)
		if record is None:
			return jsonify({'error': 'RFP not found'}), 404
		if phase not in ('bid', 'strategy', 'review', 'outcome'):
			return jsonify({'error': f'Unknown phase {phase!r}. Use: bid, strategy, review, outcome'}), 400
		try:
			if phase == 'outcome':
				outcome = str(body.get('outcome') or '')
				if outcome not in ('won', 'lost'):
					return jsonify({'error': "outcome must be 'won' or 'lost'"}), 400
				updated = tracker.advance_status(rfp_id, outcome)
			# 'bid' requires two FSM hops: discovered→evaluating→awaiting_strategy
			elif phase == 'bid':
				if record.status.value == 'discovered':
					tracker.advance_status(rfp_id, 'evaluating')
				updated = tracker.advance_status(rfp_id, 'awaiting_strategy')
			elif phase == 'strategy':
				updated = tracker.advance_status(rfp_id, 'responding')
			else:  # review
				updated = tracker.advance_status(rfp_id, 'submitted')
			if updated is None:
				return jsonify({'error': 'RFP not found'}), 404
			return jsonify(updated.to_dict())
		except ValueError as exc:
			return jsonify({'error': str(exc)}), 422

	@app.route('/api/rfp/<rfp_id>', methods=['PATCH'])
	def rfp_update(rfp_id):
		from core.rfp_tracker import get_rfp_tracker
		body    = request.get_json(force=True, silent=True) or {}
		tracker = get_rfp_tracker()
		record  = tracker.get(rfp_id)
		if record is None:
			return jsonify({'error': 'RFP not found'}), 404
		allowed = {'title', 'issuer', 'summary', 'deadline', 'bid_score',
		           'bid_recommendation', 'response_dir', 'pipeline_step'}
		fields  = {k: v for k, v in body.items() if k in allowed}
		updated = tracker.update(rfp_id, **fields)
		if updated is None:
			return jsonify({'error': 'RFP not found'}), 404
		return jsonify(updated.to_dict())

	@app.route('/api/rfps')
	def rfp_list_api():
		from core.rfp_tracker import get_rfp_tracker
		tracker = get_rfp_tracker()
		status  = request.args.get('status')
		return jsonify([r.to_dict() for r in tracker.all(status=status)])

	# ── Content hub ────────────────────────────────────────────────────────────

	@app.route('/content')
	def content_hub():
		from core.bundle import writable_data_dir as _wdd
		blog_posts = sorted((_wdd() / 'blog').glob('*.md'), reverse=True)[:10]
		posts = [{'name': p.stem, 'path': str(p)} for p in blog_posts]
		return render_template('content_hub.html', posts=posts)

	@app.route('/content/blog')
	def content_blog():
		from core.bundle import writable_data_dir as _wdd
		blog_dir = _wdd() / 'blog'
		posts    = sorted(blog_dir.glob('*.md'), reverse=True)
		post_list = [{'name': p.stem, 'size': p.stat().st_size} for p in posts]
		return render_template('content_blog.html', posts=post_list)

	@app.route('/content/social')
	def content_social():
		from core.bundle import writable_data_dir as _wdd
		ideas_dir = _wdd() / 'ideas'
		ideas     = []
		if ideas_dir.is_dir():
			ideas = [
				{'name': p.stem, 'text': p.read_text(encoding='utf-8')[:200]}
				for p in sorted(ideas_dir.glob('*.md'), reverse=True)
			]
		return render_template('content_social.html', ideas=ideas)

	@app.route('/content/website')
	def content_website():
		from core.settings_manager import get_settings as _gs
		s     = _gs()
		url   = s.get_setting('website.url', '')
		pages = s.get_setting('website.pages_to_refresh', [])
		from core.bundle import writable_data_dir as _wdd
		out_dir  = _wdd() / 'website_output'
		outfiles = list(out_dir.glob('*.md')) if out_dir.is_dir() else []
		return render_template('content_website.html', url=url, pages=pages,
		                       outfiles=[f.name for f in outfiles])

	@app.route('/api/ideas', methods=['POST'])
	def save_idea():
		import time as _time
		from core.bundle import writable_data_dir as _wdd
		body  = request.get_json(force=True, silent=True) or {}
		text  = (body.get('text') or '').strip()
		if not text:
			return jsonify({'error': 'text required'}), 400
		ideas_dir = _wdd() / 'ideas'
		ideas_dir.mkdir(parents=True, exist_ok=True)
		fname = ideas_dir / f'{_time.strftime("%Y%m%d-%H%M%S")}.md'
		fname.write_text(text, encoding='utf-8')
		return jsonify({'saved': str(fname)})

	# ── Company settings ───────────────────────────────────────────────────────

	@app.route('/settings/company/wizard')
	def company_wizard():
		return render_template('company_wizard.html')

	@app.route('/settings/company')
	def company_settings():
		from core.company_kb_guide import KB_GUIDES, file_status
		from core.company_profile import get_company_profile
		profile = get_company_profile()
		files   = profile.list_files()
		selected = request.args.get('file', files[0] if files else '')
		if selected not in files:
			# Never pass a caller-supplied path through to the filesystem.
			selected = files[0] if files else ''
		_nolog = request.args.get('nolog') == '1'
		content  = profile.get_file(selected, log=not _nolog) if selected else ''
		stats = {f: file_status(profile.get_file(f, log=False)) for f in files}
		stub_count = sum(1 for s in stats.values() if s != 'filled')
		mtimes = {}
		for f in files:
			try:
				mtimes[f] = (profile._dir / f).stat().st_mtime
			except Exception:
				pass
		kb_usage_top = sorted(profile.kb_usage_counts(days=7).items(), key=lambda kv: -kv[1])[:5]
		return render_template('company_settings.html',
		                       files=files, selected=selected, content=content,
		                       guides=KB_GUIDES, guide=KB_GUIDES.get(selected),
		                       file_stats=stats, stub_count=stub_count,
		                       file_mtimes=mtimes, kb_usage_top=kb_usage_top)

	@app.route('/settings/company/export.zip')
	def company_kb_export():
		import io
		import zipfile

		from flask import send_file

		from core.company_profile import get_company_profile

		profile = get_company_profile()
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
			for f in profile.list_files():
				p = profile._dir / f
				if p.is_file():
					zf.writestr(f, p.read_text(encoding='utf-8', errors='replace'))
		buf.seek(0)
		return send_file(buf, mimetype='application/zip',
		                 as_attachment=True, download_name='thuon-company-kb.zip')

	@app.route('/api/settings/company/extract', methods=['POST'])
	def company_extract():
		from core.company_kb_guide import extract_company_fields, fetch_company_pages
		body = request.get_json(force=True, silent=True) or {}
		url = str(body.get('url') or '').strip()
		if not url:
			return jsonify({'error': 'url is required'}), 400
		text, pages, warnings = fetch_company_pages(url)
		if not text:
			return jsonify({'error': 'Could not fetch that website', 'warnings': warnings}), 502
		ai = _get_services().get('ai_engine')
		fields, extract_warnings, status = extract_company_fields(text, ai)
		return jsonify({
			'fields': fields,
			'pages_fetched': pages,
			'text_chars': len(text),
			'status': status,
			'warnings': warnings + extract_warnings,
		})

	@app.route('/api/settings/company/<filename>', methods=['POST'])
	def save_company_file(filename):
		import re as _re
		from core.company_profile import get_company_profile
		if not _re.match(r'^[\w\-]+\.md$', filename):
			return jsonify({'error': 'Invalid filename'}), 400
		body    = request.get_json(force=True, silent=True) or {}
		content = body.get('content', '')
		profile = get_company_profile()
		out     = profile._dir / filename
		out.write_text(content, encoding='utf-8')
		profile.reload()
		return jsonify({'saved': filename})

	# ── Notifications (SSE) ────────────────────────────────────────────────────

	@app.route('/api/notifications/stream')
	def notifications_stream():
		from flask import Response
		from core.notification_bus import get_notification_bus
		bus = get_notification_bus()
		return Response(
			bus.stream(),
			mimetype='text/event-stream',
			headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
		)

	@app.route('/api/notifications')
	def notifications_list():
		from core.notification_bus import get_notification_bus
		bus   = get_notification_bus()
		limit = int(request.args.get('limit', 20))
		return jsonify({
			'notifications': bus.history(limit=limit),
			'unread_count':  bus.unread_count(),
		})

	@app.route('/api/notifications/read', methods=['POST'])
	def notifications_mark_read():
		from core.notification_bus import get_notification_bus
		get_notification_bus().mark_all_read()
		return jsonify({'ok': True})

	# ── neditor webhook ────────────────────────────────────────────────────────

	@app.route('/api/neditor/webhook', methods=['POST'])
	def neditor_webhook():
		import hashlib, hmac as _hmac
		from core.notification_bus import get_notification_bus
		from core.settings_manager import get_settings

		secret = str(get_settings().get_setting('neditor.webhook_secret') or '').encode()
		if secret:
			sig   = request.headers.get('X-Neditor-Signature', '')
			body_bytes = request.get_data(cache=True)
			expected = 'sha256=' + _hmac.new(secret, body_bytes, hashlib.sha256).hexdigest()
			if not _hmac.compare_digest(sig, expected):
				return jsonify({'error': 'invalid signature'}), 401
			body = (request.get_json(force=True, silent=True) or {})
		else:
			body = request.get_json(force=True, silent=True) or {}

		event = body.get('event', '')
		path  = body.get('path', '')
		bus   = get_notification_bus()
		if event == 'exported':
			bus.publish('neditor_exported', 'Document exported', body=path, url='/rfps')
		elif event == 'approved':
			bus.publish('neditor_approved', 'Document approved', body=path)
		return jsonify({'ok': True})

	# ── Jinja2 filters ─────────────────────────────────────────────────────────

	@app.template_filter('todelta')
	def todelta_filter(date_str: str) -> int:
		from datetime import date
		try:
			return (date.fromisoformat(date_str) - date.today()).days
		except Exception:
			return 0

	@app.template_filter('fromts')
	def fromts_filter(ts: int) -> str:
		from datetime import datetime
		try:
			return datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M')
		except Exception:
			return ''

	# ── Tasks ──────────────────────────────────────────────────────────────────

	@app.route('/tasks')
	def tasks_view():
		from core.task_store import get_task_store
		from datetime import date
		store = get_task_store()
		return render_template(
			'tasks.html',
			by_status=store.by_status(),
			stats=store.stats(),
			now_date=date.today().isoformat(),
		)

	@app.route('/api/tasks', methods=['POST'])
	def tasks_create():
		from core.task_store import get_task_store
		body = request.get_json(force=True, silent=True) or {}
		title = body.get('title', '').strip()
		if not title:
			return jsonify({'error': 'title required'}), 400
		task = get_task_store().create(
			title=title,
			notes=body.get('notes', ''),
			priority=int(body.get('priority', 2)),
			due_date=body.get('due_date') or None,
			project=body.get('project', ''),
			tags=body.get('tags', ''),
		)
		return jsonify(task)

	@app.route('/api/tasks/<task_id>', methods=['PATCH'])
	def tasks_update(task_id: str):
		from core.task_store import get_task_store
		body = request.get_json(force=True, silent=True) or {}
		task = get_task_store().update(task_id, **body)
		if task is None:
			return jsonify({'error': 'not found'}), 404
		return jsonify(task)

	@app.route('/api/tasks/<task_id>', methods=['DELETE'])
	def tasks_delete(task_id: str):
		from core.task_store import get_task_store
		ok = get_task_store().delete(task_id)
		return jsonify({'ok': ok})

	@app.route('/api/tasks')
	def tasks_list():
		from core.task_store import get_task_store
		store  = get_task_store()
		status = request.args.get('status')
		tasks  = store.all(status=status, include_completed=request.args.get('all') == '1')
		return jsonify(tasks)

	# ── Calendar ───────────────────────────────────────────────────────────────

	@app.route('/calendar')
	def calendar_view():
		from core.calendar_store import get_calendar_store, EVENT_TYPES
		from datetime import date
		cal   = get_calendar_store()
		today = date.today()
		year  = int(request.args.get('year',  today.year))
		month = int(request.args.get('month', today.month))
		month_evs  = cal.for_month(year, month)
		upcoming   = cal.upcoming(days=30)
		past_cutoff = today.isoformat()
		overdue_evs = [e for e in cal.all(include_past=True) if e['date'] < past_cutoff][-5:]
		return render_template(
			'calendar.html',
			month_events=month_evs,
			upcoming=upcoming,
			overdue_events=overdue_evs,
			upcoming_count=len(upcoming),
			event_types=EVENT_TYPES,
			current_year=year,
			current_month=month,
		)

	@app.route('/api/events', methods=['GET'])
	def events_list():
		from core.calendar_store import get_calendar_store
		cal   = get_calendar_store()
		year  = request.args.get('year')
		month = request.args.get('month')
		if year and month:
			return jsonify(cal.for_month(int(year), int(month)))
		return jsonify(cal.upcoming(days=60))

	@app.route('/api/events', methods=['POST'])
	def events_create():
		from core.calendar_store import get_calendar_store
		body = request.get_json(force=True, silent=True) or {}
		if not body.get('title') or not body.get('date'):
			return jsonify({'error': 'title and date required'}), 400
		ev = get_calendar_store().create(
			title=body['title'],
			date=body['date'],
			event_type=body.get('event_type', 'other'),
			time=body.get('time'),
			end_date=body.get('end_date'),
			recurrence=body.get('recurrence') or None,
			notes=body.get('notes', ''),
			ref_id=body.get('ref_id'),
			ref_type=body.get('ref_type'),
			alert_days=body.get('alert_days', '7,1'),
		)
		return jsonify(ev)

	@app.route('/api/events/<event_id>', methods=['PATCH'])
	def events_update(event_id: str):
		from core.calendar_store import get_calendar_store
		body = request.get_json(force=True, silent=True) or {}
		occ = str(body.pop('occ', '') or '')
		_store = get_calendar_store()
		ev = _store.detach_occurrence(event_id, occ, **body) if occ else _store.update(event_id, **body)
		if ev is None:
			return jsonify({'error': 'not found'}), 404
		return jsonify(ev)

	@app.route('/api/events/<event_id>', methods=['DELETE'])
	def events_delete(event_id: str):
		from core.calendar_store import get_calendar_store
		occ = (request.args.get('occ') or '')
		_store = get_calendar_store()
		ok = _store.delete_occurrence(event_id, occ) if occ else _store.delete(event_id)
		return jsonify({'ok': ok})

	@app.route('/api/calendar/alerts')
	def calendar_alerts():
		from core.calendar_store import get_calendar_store

		return jsonify({'alerts': get_calendar_store().due_alerts()})

	@app.route('/api/events/sync_rfp', methods=['POST'])
	def events_sync_rfp():
		from core.calendar_store import get_calendar_store
		added = get_calendar_store().sync_rfp_deadlines()
		return jsonify({'added': added})

	# ── Memory ─────────────────────────────────────────────────────────────────

	@app.route('/memory')
	def memory_view():
		from core.memory_store import get_memory_store
		ms = get_memory_store()
		return render_template(
			'memory.html',
			user_content=ms.read_user(),
			mem_content=ms.read_memory(),
			episodes=ms.recent_episodes(limit=30),
			stats=ms.stats(),
		)

	@app.route('/api/memory/<mem_type>', methods=['POST'])
	def memory_save(mem_type: str):
		from core.memory_store import get_memory_store
		if mem_type not in ('user', 'memory'):
			return jsonify({'error': 'invalid type'}), 400
		body    = request.get_json(force=True, silent=True) or {}
		content = body.get('content', '')
		ms      = get_memory_store()
		if mem_type == 'user':
			ms.write_user(content)
		else:
			ms.write_memory(content)
		return jsonify({'saved': mem_type})

	@app.route('/api/memory/<mem_type>/add_fact', methods=['POST'])
	def memory_add_fact(mem_type: str):
		from core.memory_store import get_memory_store
		if mem_type not in ('user', 'memory'):
			return jsonify({'error': 'invalid type'}), 400
		body = request.get_json(force=True, silent=True) or {}
		fact = body.get('fact', '').strip()
		if not fact:
			return jsonify({'error': 'fact required'}), 400
		ms = get_memory_store()
		if mem_type == 'user':
			ms.add_user_fact(fact)
		else:
			ms.add_memory_fact(fact)
		return jsonify({'added': fact})

	@app.route('/api/memory/episodes')
	def memory_episodes():
		from core.memory_store import get_memory_store
		ms    = get_memory_store()
		query = request.args.get('q', '').strip()
		limit = int(request.args.get('limit', 20))
		if query:
			results = ms.search_episodes(query, limit=limit)
		else:
			results = ms.recent_episodes(limit=limit)
		return jsonify(results)

	@app.route('/api/memory/consolidate', methods=['POST'])
	def memory_consolidate():
		body         = request.get_json(force=True, silent=True) or {}
		conversation = body.get('conversation', '')
		svc          = _get_services()
		try:
			import importlib
			mod  = importlib.import_module('capabilities.memory_consolidator')
			inst = mod.MemoryConsolidator(ai_engine=svc['ai_engine'])
			result = inst.consolidate(
				conversation=conversation,
				force_full_scan=body.get('force_full_scan', not conversation),
			)
		except Exception as exc:
			return jsonify({'error': str(exc)}), 500
		return jsonify(result)

	# ── CRM ────────────────────────────────────────────────────────────────────

	@app.route('/crm')
	def crm_index():
		from core.crm_store import get_crm_store
		store = get_crm_store()
		contacts = store.search_contacts()[:50]
		last_touch: dict = {}
		for c in contacts:
			try:
				hist = store.get_contact_history(c['id'], limit=1)
				last_touch[c['id']] = hist[0].get('created_at') if hist else None
			except Exception:
				last_touch[c['id']] = None
		return render_template('crm.html', contacts=contacts, last_touch=last_touch)

	@app.route('/api/crm/contacts', methods=['GET'])
	def crm_contacts_list():
		from core.crm_store import get_crm_store
		store = get_crm_store()
		q     = request.args.get('q', '')
		limit = int(request.args.get('limit', 50))
		contacts = store.search_contacts(query=q) if q else store.search_contacts()
		return jsonify({'contacts': contacts[:limit]})

	@app.route('/api/crm/contacts', methods=['POST'])
	def crm_contact_create():
		from core.crm_store import get_crm_store
		body  = request.get_json(force=True, silent=True) or {}
		store = get_crm_store()
		cid   = store.upsert_contact(
			name=body.get('name', ''),
			role=body.get('role', ''),
			organization=body.get('organization') or body.get('org_name', ''),
			email=body.get('email', ''),
			phone=body.get('phone', ''),
			linkedin=body.get('linkedin', ''),
			notes=body.get('notes', ''),
		)
		return jsonify({'id': cid}), 201

	@app.route('/api/crm/contacts/<contact_id>', methods=['GET'])
	def crm_contact_get(contact_id):
		from core.crm_store import get_crm_store
		c = get_crm_store().get_contact(contact_id)
		if c is None:
			return jsonify({'error': 'not found'}), 404
		return jsonify(c)

	@app.route('/api/crm/contacts/<contact_id>', methods=['PATCH'])
	def crm_contact_patch(contact_id):
		from core.crm_store import get_crm_store

		body = request.get_json(force=True, silent=True) or {}
		fields = {}
		if 'name' in body: fields['name'] = str(body.get('name') or '')
		if 'role' in body: fields['role'] = str(body.get('role') or '')
		if 'org_name' in body: fields['organization'] = str(body.get('org_name') or '')
		if 'organization' in body: fields['organization'] = str(body.get('organization') or '')
		if 'email' in body: fields['email'] = str(body.get('email') or '')
		if 'phone' in body: fields['phone'] = str(body.get('phone') or '')
		if 'linkedin' in body: fields['linkedin'] = str(body.get('linkedin') or '')
		if 'notes' in body: fields['notes'] = str(body.get('notes') or '')
		if 'tags' in body: fields['tags'] = body.get('tags') if isinstance(body.get('tags'), list) else []
		updated = get_crm_store().update_contact(contact_id, **fields)
		if updated is None:
			return jsonify({'error': 'Contact not found'}), 404
		return jsonify(updated)

	@app.route('/api/crm/contacts/<contact_id>/interactions', methods=['POST'])
	def crm_log_interaction(contact_id):
		from core.crm_store import get_crm_store
		body  = request.get_json(force=True, silent=True) or {}
		store = get_crm_store()
		iid   = store.log_interaction(
			contact_id=contact_id,
			interaction_type=body.get('type', 'note'),
			subject=body.get('subject', ''),
			notes=body.get('notes') or body.get('summary', ''),
			rfp_id=body.get('rfp_id', ''),
		)
		return jsonify({'id': iid}), 201

	@app.route('/api/crm/orgs', methods=['POST'])
	def crm_org_upsert():
		from core.crm_store import get_crm_store
		body  = request.get_json(force=True, silent=True) or {}
		store = get_crm_store()
		oid   = store.upsert_org(
			name=body.get('name', ''),
			org_type=body.get('type', 'agency'),
			certifications=body.get('certifications', []),
			notes=body.get('notes', ''),
		)
		return jsonify({'id': oid}), 201

	# ── Voice / audio intake ────────────────────────────────────────────────────

	@app.route('/api/transcribe/status')
	def transcribe_status():
		from core.transcribe import status as _transcribe_status

		return jsonify(_transcribe_status())

	@app.route('/api/transcribe', methods=['POST'])
	def transcribe_audio():
		"""Local dictation: Cohere Transcribe 2 Nano (open weights, on-device).

		Accepts multipart 'audio' (e.g. browser MediaRecorder webm/opus) plus
		an optional 'language' field ('auto' default). Returns the transcript.
		"""
		from core.transcribe import TranscribeUnavailable, transcribe_bytes

		upload = request.files.get('audio')
		if upload is None:
			return jsonify({'error': "multipart field 'audio' is required"}), 400
		data = upload.read()
		suffix = os.path.splitext(upload.filename or '')[1] or '.webm'
		language = (request.form.get('language') or 'auto')
		try:
			result = transcribe_bytes(data, suffix=suffix, language=language)
		except TranscribeUnavailable as exc:
			return jsonify({'error': str(exc)}), 503
		except Exception as exc:  # model load / inference failures surface cleanly
			return jsonify({'error': f'transcription failed: {exc}'}), 500
		result.pop('chunks', None)
		return jsonify(result)

	@app.route('/api/voice', methods=['POST'])
	def voice_invoke():
		"""
		Transcribe an audio file then route the text through the SkillRegistry.
		Accepts multipart/form-data with an 'audio' file field, or JSON with
		{'audio_path': '/abs/path/to/file.wav'}.
		Returns the capability result plus the transcription.
		"""
		import tempfile, os
		from core.skill_registry import SkillRegistry

		# Resolve audio bytes or path
		audio_path: str | None = None
		tmp_path:   str | None = None

		if 'audio' in request.files:
			f = request.files['audio']
			suffix = os.path.splitext(f.filename or '.wav')[1] or '.wav'
			with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
				f.save(tmp)
				audio_path = tmp.name
				tmp_path   = tmp.name
		else:
			body = request.get_json(force=True, silent=True) or {}
			audio_path = body.get('audio_path')

		if not audio_path:
			return jsonify({'error': 'No audio provided. Send multipart audio field or JSON audio_path.'}), 400

		try:
			# Step 1: transcribe
			import importlib
			whisper_mod  = importlib.import_module('tools.whisper_transcribe')
			transcription = whisper_mod.WhisperTranscriber().transcribe(audio_path)
			if isinstance(transcription, dict) and transcription.get('status') == 'error':
				return jsonify({'error': transcription.get('error', 'transcription failed')}), 500
			text = transcription if isinstance(transcription, str) else transcription.get('text', '')
			if not text.strip():
				return jsonify({'transcription': text, 'error': 'Empty transcription'}), 200

			# Step 2: route through skill registry
			registry = SkillRegistry.get_instance()
			matches  = registry.search(text, top_k=1)
			if not matches:
				return jsonify({'transcription': text, 'error': 'No matching capability found'}), 200

			cap_name = matches[0].name
			if cap_name not in CAPABILITY_REGISTRY:
				return jsonify({'transcription': text, 'error': f'Capability {cap_name} not available'}), 200

			cfg = CAPABILITY_REGISTRY[cap_name]
			# Feed the transcript to the first required string parameter.
			first_param = next(
				(p['name'] for p in cfg['params'] if p.get('required') and p.get('type') == 'str'),
				None,
			)
			if first_param is None:
				return jsonify({'transcription': text, 'error': f'{cap_name} takes no text input'}), 200

			instance = _build_instance(cap_name)
			result   = getattr(instance, cfg['method'])(**{first_param: text})
			return jsonify({
				'transcription': text,
				'capability':    cap_name,
				'result':        result if isinstance(result, dict) else {'output': str(result)},
			})
		finally:
			if tmp_path and os.path.exists(tmp_path):
				os.unlink(tmp_path)

	@app.route('/api/tts/engines')
	def tts_engines():
		from core.tts import available_engines

		return jsonify({'engines': available_engines()})

	@app.route('/api/tts', methods=['POST'])
	def tts():
		"""
		Render text to speech with the local engine.
		Body: {text, voice?, rate?}. Returns AIFF audio on success.
		"""
		body = request.get_json(force=True, silent=True) or {}
		text = str(body.get('text') or '').strip()
		if not text:
			return jsonify({'error': 'text is required'}), 400

		from core.tts import synthesize
		out = synthesize(text, voice=str(body.get('voice') or ''), rate=int(body.get('rate') or 0),
		                 engine=str(body.get('engine') or ''))
		if out.get('status') != 'success':
			return jsonify({'error': out.get('error', 'TTS failed')}), 503

		from flask import send_file, after_this_request
		path = out['path']

		@after_this_request
		def _cleanup(response):
			try:
				os.unlink(path)
			except OSError:
				pass
			return response

		_ext = {'edge-tts': 'mp3', 'gtts': 'mp3', 'pyttsx3': 'wav', 'say': 'aiff',
		       'espeak-ng': 'wav', 'espeak': 'wav'}.get(out.get('engine') or '', 'aiff')
		return send_file(path, mimetype='audio/' + ('mpeg' if _ext == 'mp3' else 'x-aiff' if _ext == 'aiff' else 'wav'),
		                 download_name=f'speech.{_ext}')

	# ── Federated KB contribution ───────────────────────────────────────────────

	@app.route('/settings/company/contribute')
	def kb_contribute_page():
		from core.company_profile import get_company_profile
		files = get_company_profile().list_files()
		return render_template('kb_contribute.html', files=files)

	@app.route('/api/kb/contribute', methods=['POST'])
	def kb_contribute():
		"""
		Submit a proposed KB update for AI review before merging.
		Body: {file_name, proposed_content, contributor}
		Returns the KnowledgeReviewer verdict.
		"""
		body        = request.get_json(force=True, silent=True) or {}
		file_name   = body.get('file_name', '')
		proposed    = body.get('proposed_content', '')
		contributor = body.get('contributor', 'anonymous')

		if not file_name or not proposed:
			return jsonify({'error': 'file_name and proposed_content are required'}), 400

		svc = _get_services()
		try:
			import importlib
			mod  = importlib.import_module('capabilities.knowledge_reviewer')
			inst = mod.KnowledgeReviewer(ai_engine=svc['ai_engine'])
			result = inst.review_contribution(
				file_name=file_name,
				proposed_content=proposed,
				contributor=contributor,
			)
		except Exception as exc:
			return jsonify({'error': str(exc)}), 500
		try:
			import json as _json

			from core.bundle import writable_data_dir as _wdd

			_log = _wdd() / 'kb_contributions.jsonl'
			with _log.open('a', encoding='utf-8') as fh:
				fh.write(_json.dumps({'ts': time.time(), 'file': file_name, 'contributor': contributor}) + '\n')
			result['queue_position'] = sum(1 for _ in _log.read_text(encoding='utf-8', errors='replace').splitlines() if _.strip())
			result['ref'] = _log.name[:-6] + '-' + str(result['queue_position'])
		except Exception:
			pass
		return jsonify(result)

	# ── Pipeline resume ─────────────────────────────────────────────────────────

	@app.route('/api/pipeline/<run_id>/resume', methods=['POST'])
	def pipeline_resume(run_id):
		"""Resume a checkpointed pipeline run from the last successful step."""
		from core.pipeline_checkpoint_store import get_checkpoint_store
		store = get_checkpoint_store()
		run   = store.get_run(run_id)
		if run is None:
			return jsonify({'error': f'Run {run_id} not found'}), 404

		pipeline_name = run['pipeline_name']
		inputs        = run.get('inputs') or {}
		try:
			result = _make_pipeline_runner().run(
				pipeline_name,
				inputs=inputs,
				run_id=run_id,
			)
		except Exception as exc:
			return jsonify({'error': str(exc)}), 500

		return jsonify({'run_id': run_id, 'result': result if isinstance(result, dict) else {'output': str(result)}})

	# Opt-in Telegram getUpdates polling (THUON_TELEGRAM_POLLING=1):
	# outbound-only approval decisions, no public webhook needed.
	try:
		from core.telegram import start_polling as _start_tg_polling

		_start_tg_polling()
	except Exception:
		pass

	return app


def run_app(host: str | None = None, port: int = 5000, debug: bool = False):
	"""
	Serve the web UI.

	Binds to loopback by default. The API is unauthenticated and reaches
	capabilities that run as root across the fleet, so exposing it on a
	public interface is an explicit decision: pass host='0.0.0.0' or set
	flask.host in config.yaml, and put an authenticating proxy in front.
	"""
	settings = get_settings()
	if host is None:
		host = settings.get_setting('flask.host', '127.0.0.1')
	if host not in ('127.0.0.1', 'localhost', '::1') and not settings.get_setting('flask.allow_public_bind', False):
		logger.warning(
			'Binding Thuon to %s — the API is unauthenticated. '
			'Set flask.allow_public_bind: true to silence this.', host,
		)
	app = create_app()
	app.run(host=host, port=port, debug=debug)


if __name__ == '__main__':
	run_app(debug=True)
