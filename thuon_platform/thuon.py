# thuon_platform/thuon.py
"""
Thuon — the single import you need.

  from thuon import Thuon
  t = Thuon()

  # Natural language dispatch (#1)
  result = t.do("research the impact of AI on Kenyan fintech and produce a PDF")

  # Autowired capability access (#2)
  result = t.research_assistant(query="AI trends", depth="deep")

  # Fluent results (#3)
  t.research_assistant(query="AI in healthcare").to_pdf().to_slides()

  # Capability decorator (#4)
  @t.capability(deps=['ai_engine', 'search_engine'])
  def my_sector_analyzer(ai_engine, search_engine, sector: str) -> dict:
      ...

  # Streaming (#5)
  for chunk in t.research_assistant.stream("AI in agriculture"):
      print(chunk['text'], end='', flush=True)

  # Typed inputs (#6)
  from core.schemas import ResearchInput
  result = t.research_assistant(ResearchInput(query="...", depth="phd"))

  # Pipeline-as-YAML (#7)
  result = t.run_pipeline("competitive_report", company="Safaricom", industry="telecom")

  # Hot-reload config (#8)
  t.reload_config()
  t.model("llama3.3").do("summarize EU AI Act")

  # Explain/trace (#9)
  result = t.do("analyze contract", explain=True)
  print(result.explain())

  # Self-describing (#10)
  t.capabilities()
  t.capabilities(task="find government procurement opportunities")
"""

from __future__ import annotations
import importlib
import inspect
import os
import time
from typing import Any, Iterator

from core.result import ThuonResult
from core.settings_manager import get_settings


# ── Capability registry ────────────────────────────────────────────────────

