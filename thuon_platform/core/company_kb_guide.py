# core/company_kb_guide.py
"""
Guidance for the Company Knowledge Base files, plus website extraction.

KB_GUIDES tells the user (in the Company KB page) what each markdown file
is for, what to put in it, and shows a worked example. The extraction
helpers power the setup wizard's "start from my website" flow.
"""
import re
import urllib.parse

import requests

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


_BROWSER_HEADERS = {
	'User-Agent': (
		'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
		'(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
	),
	'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
	'Accept-Language': 'en-US,en;q=0.9',
}


def _fetch_direct(url: str) -> tuple[str, list[str]]:
	"""Plain requests fetch with browser headers + soup text extraction."""
	from bs4 import BeautifulSoup

	resp = requests.get(url, timeout=20, headers=_BROWSER_HEADERS)
	resp.raise_for_status()
	soup = BeautifulSoup(resp.text, 'html.parser')
	for tag in soup(['script', 'style', 'noscript']):
		tag.decompose()
	text = soup.get_text(separator=' ', strip=True)
	links = []
	for a in soup.find_all('a', href=True):
		links.append(urllib.parse.urljoin(url, a['href']))
	return text, links


def _fetch_reader(url: str) -> tuple[str, list[str]]:
	"""Reader-proxy fetch (r.jina.ai) — renders JS and passes many bot walls."""
	resp = requests.get(f'https://r.jina.ai/{url}', timeout=30, headers=_BROWSER_HEADERS)
	resp.raise_for_status()
	text = resp.text or ''
	links = [u.rstrip(')') for u in re.findall(r'https?://[^\s"\'()<>]+', text)]
	return text, links


def _fetch_one(url: str, warnings: list[str]) -> tuple[str, list[str]]:
	"""Try primary fetcher, then direct, then reader proxy. (url pre-validated.)"""
	try:
		from tools.web_fetch import WebFetcher
		res = WebFetcher().fetch(url)
		if res.get('status') == 'success' and len((res.get('text') or '').strip()) >= 40:
			return res['text'], list(res.get('links') or [])
		warnings.append(f'{url}: primary fetch failed ({res.get("error") or "empty"}); trying fallbacks')
	except Exception as exc:
		warnings.append(f'{url}: primary fetch error ({exc}); trying fallbacks')
	try:
		text, links = _fetch_direct(url)
		if len(text.strip()) >= 40:
			return text, links
		warnings.append(f'{url}: direct fetch returned little text; trying reader proxy')
	except Exception as exc:
		warnings.append(f'{url}: direct fetch failed ({exc}); trying reader proxy')
	try:
		text, links = _fetch_reader(url)
		if len(text.strip()) >= 40:
			return text, links
		warnings.append(f'{url}: reader proxy returned little text')
	except Exception as exc:
		warnings.append(f'{url}: reader proxy failed ({exc})')
	return '', []


def fetch_company_pages(url: str, max_pages: int = 3) -> tuple[str, list[str], list[str]]:
	"""Fetch a company site's key pages (home + about/services-style links).

	Strategies per page: WebFetcher (trafilatura) → direct browser-header
	fetch → reader proxy (JS-rendering, bot-wall friendly). SSRF validation
	runs on the target URL before every strategy.
	"""
	warnings: list[str] = []
	pages: list[str] = []
	texts: list[str] = []
	try:
		from tools.web_fetch import _validate_url
		from core.settings_manager import get_settings
		allow_private = bool(get_settings().get_setting('tools.web_fetch.allow_private_hosts', False))
		base = _validate_url(str(url or '').strip(), allow_private)
	except Exception as exc:
		return '', [], [f'invalid url: {exc}']
	host = urllib.parse.urlsplit(base).netloc
	main_text, main_links = _fetch_one(base, warnings)
	if not main_text:
		# Scheme/www variants before giving up
		alt = None
		if base.startswith('https://') and not base.startswith('https://www.'):
			alt = 'https://www.' + base[len('https://'):]
		elif base.startswith('https://www.'):
			alt = 'https://' + base[len('https://www.'):]
		if alt:
			try:
				from tools.web_fetch import _validate_url as _v
				alt = _v(alt, allow_private)
				main_text, main_links = _fetch_one(alt, warnings)
				if main_text:
					base = alt
			except Exception:
				pass
	if not main_text:
		return '', [], warnings + [f'could not fetch {base} by any method']
	pages.append(base)
	texts.append(f'# {base}\n{main_text[:25000]}')

	candidates: list[str] = []
	for link in main_links:
		if len(pages) + len(candidates) >= max_pages:
			break
		if host and urllib.parse.urlsplit(link).netloc != host:
			continue
		if any(k in link.lower() for k in ('about', 'service', 'product', 'team', 'company', 'capabilit')) and link not in candidates:
			candidates.append(link)
	if len(candidates) < max_pages - 1 and len(main_text) < 6000:
		origin = f'{urllib.parse.urlsplit(base).scheme}://{host}'
		for guess in ('/about', '/services', '/products', '/company'):
			if len(candidates) >= max_pages - 1:
				break
			u = origin + guess
			if u not in candidates and u != base:
				candidates.append(u)
	for link in candidates:
		if len(pages) >= max_pages:
			break
		text, _links = _fetch_one(link, warnings)
		if text:
			pages.append(link)
			texts.append(f'# {link}\n{text[:25000]}')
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
