# core/company_kb_guide.py
"""
Guidance for the Company Knowledge Base files, plus website extraction.

KB_GUIDES tells the user (in the Company KB page) what each markdown file
is for, what to put in it, and shows a worked example. The extraction
helpers power the setup wizard's "start from my website" flow.
"""

KB_GUIDES: dict[str, dict] = {
	'profile.md': {
		'title': 'Company Profile',
		'purpose': 'The one-page identity of your company. Proposal and RFP capabilities quote from this file for company overviews, capability statements and compliance answers — accuracy here pays off everywhere.',
		'includes': [
			'Company legal name, tagline and mission statement',
			'Website, HQ location, founding year, team size, legal structure',
			'NAICS / PSC codes and any certifications (8(a), WOSB, ISO, CMMC…)',
			'Diversity / socioeconomic status',
			'Sectors and regions you operate in',
			'A short founding story — why you started, what you are known for',
		],
		'example': (
			'# Acme Federal Solutions\n\n'
			'**Tagline:** Reliable IT delivery for civilian agencies\n'
			'**Mission:** To modernise back-office systems so caseworkers spend time on cases, not data entry.\n\n'
			'- **HQ:** Nairobi, Kenya (founded 2016, 45 staff)\n'
			'- **Legal:** Private limited company\n'
			'- **NAICS:** 541511, 541512 · **Certifications:** ISO 9001, CMMI DEV L3\n'
			'- **Sectors:** Public sector digital services across East Africa\n\n'
			'## Our story\nFounded by two former ministry systems architects…'
		),
	},
	'capabilities.md': {
		'title': 'Capabilities & Service Catalog',
		'purpose': 'What you sell, service by service. RFP section writers and win-strategy builders pull offerings, differentiators and delivery methods from here — vague entries produce vague proposals.',
		'includes': [
			'Each service line: name, one-paragraph description, typical client',
			'Core competencies, platforms, tools and frameworks',
			'Delivery methodology (Agile, DevSecOps, ITIL…) and SLAs you commit to',
			'What makes each service line different from competitors',
			'Example use cases with concrete outcomes',
		],
		'example': (
			'# Capabilities\n\n'
			'## Managed Applications Support\nApplication maintenance and service-desk support for '
			'government case-management systems.\n'
			'- **Stack:** Java/Spring, PostgreSQL, Kubernetes\n'
			'- **SLA:** P1 response < 1 hour, 24×7\n'
			'- **Differentiator:** On-site Nairobi team with security-cleared engineers; '
			'average resolution 30% faster than incumbent benchmarks.\n'
		),
	},
	'personnel.md': {
		'title': 'Key Personnel',
		'purpose': 'The people evaluators actually score. Resumes and project staffing sections are built from these bios — named, specific people with credentials beat organisational claims.',
		'includes': [
			'One subsection per person: full name and title',
			'3–5 sentence professional bio (domain, years, highlights)',
			'Core skills, certifications and clearances',
			'Notable past projects (link them to past_performance.md entries)',
		],
		'example': (
			'### Jane Mwangi — Programme Director\n'
			'Jane has 12 years delivering case-management systems for public agencies, '
			'including the 2022 national benefits rollout (40k users). PMP and ITIL 4 '
			'certified; leads our 18-person delivery team.\n'
		),
	},
	'past_performance.md': {
		'title': 'Past Performance',
		'purpose': 'Your evidence file: real projects with measurable outcomes. Evaluation criteria almost always score this heavily — quantified results (%, time saved, users served) outrank adjectives.',
		'includes': [
			'Per project: client, contract/vehicle, period, approximate value',
			'Scope in 2–3 sentences and key deliverables',
			'Measurable outcomes (numbers, not adjectives)',
			'Technologies and methods used',
			'A reference contact where you have one',
		],
		'example': (
			'## National Benefits Case Platform — Ministry of Labour (2021–2024)\n'
			'- **Value:** KES 180M · **Stack:** Java/Spring, PostgreSQL\n'
			'- **Scope:** Rebuilt case intake and payments for 40,000 beneficiaries.\n'
			'- **Outcomes:** Processing time cut from 11 days to 2; error rate down 63%; '
			'zero P1 incidents in year one.\n'
			'- **Reference:** Director of Social Protection (available on request)\n'
		),
	},
	'pricing.md': {
		'title': 'Pricing & Rate Card',
		'purpose': 'How you price, so proposals stay consistent and margin-safe. Anything marked [TBD] gets flagged instead of invented — better an honest gap than a wrong rate.',
		'includes': [
			'Labour categories with fully-loaded hourly rates or ranges',
			'Overhead, G&A and profit rates; fringe/benefit rate',
			'Escalation method (CPI, fixed %, review cadence)',
			'Pricing strategy narrative (value-based, competitive, cost-plus)',
			'Typical contract types (T&M, fixed fee), volume discounts, pass-through markup',
		],
		'example': (
			'# Rate Card (2026)\n\n'
			'| Category | Rate (KES/hr) |\n|---|---|\n'
			'| Senior Engineer | 8,500 |\n| Engineer | 5,200 |\n| Analyst | 3,400 |\n\n'
			'Fully loaded (includes overhead, G&A, profit). Escalation: CPI-linked, annually. '
			'Volume discount: 5% above KES 50M annual value.\n'
		),
	},
	'win_themes.md': {
		'title': 'Win Themes',
		'purpose': 'Your competitive story, distilled. Proposal writers weave these into executive summaries and ghost strategies — each theme needs proof points or it reads as marketing fluff.',
		'includes': [
			'8–12 themes: a bold headline each',
			'2–3 sentences of elaboration tied to buyer pain',
			'3–5 concrete proof points (metrics, awards, quotes, certifications)',
			'The ghosting angle: the incumbent weakness this theme exposes',
			'Which opportunity types each theme fits best',
		],
		'example': (
			'## **We cut processing time, not corners**\n'
			'Every engagement is instrumented from day one, so outcomes are measured, '
			'not asserted.\n'
			'- 11 days → 2 days average case processing (Ministry of Labour)\n'
			'- 63% fewer payment errors across two national programmes\n'
			'- *Ghosting:* incumbents report activity; we report outcomes.\n'
			'- **Best for:** back-office modernisation bids\n'
		),
	},
	'style_guide.md': {
		'title': 'Proposal Style Guide',
		'purpose': 'How your proposals should sound. The section writer follows this so drafts arrive in your voice instead of generic AI voice — tone, terminology and formatting rules all live here.',
		'includes': [
			'Tone of voice and voice (active/passive) rules',
			'Sentence-length and readability guidance',
			'Forbidden phrases and clichés',
			'Preferred terminology; acronym handling (define on first use)',
			'Number formatting, table/figure conventions, callout boxes',
			'Executive-summary guidelines and length discipline',
		],
		'example': (
			'# Style Guide\n'
			'- **Tone:** direct, confident, evidence-first. Short sentences.\n'
			'- **Voice:** active ("We delivered…", not "was delivered").\n'
			'- **Never say:** "leverage synergies", "in today\'s fast-paced world".\n'
			'- **Numbers:** spell out under ten; % with numerals ("63%").\n'
			'- **Acronyms:** define on first use, then use freely.\n'
		),
	},
	'bid_criteria.md': {
		'title': 'Bid / No-Bid Criteria',
		'purpose': 'Your go/no-go rules. The bid evaluator scores opportunities against this file, so thresholds here directly drive win/loss decisions and learned bid thresholds.',
		'includes': [
			'Must-have criteria (automatic go): qualifications, vehicle eligibility',
			'Automatic no-bid triggers (size floor, missing certs, conflicts, blacklisted clients)',
			'A 0–100 scoring rubric: 6–10 weighted factors',
			'Decision thresholds (e.g. 80+ go · 60–79 review · <60 no-bid)',
			'Sectors/geographies deliberately out of scope',
		],
		'example': (
			'# Bid / No-Bid\n\n'
			'## Automatic no-bid\n'
			'- Contract value below KES 20M\n'
			'- Requires a certification we do not hold (e.g. CMMC L2)\n'
			'- Incumbent is a current framework partner of ours\n\n'
			'## Scoring (0–100)\n'
			'- Mission alignment (20) · Past-performance match (25) · Incumbency (15)\n'
			'- Team availability (15) · Margin (15) · Strategic value (10)\n\n'
			'**80+** go · **60–79** leadership review · **<60** no-bid\n'
		),
	},
	'compliance_boilerplate.md': {
		'title': 'Compliance Boilerplate',
		'purpose': 'Standard representations and compliance text reused across proposals. Keep company-specific facts current here once, instead of re-typing (and contradicting) them in every bid.',
		'includes': [
			'Standard certifications and representations',
			'Registration status (SAM.gov / local registry equivalents)',
			'Insurance types and minimum coverage',
			'Bonding capacity',
			'Equal-opportunity and non-discrimination statements',
			'Data-handling, privacy and cybersecurity compliance statements',
		],
		'example': (
			'# Compliance Boilerplate\n\n'
			'## Insurance\nProfessional indemnity to KES 100M; public liability to KES 50M '
			'per claim. Certificates available on request.\n\n'
			'## Data protection\nWe process personal data in line with the Kenya Data '
			'Protection Act, 2019, under signed DPAs with all clients.\n\n'
			'## Representations\n[INSERT: current registration numbers and expiry dates]\n'
		),
	},
	'products.md': {
		'title': 'Products',
		'purpose': 'Productised offerings (if any) — the things you sell as repeatable products rather than services. Skip the detail if everything is bespoke services; a short page saying so is fine.',
		'includes': [
			'Per product: name, what it does, who it is for',
			'How it is sold (licence, subscription, one-off) and indicative pricing',
			'Support/maintenance terms',
			'How products relate to your services (bundling, whitespace)',
		],
		'example': (
			'# Products\n\n'
			'## CaseFlow\nWorkflow engine for case-management agencies.\n'
			'- **For:** county/national case-processing teams\n'
			'- **Pricing:** per-seat annual licence + implementation\n'
			'- **Support:** 99.5% uptime SLA, Nairobi-based support desk\n'
		),
	},
}