_REGISTRY: dict[str, dict] = {
	'research_assistant': {
		'module': 'capabilities.research_assistant',
		'class': 'ResearchAssistant',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'perform_research',
		'description': 'Multi-depth web research on any topic',
		'keywords': ['research', 'investigate', 'find information', 'look up', 'study', 'analyze'],
		'example': 't.research_assistant(research_query="AI trends in Africa", depth="deep")',
	},
	'deep_researcher': {
		'module': 'capabilities.deep_researcher',
		'class': 'DeepResearcher',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'research',
		'description': 'PhD-level comprehensive research with Semantic Scholar citation chaining',
		'keywords': ['deep research', 'comprehensive', 'academic', 'phd', 'literature review'],
		'example': 't.deep_researcher(query="CRISPR applications", level="phd")',
	},
	'competitive_intelligence_operative': {
		'module': 'capabilities.competitive_intelligence_operative',
		'class': 'CompetitiveIntelligenceOperative',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'analyze_competitor_landscape',
		'description': 'Competitive analysis and market intelligence',
		'keywords': ['competitive', 'competitor', 'market analysis', 'company analysis', 'compare'],
		'example': 't.competitive_intelligence_operative(competitors=["Safaricom"], areas_of_focus=["mobile money"])',
	},
	'pipeline_planner': {
		'module': 'capabilities.pipeline_planner',
		'class': 'PipelinePlanner',
		'deps': ['ai_engine'],
		'method': 'plan',
		'description': 'Compile a natural-language task into an executable pipeline plan',
		'keywords': ['plan pipeline', 'workflow', 'sequence capabilities', 'compose steps', 'adaptive pipeline'],
		'example': 't.pipeline_planner(task="Research Agency X and write a summary", max_steps=5)',
	},
	'corporate_strategy': {
		'module': 'capabilities.corporate_strategy',
		'class': 'CorporateStrategyAnalyst',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'analyse',
		'description': 'Corporate strategy analysis in a named framework (SWOT, Porter, VRIO, BCG, Ansoff, Blue Ocean, ...) from the 110-framework catalog',
		'keywords': ['corporate strategy', 'swot', 'porter', 'competitive positioning', 'strategic analysis'],
		'example': 't.corporate_strategy(company_context="...", framework="porter")',
	},
	'lead_discovery': {
		'module': 'capabilities.lead_discovery',
		'class': 'LeadDiscovery',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'discover',
		'description': 'Prospect lead discovery: customer-forces signal extraction with quoted evidence and Tier-3 push-gated ranking',
		'keywords': ['lead generation', 'prospects', 'find customers', 'lead discovery', 'prospecting'],
		'example': 't.lead_discovery(offer_description="SME invoicing software", target_segments=["clinics"], locations=["Kenya"])',
	},
	'market_entry': {
		'module': 'capabilities.market_entry',
		'class': 'MarketEntryAnalyst',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'assess',
		'description': 'Market-entry assessment in a named framework (Ansoff, CAGE, Blue Ocean, coopetition) with scored entry modes',
		'keywords': ['market entry', 'enter market', 'expansion strategy', 'new market', 'go to market'],
		'example': 't.market_entry(target_market="Kenya", company_context="...", framework="cage-distance")',
	},
	'strategic_planning': {
		'module': 'capabilities.strategic_planning',
		'class': 'StrategicPlanner',
		'deps': ['ai_engine'],
		'method': 'plan',
		'description': 'Strategic planning in a named framework (Hoshin Kanri, Balanced Scorecard, 4DX, EOS) with cascaded objectives and KPIs',
		'keywords': ['strategic planning', 'hoshin', 'balanced scorecard', 'objectives', 'kpi cascade'],
		'example': 't.strategic_planning(strategy_context="...", framework="hoshin-kanri", horizon_months=12)',
	},
	'document_generator': {
		'module': 'capabilities.document_generator',
		'class': 'DocumentGenerator',
		'deps': ['ai_engine'],
		'method': 'generate',
		'description': 'Generate DOCX, PDF, PPTX, or XLSX documents from any topic',
		'keywords': ['document', 'report', 'pdf', 'word', 'powerpoint', 'excel', 'write report'],
		'example': 't.document_generator(topic="Q4 Strategy", format="pdf")',
	},
	'diagram_generator': {
		'module': 'capabilities.diagram_generator',
		'class': 'DiagramGenerator',
		'deps': ['ai_engine'],
		'method': 'generate',
		'description': 'Generate Mermaid diagrams: flowcharts, ERDs, sequence diagrams, mind maps',
		'keywords': ['diagram', 'flowchart', 'chart', 'visualize', 'mind map', 'erd'],
		'example': 't.diagram_generator(description="user auth flow", diagram_type="sequence")',
	},
	'daily_brief': {
		'module': 'capabilities.daily_brief',
		'class': 'DailyBrief',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'generate',
		'description': 'Daily news + knowledge digest with action items',
		'keywords': ['brief', 'summary', 'news', 'daily', 'digest', 'morning report'],
		'example': 't.daily_brief(include_sections=["news", "knowledge"])',
	},
	'tender_scout': {
		'module': 'capabilities.tender_scout',
		'class': 'TenderScout',
		'deps': ['search_engine'],
		'method': 'search',
		'description': 'Search African procurement tenders across 15 countries',
		'keywords': ['tender', 'procurement', 'bid', 'government contract', 'RFP', 'RFQ'],
		'example': 't.tender_scout(sector="ICT", countries=["Kenya", "Nigeria"])',
	},
	'contract_renegotiator': {
		'module': 'capabilities.contract_renegotiator',
		'class': 'ContractRenegotiator',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'analyze_contract',
		'description': 'Contract/subscription renegotiation intelligence and email drafting',
		'keywords': ['contract', 'renegotiate', 'subscription', 'cancel', 'discount', 'renewal'],
		'example': 't.contract_renegotiator(contract_text="...", vendor="AWS", category="cloud")',
	},
	'receipt_analyzer': {
		'module': 'capabilities.receipt_analyzer',
		'class': 'ReceiptAnalyzer',
		'deps': [],
		'method': 'analyze',
		'description': 'OCR receipt and invoice images into structured transaction data',
		'keywords': ['receipt', 'invoice', 'OCR', 'scan', 'expense', 'transaction'],
		'example': 't.receipt_analyzer(image_path="/tmp/receipt.jpg")',
	},
	'legal_compliance_officer': {
		'module': 'capabilities.LegalComplianceOfficer',
		'class': 'LegalComplianceOfficer',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'review_contract_for_compliance',
		'description': 'Legal contract review, compliance gap analysis, risk identification',
		'keywords': ['legal', 'contract review', 'compliance', 'risk', 'clause', 'law'],
		'example': 't.legal_compliance_officer(contract_text="...", compliance_standards=["GDPR"])',
	},
	'cybersecurity_guardian': {
		'module': 'capabilities.CybersecurityGuardian',
		'class': 'CybersecurityGuardian',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'perform_vulnerability_scan',
		'description': 'Security vulnerability assessment with NVD CVE lookup',
		'keywords': ['security', 'vulnerability', 'CVE', 'threat', 'pentest', 'cyber'],
		'example': 't.cybersecurity_guardian(system_description="web API", scan_type="quick")',
	},
	'financial_forecasting_analyst': {
		'module': 'capabilities.financial_forecasting_analyst',
		'class': 'FinancialForecastingAnalyst',
		'deps': ['ai_engine', 'db_handler'],
		'method': 'forecast_financial_performance',
		'description': 'Financial data analysis, forecasting, and trend identification',
		'keywords': ['financial', 'forecast', 'revenue', 'budget', 'P&L', 'cash flow'],
		'example': 't.financial_forecasting_analyst(financial_data_table="financials")',
	},
	'market_sales_research': {
		'module': 'capabilities.market_sales_research',
		'class': 'MarketSalesResearch',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'analyze_market_trends',
		'description': 'Market size, growth rates, segments, and sales opportunity analysis',
		'keywords': ['market research', 'market size', 'TAM', 'sales', 'growth', 'segment'],
		'example': 't.market_sales_research(product_category="edtech", region="East Africa")',
	},
	'intellectual_property_strategist': {
		'module': 'capabilities.intellectual_property_strategist',
		'class': 'IntellectualPropertyStrategist',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'conduct_patent_landscape_analysis',
		'description': 'Patent landscape analysis and IP strategy with USPTO data',
		'keywords': ['patent', 'IP', 'intellectual property', 'trademark', 'innovation'],
		'example': 't.intellectual_property_strategist(keywords=["AI inference chips"])',
	},
	'code_writer': {
		'module': 'capabilities.code_writer',
		'class': 'CodeWriter',
		'deps': ['ai_engine'],
		'method': 'write_and_run',
		'description': 'Write, execute, and debug Python code with auto-install',
		'keywords': ['code', 'script', 'python', 'program', 'automate', 'function'],
		'example': 't.code_writer(task_description="parse CSV and plot bar chart", language="python")',
	},

	# ── Sysadmin cluster ──────────────────────────────────────────────────────

	'fleet_health_monitor': {
		'module': 'capabilities.fleet_health_monitor',
		'class': 'FleetHealthMonitor',
		'deps': ['ai_engine'],
		'method': 'check',
		'description': 'Poll all fleet servers for CPU/RAM/disk/load health via SSH',
		'keywords': ['fleet', 'health', 'servers', 'cpu', 'memory', 'disk', 'monitoring'],
		'example': 't.fleet_health_monitor(hosts="all")',
	},
	'security_auditor': {
		'module': 'capabilities.security_auditor',
		'class': 'SecurityAuditor',
		'deps': ['ai_engine'],
		'method': 'audit',
		'description': 'Audit servers for cryptominers, failed SSH, and open port exposure',
		'keywords': ['security', 'audit', 'miner', 'ssh', 'vulnerability', 'harden'],
		'example': 't.security_auditor(hosts="all")',
	},
	'service_status_checker': {
		'module': 'capabilities.service_status_checker',
		'class': 'ServiceStatusChecker',
		'deps': [],
		'method': 'check',
		'description': 'Check systemd service status across the fleet',
		'keywords': ['service', 'systemd', 'status', 'running', 'failed', 'inactive'],
		'example': 't.service_status_checker(service="caddy", hosts="all")',
	},
	'log_analyzer': {
		'module': 'capabilities.log_analyzer',
		'class': 'LogAnalyzer',
		'deps': ['ai_engine'],
		'method': 'analyze',
		'description': 'Tail and AI-analyse logs from remote servers (journald or log files)',
		'keywords': ['logs', 'journal', 'errors', 'tail', 'analyse', 'debug'],
		'example': 't.log_analyzer(host="easf", source="journald:caddy")',
	},
	'service_manager': {
		'module': 'capabilities.service_manager',
		'class': 'ServiceManager',
		'deps': [],
		'method': 'manage',
		'description': 'Start/stop/restart/reload systemd services on remote hosts (dry_run=True by default)',
		'keywords': ['restart', 'start', 'stop', 'service', 'systemctl', 'reload'],
		'example': 't.service_manager(action="restart", service="caddy", host="easf", dry_run=False)',
	},
	'deployment_runner': {
		'module': 'capabilities.deployment_runner',
		'class': 'DeploymentRunner',
		'deps': ['ai_engine'],
		'method': 'deploy',
		'description': 'Deploy to remote server: git pull + deploy script + systemctl reload (dry_run=True)',
		'keywords': ['deploy', 'git', 'pull', 'release', 'rollout', 'update'],
		'example': 't.deployment_runner(host="easf", repo_path="/opt/lindela", dry_run=False)',
	},
	'postgres_operator': {
		'module': 'capabilities.postgres_operator',
		'class': 'PostgresOperator',
		'deps': ['ai_engine'],
		'method': 'operate',
		'description': 'PostgreSQL health, replication lag, dump, and bloat analysis via SSH',
		'keywords': ['postgres', 'database', 'replication', 'dump', 'backup', 'lag', 'bloat'],
		'example': 't.postgres_operator(action="replication_lag", host="db-main")',
	},
	'openbao_operator': {
		'module': 'capabilities.openbao_operator',
		'class': 'OpenBaoOperator',
		'deps': [],
		'method': 'operate',
		'description': 'Inspect OpenBao (Vault) seal status and get guided unseal instructions',
		'keywords': ['vault', 'openbao', 'unseal', 'secrets', 'sealed', 'token'],
		'example': 't.openbao_operator(action="seal_status")',
	},
	'backup_operator': {
		'module': 'capabilities.backup_operator',
		'class': 'BackupOperator',
		'deps': ['ai_engine'],
		'method': 'operate',
		'description': 'Trigger pg_dump, verify integrity, and check backup disk usage',
		'keywords': ['backup', 'dump', 'restore', 'verify', 'pg_dump', 'disaster recovery'],
		'example': 't.backup_operator(action="list_dumps", host="db-main")',
	},
	'firewall_manager': {
		'module': 'capabilities.firewall_manager',
		'class': 'FirewallManager',
		'deps': ['ai_engine'],
		'method': 'manage',
		'description': 'Manage UFW firewall rules and audit open port exposure (dry_run=True)',
		'keywords': ['firewall', 'ufw', 'ports', 'rules', 'allow', 'deny', 'security'],
		'example': 't.firewall_manager(action="audit", host="ml")',
	},
	'incident_analyst': {
		'module': 'capabilities.incident_analyst',
		'class': 'IncidentAnalyst',
		'deps': ['ai_engine'],
		'method': 'analyze',
		'description': 'Gather diagnostics from a failing server and produce root-cause analysis with remediation steps',
		'keywords': ['incident', 'outage', 'debug', 'root cause', 'triage', 'diagnose', 'down'],
		'example': 't.incident_analyst(host="easf", symptom="site returning 502")',
	},
	'linux_admin_assistant': {
		'module': 'capabilities.linux_admin_assistant',
		'class': 'LinuxAdminAssistant',
		'deps': ['ai_engine'],
		'method': 'ask',
		'description': 'Natural-language Linux admin: ask any sysadmin question, get analysis + recommended commands',
		'keywords': ['linux', 'admin', 'sysadmin', 'command', 'help', 'how to', 'server'],
		'example': 't.linux_admin_assistant(question="why is the search server slow?", execute_safe=True)',
	},
	'skills_list': {
		'module': 'capabilities.skill_hub',
		'class': 'SkillHub',
		'deps': [],
		'method': 'list_skills',
		'description': 'List installed markdown skills, optionally filtered by category or keyword',
		'keywords': ['skills', 'list', 'markdown', 'plugins', 'discover', 'catalog'],
		'example': 't.skills_list()',
	},
	'skills_run': {
		'module': 'capabilities.skill_hub',
		'class': 'SkillHub',
		'deps': ['ai_engine'],
		'method': 'run_skill',
		'description': 'Run a markdown skill by name with a user request',
		'keywords': ['skills', 'run', 'execute', 'markdown', 'invoke'],
		'example': 't.skills_run(skill="market-sizing", instruction="TAM for EU consulting")',
	},
	'capability_builder': {
		'module': 'capabilities.capability_builder',
		'class': 'CapabilityBuilder',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'build',
		'description': 'Build a new capability from a description, or find the closest existing analog',
		'keywords': ['build capability', 'create capability', 'new capability', 'capability builder', 'make a capability'],
		'example': 't.capability_builder(description="Score inbound leads against our ICP")',
	},
	'agent_terminal': {
		'module': 'capabilities.agent_terminal',
		'class': 'AgentTerminal',
		'deps': ['ai_engine', 'search_engine'],
		'method': 'spawn_session',
		'description': 'Spawn and drive coding-agent terminal sessions (tmux, worktrees, resume)',
		'keywords': ['agent terminal', 'coding agent session', 'tmux', 'spawn claude', 'run agent'],
		'example': 't.agent_terminal(kind="claude", cwd="~/src/myrepo", worktree=True)',
	},
}

# Augment SkillRegistry with CLI-only capabilities (keywords, examples, CLI-only caps)
try:
	from core.skill_registry import SkillRegistry as _SkillRegistry
	_SkillRegistry.get_instance().augment_cli(_REGISTRY)
except Exception:
	pass  # SkillRegistry is additive; CLI still works without it


# ── Dependency factories ───────────────────────────────────────────────────

def _make_ai_engine(settings, model_name: str | None = None):
	from core.ai_engine import OllamaModel
	return OllamaModel(model_name=model_name)


def _make_search_engine(settings):
	from core.search_engine import DuckDuckGoSearch
	return DuckDuckGoSearch()


def _make_rag_engine(settings):
	from core.rag_engine import RAGEngine
	from core.knowledge_graph_manager import KnowledgeGraphManager
	# RAGEngine's parameters are (weaviate_client, llm_engine, kg_manager).
	# The old call used names that do not exist, so every construction raised
	# TypeError and the factory fell through to the "unavailable" branch.
	try:
		kg = KnowledgeGraphManager.from_settings()
	except Exception:
		kg = None
	return RAGEngine(llm_engine=_make_ai_engine(settings), kg_manager=kg)


def _make_db_handler(settings):
	from core.data_handler import DatabaseHandler
	return DatabaseHandler()