def file_status(content: str) -> str:
	"""Classify KB file content: empty | stub | filled."""
	text = (content or '').strip()
	if len(text) < 10:
		return 'empty'
	if len(text) < 300:
		return 'stub'
	return 'filled'


def fetch_company_pages(url: str, max_pages: int = 3) -> tuple[str, list[str], list[str]]:
	"""Fetch a company site's key pages (home + about/services-style links)."""
	warnings: list[str] = []
	pages: list[str] = []
	texts: list[str] = []
	try:
		from tools.web_fetch import WebFetcher, _validate_url
		from core.settings_manager import get_settings
		allow_private = bool(get_settings().get_setting('tools.web_fetch.allow_private_hosts', False))
		base = _validate_url(str(url or '').strip(), allow_private)
	except Exception as exc:
		return '', [], [f'invalid url: {exc}']
	fetcher = WebFetcher()
	host = base.split('/')[2] if '://' in base else ''
	main = fetcher.fetch(base)
	if main.get('status') != 'success' or not (main.get('text') or '').strip():
		return '', [], [f'could not fetch {base}: {main.get("error") or "empty page"}']
	pages.append(base)
	texts.append(f'# {base}\n{main["text"][:25000]}')
	for link in main.get('links') or []:
		if len(pages) >= max_pages:
			break
		if host and f'://{host}/' not in link:
			continue
		if any(k in link.lower() for k in ('about', 'service', 'product', 'team', 'company', 'capabilit')):
			page = fetcher.fetch(link)
			if page.get('status') == 'success' and (page.get('text') or '').strip():
				pages.append(link)
				texts.append(f'# {link}\n{page["text"][:25000]}')
			else:
				warnings.append(f'skipped {link}: {page.get("error") or "empty"}')
	return '\n\n'.join(texts)[:60000], pages, warnings