_DEP_FACTORIES = {
	'ai_engine':    lambda s, m=None: _make_ai_engine(s, m),
	'search_engine': lambda s: _make_search_engine(s),
	'rag_engine':   lambda s: _make_rag_engine(s),
	'db_handler':   lambda s: _make_db_handler(s),
}


# ── CapabilityProxy ────────────────────────────────────────────────────────

class CapabilityProxy:
	"""
	Lazy proxy for a single capability. Resolves deps and calls the default
	method when invoked, or can stream output token-by-token.
	"""

	def __init__(self, name: str, platform: 'Thuon'):
		self._name = name
		self._platform = platform

	def __call__(self, *args, **kwargs) -> ThuonResult:
		"""
		Call the capability's default method.
		Accepts either positional Pydantic schema or keyword arguments.
		"""
		# Unwrap a Pydantic schema passed as first positional arg
		if args and hasattr(args[0], 'model_dump'):
			kwargs = {**args[0].model_dump(), **kwargs}

		explain = kwargs.pop('explain', False)
		start = time.time()

		instance, meta = self._platform._instantiate(self._name)
		method = getattr(instance, meta['method'])
		raw = method(**kwargs)

		trace: dict = {}
		if explain:
			trace = {
				'capability':      self._name,
				'method':          meta['method'],
				'elapsed_seconds': round(time.time() - start, 2),
				'deps_resolved':   meta['deps'],
			}

		return ThuonResult(
			raw if isinstance(raw, dict) else {'result': raw},
			capability_name=self._name,
			trace=trace if explain else None,
		)

	def stream(self, *args, **kwargs) -> Iterator[dict]:
		"""
		Stream capability output. Yields progress dicts then the final result.

		  {'type': 'start', 'capability': name}
		  {'type': 'token', 'text': chunk}    ← real LLM tokens if streaming available
		  {'type': 'done',  'result': ThuonResult}
		"""
		if args and hasattr(args[0], 'model_dump'):
			kwargs = {**args[0].model_dump(), **kwargs}

		yield {'type': 'start', 'capability': self._name}

		# Stream via OllamaModel.generate_stream if the capability supports a
		# query/topic/description kwarg we can extract.
		stream_key = next(
			(k for k in ('query', 'topic', 'description', 'instruction', 'task') if k in kwargs),
			None,
		)
		if stream_key:
			ai = self._platform._get_dep('ai_engine')
			if hasattr(ai, 'generate_stream'):
				for token in ai.generate_stream(str(kwargs[stream_key])):
					yield {'type': 'token', 'text': token}

		# Run the full capability for the structured result
		result = self(**kwargs)
		yield {'type': 'done', 'result': result}

	# Allow attribute access on proxy to call non-default methods:
	# t.contract_renegotiator.draft_email(vendor="AWS", current_price=5000)
	def __getattr__(self, method_name: str) -> Any:
		if method_name.startswith('_'):
			raise AttributeError(method_name)

		def _call(**kwargs) -> ThuonResult:
			instance, _ = self._platform._instantiate(self._name)
			method = getattr(instance, method_name)
			raw = method(**kwargs)
			return ThuonResult(
				raw if isinstance(raw, dict) else {'result': raw},
				capability_name=f'{self._name}.{method_name}',
			)
		return _call

	@property
	def info(self) -> dict:
		return _REGISTRY.get(self._name) or self._platform._custom_caps.get(self._name, {})

	@property
	def schema(self):
		from core.schemas import CAPABILITY_SCHEMAS
		return CAPABILITY_SCHEMAS.get(self._name)


# ── Main facade ─────────────────────────────────────────────────────────────

class Thuon:
	"""
	Thuon platform facade — the single entry point.

	Implements all 10 ergonomic improvements:
	  1. Natural language dispatch (do)
	  2. Autowiring DI container (__getattr__ + _instantiate)
	  3. Fluent result objects (ThuonResult)
	  4. Capability registration decorator (@capability)
	  5. Streaming (CapabilityProxy.stream)
	  6. Typed input schemas (CapabilityProxy.schema)
	  7. Pipeline-as-YAML (run_pipeline)
	  8. Hot-reload config (reload_config / model)
	  9. Explain/trace mode (explain=True)
	 10. Self-describing platform (capabilities())
	"""

	def __init__(
		self,
		output_dir: str = '/tmp/thuon',
	):
		self._settings     = get_settings()
		self._output_dir   = output_dir
		self._container: dict[str, Any] = {}
		self._custom_caps: dict[str, dict] = {}
		self._override_model: str | None = None
		os.makedirs(output_dir, exist_ok=True)

	# ── #1 Natural language dispatch ────────────────────────────────────────

	def do(
		self,
		instruction: str,
		explain: bool = False,
		model: str | None = None,
	) -> ThuonResult:
		"""
		Route any natural language instruction to the right capability.

		  t.do("research AI trends in East Africa and produce a PDF report")
		  t.do("search for ICT tenders in Kenya")
		  t.do("generate a flowchart of our deployment pipeline")
		"""
		cap_name, params = self._route(instruction)
		proxy = CapabilityProxy(cap_name, self if model is None else self.model(model))
		return proxy(explain=explain, **params)

	# ── #2 Autowiring DI via __getattr__ ────────────────────────────────────

	def __getattr__(self, name: str) -> CapabilityProxy:
		# Guard: only intercept known capability names
		if name.startswith('_'):
			raise AttributeError(name)
		cap_key = name
		if cap_key in _REGISTRY or cap_key in self.__dict__.get('_custom_caps', {}):
			return CapabilityProxy(cap_key, self)
		raise AttributeError(
			f"Thuon has no capability {name!r}. "
			f"Available: {list(_REGISTRY)}"
		)

	# ── #4 Registration decorator ───────────────────────────────────────────

	def capability(
		self,
		deps: list[str] | None = None,
		name: str | None = None,
		description: str = '',
		keywords: list[str] | None = None,
	):
		"""
		Register a custom function as a Thuon capability.

		  @t.capability(deps=['ai_engine', 'search_engine'], description='...')
		  def my_analyzer(ai_engine, search_engine, sector: str) -> dict:
		      ...

		After registration: t.my_analyzer(sector="fintech")
		"""
		def decorator(fn):
			cap_name = name or fn.__name__

			def _wrapped(**kwargs):
				resolved = {d: self._get_dep(d) for d in (deps or [])}
				return fn(**resolved, **kwargs)

			self._custom_caps[cap_name] = {
				'fn':          _wrapped,
				'deps':        deps or [],
				'description': description,
				'keywords':    keywords or [],
				'method':      '__call__',
			}
			return fn
		return decorator

	# ── #7 Pipeline-as-YAML ─────────────────────────────────────────────────

	def run_pipeline(self, pipeline: str | dict, hooks=None, **params) -> ThuonResult:
		"""
		Run a named pipeline or inline pipeline dict.

		  t.run_pipeline("competitive_report", company="Safaricom", industry="telco")
		  t.run_pipeline("research_brief", topic="AI regulation")
		"""
		from core.pipeline_runner import PipelineRunner
		return PipelineRunner(self, hooks=hooks).run(pipeline, params)

	def run_dynamic(self, task: str, hooks=None, max_steps: int = 10, **params) -> ThuonResult:
		"""
		Compile a natural-language task into a pipeline and run it.

		  t.run_dynamic("research AI regulation in Kenya and produce a brief", topic="AI Act")
		"""
		from core.pipeline_runner import PipelineRunner
		return PipelineRunner(self, hooks=hooks).run_dynamic(task, params, max_steps=max_steps)

	# ── #8 Hot-reload config ─────────────────────────────────────────────────

	def reload_config(self) -> 'Thuon':
		"""Reload config.yaml and flush cached dependencies."""
		# Force settings to re-read from disk
		import core.settings_manager as sm
		# The module keeps its singleton in `_settings`; `_settings_instance`
		# never existed, so this assignment created a new attribute and the
		# reload handed back the same cached SettingsManager.
		sm._settings = None
		self._settings = get_settings()
		self._container.clear()
		return self

	def model(self, model_name: str) -> 'Thuon':
		"""
		Return a Thuon instance that uses a specific model for this call chain.

		  t.model("llama3.3").do("summarize EU AI Act")
		  t.model("qwen3.5:4b").research_assistant(query="...")
		"""
		clone         = object.__new__(type(self))
		clone.__dict__ = {**self.__dict__, '_container': dict(self._container)}
		clone._override_model = model_name
		clone._container.pop('ai_engine', None)   # force re-create with new model
		return clone

	# ── #10 Self-describing ──────────────────────────────────────────────────

	def capabilities(self, task: str | None = None) -> list[dict]:
		"""
		Return a list of all available capabilities.

		  t.capabilities()
		  t.capabilities(task="find government procurement opportunities")
		"""
		all_caps = [
			{
				'name':        k,
				'description': v['description'],
				'keywords':    v.get('keywords', []),
				'deps':        v.get('deps', []),
				'example':     v.get('example', ''),
			}
			for k, v in {**_REGISTRY, **self._custom_caps}.items()
		]

		if task:
			task_lower = task.lower()

			def relevance(cap: dict) -> int:
				score = 0
				for kw in cap['keywords']:
					if kw.lower() in task_lower:
						score += 2
				if any(w in task_lower for w in cap['name'].split('_')):
					score += 1
				return score

			all_caps = sorted(all_caps, key=relevance, reverse=True)

		return all_caps

	# ── Internal: dep resolution ─────────────────────────────────────────────

	def _get_dep(self, dep: str) -> Any:
		if dep not in self._container:
			factory = _DEP_FACTORIES.get(dep)
			if factory is None:
				raise ValueError(f'Unknown dependency: {dep!r}')
			if dep == 'ai_engine' and self._override_model:
				self._container[dep] = factory(self._settings, self._override_model)
			else:
				sig = inspect.signature(factory)
				if len(sig.parameters) == 1:
					self._container[dep] = factory(self._settings)
				else:
					self._container[dep] = factory(self._settings)
		return self._container[dep]

	def _instantiate(self, cap_name: str) -> tuple[Any, dict]:
		"""Import, instantiate, and return (capability_instance, registry_meta)."""
		# Custom capability
		if cap_name in self._custom_caps:
			meta = self._custom_caps[cap_name]
			return meta['fn'], meta

		meta = _REGISTRY.get(cap_name)
		if meta is None:
			from core.skill_registry import SkillRegistry
			m = SkillRegistry.get_instance().get(cap_name)
			if m is not None and m.body:
				from core.skill_runner import SkillRunner
				fake_meta = {
					'module': 'core.skill_runner',
					'class': 'SkillRunner',
					'method': 'run',
					'deps': [],
				}
				return SkillRunner(cap_name, self._get_dep('ai_engine')), fake_meta
			raise ValueError(f'Unknown capability: {cap_name!r}')

		mod  = importlib.import_module(meta['module'])
		cls  = getattr(mod, meta['class'])
		deps = {d: self._get_dep(d) for d in meta['deps']}

		# Try each dep as constructor kwarg; fall back to positional order
		try:
			instance = cls(**deps)
		except TypeError:
			instance = cls(*deps.values())

		return instance, meta

	# ── #1 Routing ───────────────────────────────────────────────────────────

	def _route(self, instruction: str) -> tuple[str, dict]:
		"""
		Route instruction to (capability_name, params) via SkillRouter.

		The registry is a process-wide singleton that `SkillRegistry.reset()`
		clears. The CLI augmentation used to run once at import, so anything that
		reset the singleton afterwards left every CLI instruction falling back to
		`research_assistant`. Re-assert it here: `augment_cli` is additive and
		idempotent, so the call costs a dict walk and cannot clobber web entries.
		"""
		from core.skill_registry import SkillRegistry
		from core.skill_router import SkillRouter
		SkillRegistry.get_instance().augment_cli(_REGISTRY)
		from core.skill_registry import SkillRegistry
		router = SkillRouter(ai_engine=self._get_dep('ai_engine'))
		# The facade can only instantiate _REGISTRY + custom caps; web-only
		# capabilities route via /api/do and MCP, not here.
		allowed = set(_REGISTRY) | set(self._custom_caps)
		return router.route_with_params(instruction, allowed_names=allowed)