_EXTRACT_KEYS = [
	'company_name', 'tagline', 'mission', 'website', 'hq_location', 'founded_year',
	'team_size', 'annual_revenue', 'legal_structure', 'naics_codes', 'certifications',
	'services', 'differentiators', 'target_customers', 'key_personnel',
	'past_performance_projects', 'pricing_notes',
]


def extract_company_fields(text: str, ai_engine) -> tuple[dict, list[str], str]:
	"""LLM-extract structured company fields from fetched website text."""
	from core.capability_support import structured_call

	if not (text or '').strip():
		return {}, ['no website text to extract from'], 'degraded'
	prompt = (
		'Extract structured company information from this website text. '
		'Use only facts present in the text; leave anything absent as an empty string. '
		'Return JSON with keys: ' + ', '.join(_EXTRACT_KEYS) + ' '
		'(services/differentiators/target_customers/key_personnel/past_performance_projects/pricing_notes '
		'as concise strings; certifications as a comma-separated string).\n\n'
		f'{text[:30000]}'
	)
	result = structured_call(ai_engine, prompt, required_keys=[], optional_keys=_EXTRACT_KEYS)
	fields: dict = {}
	for key in _EXTRACT_KEYS:
		value = result.get(key)
		if isinstance(value, list):
			value = ', '.join(str(v) for v in value)
		if isinstance(value, str) and value.strip():
			fields[key] = value.strip()
	return fields, list(result.get('warnings') or []), str(result.get('status') or 'degraded')
