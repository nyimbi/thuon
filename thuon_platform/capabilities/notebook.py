# capabilities/notebook.py
"""NotebookLM-style grounded capabilities over the Thuon KB.

A "notebook" here is a named source collection = a source-path substring
(imports/<label>/, bookmarks/, icloud-notes, ...). Chat answers are
grounded in hybrid-retrieved chunks with numbered citations; reports,
flashcards, quizzes, mind maps and audio overviews are generated from
the same retrieval and saved back as KB notes (searchable sources).
LLM generation when an engine is configured, extractive fallbacks
otherwise. See docs/plans/notebooklm-duplication.md.
"""

import csv
import json
import re
import time
from pathlib import Path

import numpy as np

from core.capability_support import clamp, require_text, text_engine

_REPORT_INSTRUCTIONS = {
	'briefing': 'a briefing document: executive summary, key facts with evidence, open questions',
	'study_guide': 'a study guide: learning objectives, key concepts explained simply, review questions',
	'faq': 'a FAQ: likely questions about the material with grounded answers',
	'timeline': 'a timeline: events and developments in chronological order with dates where given',
	'toc': 'a table-of-contents style outline: main sections and subsections with one-line descriptions',
	'custom': 'a structured report following the user instructions',
}
_AUDIO_FORMATS = {
	'deep_dive': 'a lively two-host deep-dive conversation unpacking and connecting the key topics',
	'brief': 'a concise single-narrator overview of the key takeaways (under two minutes spoken)',
	'critique': 'a two-host constructive critique: strengths, weaknesses, and evidence for each',
	'debate': 'a formal back-and-forth debate presenting multiple perspectives fairly',
}
_VOICES = {'A': 'en-US-AriaNeural', 'B': 'en-US-GuyNeural'}
_VOICES_ALT = {'A': 'en-US-JennyNeural', 'B': 'en-GB-RyanNeural'}


def _loads_json(text: str):
	raw = str(text or '').strip()
	try:
		return json.loads(raw)
	except Exception:
		pass
	for pattern in (r'\[.*\]', r'\{.*\}'):
		m = re.search(pattern, raw, re.S)
		if m:
			try:
				return json.loads(m.group(0))
			except Exception:
				continue
	return None


def _normalize_speaker(raw: object, idx: int) -> str:
	# Normalize free-form speaker labels ("Host 1", "HOST B", "Narrator")
	# to A/B by whole-token markers only ("BOB" is not host B, a label
	# merely ending in B is not either); else alternate by position.
	tokens = re.findall(r'[A-Z0-9]+', str(raw or '').upper())
	if 'B' in tokens or '2' in tokens or 'SECOND' in tokens:
		return 'B'
	if 'A' in tokens or '1' in tokens or 'FIRST' in tokens:
		return 'A'
	return 'AB'[idx % 2]


class NotebookCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	# -- retrieval helpers -------------------------------------------------

	def _retrieve(self, topic: str, collection: str = '', limit: int = 12, sources: str = '') -> list[dict]:
		# Explicit selection (specific documents / a searched set): chunks
		# whose source contains any of the comma-separated substrings.
		# With a topic, selection chunks are ranked by topic-term overlap.
		selected_needles = [s.strip().lower() for s in str(sources or '').split(',') if s.strip()]
		if selected_needles:
			from core.company_profile import get_company_profile

			chunks = [c for c in get_company_profile()._kb.all_chunks()
					  if any(n in str(c.get('source') or '').lower() for n in selected_needles)]
			terms = [t for t in re.findall(r'[a-z0-9]+', str(topic or '').lower()) if len(t) > 2]
			if terms:
				def _overlap(c: dict) -> int:
					text = str(c.get('text') or '').lower()
					return sum(1 for t in set(terms) if t in text)

				chunks = sorted(chunks, key=lambda c: -_overlap(c))
			return [{'text': str(c.get('text') or ''), 'source': str(c.get('source') or ''),
					 'score': 0.0, 'sources': ['kb']} for c in chunks[:limit]]
		from capabilities.kb_query import KbQueryCap

		query = str(topic or '').strip()
		results: list[dict] = []
		if query:
			hits = KbQueryCap().search(query=query, source=str(collection or ''), limit=limit, mode='hybrid')
			results = hits.get('results') or []
		if not results and not query:
			# No query to ground against: fall back to the collection's own
			# chunks (or KB head). With a query, zero hits stays zero —
			# arbitrary chunks must never masquerade as relevant sources.
			from core.company_profile import get_company_profile

			needle = str(collection or '').lower()
			chunks = get_company_profile()._kb.all_chunks()
			picked = [c for c in chunks if needle in str(c.get('source') or '').lower()] if needle else chunks
			results = [{'text': str(c.get('text') or ''), 'source': str(c.get('source') or ''),
						'score': 0.0, 'sources': ['kb']} for c in picked[:limit]]
		return results

	def _context(self, results: list[dict], per_chunk: int = 700) -> str:
		blocks = []
		for n, r in enumerate(results, 1):
			blocks.append(f"[{n}] ({r.get('source')})\n{str(r.get('text') or '')[:per_chunk]}")
		return '\n\n'.join(blocks)

	def _citations(self, results: list[dict]) -> list[dict]:
		out: list[dict] = []
		for i, r in enumerate(results):
			entry: dict = {'n': i + 1, 'source': r.get('source'), 'excerpt': str(r.get('text') or '')[:300]}
			if r.get('chunk_id'):
				entry['chunk_id'] = r.get('chunk_id')
			if r.get('start_line') is not None:
				entry['start_line'] = r.get('start_line')
				entry['end_line'] = r.get('end_line')
			out.append(entry)
		return out

	def _llm(self, prompt: str) -> str | None:
		if self.ai_engine is None:
			self._last_llm_error = 'not configured'
			return None
		try:
			out = str(text_engine(self.ai_engine).generate_text(prompt) or '')
			self._last_llm_error = ''
			return out
		except Exception as exc:
			# Surface, don't swallow: timeouts/auth/quota must be visible
			# as themselves, not disguised as "no model configured".
			import logging

			self._last_llm_error = f'{type(exc).__name__}: {str(exc)[:300]}'
			logging.getLogger('thuon.notebook').warning('LLM call failed: %s', self._last_llm_error)
			return None

	def _save_note(self, label: str, title: str, body: str) -> dict:
		from core.company_profile import get_company_profile

		slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(title or 'note').lower()).strip('-')[:48] or 'note'
		rel = f'notes/{time.strftime("%Y%m%d-%H%M%S")}-{slug}.md'
		return get_company_profile().ingest_document(rel, f'# {title}\n\n{body}\n')

	# -- chat / guides / reports ------------------------------------------

	def chat(self, question: str = '', collection: str = '', style: str = 'default',
			 save_note: str = 'false', sources: str = '', history: str = '') -> dict:
		require_text(question=question)
		results = self._retrieve(str(question), str(collection or ''), limit=8, sources=str(sources or ''))
		if not results:
			return {'status': 'success',
					'answer': 'No matching sources were found in the knowledge base for this question.',
					'citations': [], 'sources_used': 0, 'saved_note': None,
					'quote_checks': [], 'quotes_verified': 0, 'invalid_citation_refs': []}
		citations = self._citations(results)
		style_key = str(style or 'default').strip().lower()
		style_line = ''
		if style_key == 'learning_guide':
			style_line = 'Teach step by step like a learning guide: define terms, sequence ideas, end with a check-your-understanding question.'
		elif style_key not in ('', 'default'):
			style_line = f'Follow this style: {style}'
		history_block = ''
		if str(history or '').strip():
			history_block = f'Prior conversation (for context only; answer from the sources):\n{str(history)[:4000]}\n\n'
		prompt = (
			'Answer using ONLY the sources below. Cite supporting claims with bracket numbers like [1]. '
			'If the sources do not contain the answer, say so plainly.\n'
			+ (style_line + '\n' if style_line else '')
			+ history_block
			+ f'\nSources:\n{self._context(results)}\n\nQuestion: {question}'
		)
		answer = self._llm(prompt)
		llm_error = str(getattr(self, '_last_llm_error', '') or '')
		if not answer:
			excerpts = '\n\n'.join(f"[{i + 1}] {str(r.get('text') or '')[:300]}" for i, r in enumerate(results[:3]))
			reason = f'language model unavailable ({llm_error})' if llm_error and llm_error != 'not configured' else 'no language model is configured'
			answer = (f'No language model is available ({reason}), so here are the most relevant source excerpts:\n\n' + excerpts) if excerpts else 'No matching sources were found.'
		quote_checks = self._verify_quotes(answer, results)
		refs = {int(m) for m in re.findall(r'\[(\d+)\]', str(answer or ''))}
		invalid_refs = sorted(r for r in refs if r < 1 or r > len(results))
		# Strip invalid [n] markers from the delivered answer (they would
		# point at sources that do not exist in this reply's citation set).
		if invalid_refs:
			answer = re.sub(r'\[(\d+)\]', lambda m: m.group(0) if 1 <= int(m.group(1)) <= len(results) else '', str(answer))
		valid_refs = {r for r in refs if 1 <= r <= len(results)}
		for c in citations:
			c['referenced'] = c['n'] in refs
		# Prune unreferenced citations from the reply: when the answer cites
		# nothing (refusal or pure synthesis), presenting retrieved-but-unused
		# sources as citations would overstate grounding.
		grounded = bool(valid_refs) or any(q['verified'] for q in quote_checks)
		if refs:
			citations = [c for c in citations if c['referenced']]
		elif not grounded:
			citations = []
		saved = None
		if str(save_note or 'false').strip().lower() in ('true', '1', 'yes'):
			body = f'Q: {question}\n\nA: {answer}\n\n## Citations\n' + '\n'.join(
				f"[{c['n']}] {c['source']}" for c in citations)
			body += (f"\n\nQuotes verified: {sum(1 for q in quote_checks if q['verified'])}"
					 f"/{len(quote_checks)}")
			saved = self._save_note('chat', 'Notebook chat', body)
		return {'status': 'success', 'answer': answer, 'citations': citations,
				'sources_used': len(citations), 'retrieved': len(results), 'grounded': grounded,
				'llm_error': llm_error or None, 'saved_note': saved,
				'quote_checks': quote_checks,
				'quotes_verified': sum(1 for q in quote_checks if q['verified']),
				'invalid_citation_refs': invalid_refs}

	def _verify_quotes(self, answer: str, results: list[dict]) -> list[dict]:
		"""Presence-check quoted spans in the answer against retrieved chunks
		(Bowerbird-style): normalized substring match per chunk; ellipsis
		quotes verify when each substantial piece is present nearby in the
		same chunk. Presence only — not entailment."""
		def norm(s: str) -> str:
			return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 ]', ' ', str(s or '').lower())).strip()

		chunks = [(str(r.get('source') or ''), norm(r.get('text') or '')) for r in results]
		quotes: list[str] = []
		for m in re.finditer(r'"([^"]{12,})"|“([^”]{12,})”', str(answer or '')):
			quotes.append(m.group(1) or m.group(2) or '')
		checks: list[dict] = []
		for quote in quotes:
			pieces = [p.strip() for p in re.split(r'…|\.\.\.', quote) if len(norm(p)) >= 15]
			if not pieces:
				pieces = [quote]
			verified, found_in = False, ''
			for source, haystack in chunks:
				positions = []
				for piece in pieces:
					needle = norm(piece)
					pos = haystack.find(needle) if needle else -1
					if pos < 0:
						break
					positions.append(pos)
				else:
					if positions and max(positions) - min(positions) <= 600:
						verified, found_in = True, source
						break
			checks.append({'quote': quote[:120], 'verified': verified, 'found_in': found_in})
		return checks

	def source_guide(self, source: str = '') -> dict:
		require_text(source=source)
		from core.company_profile import get_company_profile

		profile = get_company_profile()
		chunks = [c for c in profile._kb.all_chunks() if str(source) in str(c.get('source') or '')]
		if not chunks:
			return {'status': 'error', 'error': f'no KB chunks match source: {source}'}
		text = '\n\n'.join(str(c.get('text') or '') for c in chunks)[:8000]
		prompt = ('Summarize this source. Reply ONLY JSON: {"summary":"...","key_topics":["..."],'
				  '"suggested_questions":["..."]}\n\n' + text)
		parsed = _loads_json(self._llm(prompt) or '')
		if isinstance(parsed, dict) and parsed.get('summary'):
			return {'status': 'success', 'source': str(source), 'chunks': len(chunks),
					'summary': str(parsed.get('summary'))[:2000],
					'key_topics': [str(x) for x in (parsed.get('key_topics') or [])][:10],
					'suggested_questions': [str(x) for x in (parsed.get('suggested_questions') or [])][:5],
					'grounded': True}
		words = re.findall(r'[A-Z][a-z]{2,}', text)
		freq: dict[str, int] = {}
		for w in words:
			freq[w] = freq.get(w, 0) + 1
		topics = [w for w, _ in sorted(freq.items(), key=lambda kv: -kv[1])[:6]]
		return {'status': 'success', 'source': str(source), 'chunks': len(chunks),
				'summary': text[:600].replace('\n', ' '), 'key_topics': topics,
				'suggested_questions': [], 'grounded': False}

	def report(self, kind: str = 'briefing', topic: str = '', collection: str = '',
			   custom_instructions: str = '', sources: str = '') -> dict:
		kind_key = str(kind or 'briefing').strip().lower().replace(' ', '_')
		instruction = _REPORT_INSTRUCTIONS.get(kind_key, _REPORT_INSTRUCTIONS['custom'])
		results = self._retrieve(str(topic or collection or 'overview'), str(collection or ''), limit=12,
								 sources=str(sources or ''))
		if not results:
			return {'status': 'error', 'error': 'no matching sources found for this report'}
		prompt = (f'Write {instruction}. Use only the sources below and cite claims as [n].\n'
				  + (f'Additional instructions: {custom_instructions}\n' if custom_instructions else '')
				  + f'\nSources:\n{self._context(results, per_chunk=600)}')
		body = self._llm(prompt)
		grounded = bool(body)
		if not body:
			sections = '\n\n'.join(f"## {r.get('source')}\n\n{str(r.get('text') or '')[:600]}" for r in results[:6])
			body = f'# {kind_key.title()} report\n\n(Extractive fallback — no language model configured.)\n\n{sections}'
		title = f'{kind_key} report: {topic or collection or "knowledge base"}'
		saved = self._save_note('report', title, body)
		from core.bundle import writable_data_dir

		out_dir = writable_data_dir() / 'exports' / 'notebook'
		out_dir.mkdir(parents=True, exist_ok=True)
		path = out_dir / f'{kind_key}-{time.strftime("%Y%m%d-%H%M%S")}.md'
		path.write_text(f'# {title}\n\n{body}\n', encoding='utf-8')
		return {'status': 'success', 'kind': kind_key, 'grounded': grounded,
				'report_path': str(path), 'saved_note': saved,
				'citations': self._citations(results), 'preview': body[:600]}

	# -- study aids --------------------------------------------------------

	def _sentences(self, results: list[dict]) -> list[str]:
		out: list[str] = []
		for r in results:
			for sent in re.split(r'(?<=[.!?])\s+', str(r.get('text') or '')):
				sent = sent.strip()
				if len(sent) >= 40:
					out.append(sent)
		return out

	def flashcards(self, topic: str = '', count: int = 10, difficulty: str = 'medium',
				   collection: str = '') -> dict:
		require_text(topic=topic)
		results = self._retrieve(str(topic), str(collection or ''), limit=12)
		if not results:
			return {'status': 'error', 'error': 'no matching sources found for this topic'}
		prompt = (f'Create {int(clamp(count, 1, 50, default=10))} flashcards ({difficulty}) as ONLY a JSON array '
				  '[{"front":"...","back":"..."}] from these sources:\n\n' + self._context(results))
		parsed = _loads_json(self._llm(prompt) or '')
		cards: list[dict] = []
		if isinstance(parsed, list):
			cards = [{'front': str(c.get('front') or ''), 'back': str(c.get('back') or '')}
					 for c in parsed if isinstance(c, dict) and c.get('front')]
		if not cards:  # cloze fallback: blank the longest word in each sentence
			for sent in self._sentences(results):
				words = re.findall(r"[A-Za-z]{6,}", sent)
				if not words:
					continue
				word = str(max(words, key=len))
				front = re.sub(re.escape(word), '_____', sent, count=1)
				cards.append({'front': f'Fill in the blank: {front}', 'back': word})
				if len(cards) >= int(clamp(count, 1, 50, default=10)):
					break
		body = '\n\n'.join(f"## Card {i + 1}\n\n**Front:** {c['front']}\n\n**Back:** {c['back']}"
							 for i, c in enumerate(cards))
		saved = self._save_note('flashcards', f'Flashcards: {topic}', body)
		from core.bundle import writable_data_dir

		out_dir = writable_data_dir() / 'exports' / 'notebook'
		out_dir.mkdir(parents=True, exist_ok=True)
		csv_path = out_dir / f'flashcards-{time.strftime("%Y%m%d-%H%M%S")}.csv'
		with csv_path.open('w', newline='', encoding='utf-8') as fh:
			writer = csv.writer(fh)
			writer.writerow(['front', 'back'])
			for c in cards:
				writer.writerow([c['front'], c['back']])
		return {'status': 'success', 'cards': cards, 'count': len(cards),
				'csv_path': str(csv_path), 'saved_note': saved}

	def quiz(self, topic: str = '', count: int = 5, difficulty: str = 'medium',
			 collection: str = '') -> dict:
		require_text(topic=topic)
		results = self._retrieve(str(topic), str(collection or ''), limit=12)
		if not results:
			return {'status': 'error', 'error': 'no matching sources found for this topic'}
		prompt = (f'Create {int(clamp(count, 1, 20, default=5))} multiple-choice questions ({difficulty}) as ONLY a JSON array '
				  '[{"question":"...","options":["...","...","...","..."],"answer_index":0,"explanation":"..."}] '
				  'from these sources:\n\n' + self._context(results))
		parsed = _loads_json(self._llm(prompt) or '')
		questions: list[dict] = []
		if isinstance(parsed, list):
			for q in parsed:
				if isinstance(q, dict) and q.get('question') and isinstance(q.get('options'), list) and len(q['options']) >= 2:
					options = [str(o) for o in q['options']][:4]
					try:
						idx = int(q.get('answer_index') or 0)
					except (TypeError, ValueError):
						continue
					if not (0 <= idx < len(options)):
						continue  # out-of-range answer keys are broken questions, drop them
					questions.append({'question': str(q['question']),
									  'options': options,
									  'answer_index': idx,
									  'explanation': str(q.get('explanation') or '')})
		if not questions:  # cloze fallback with vocabulary distractors
			vocab: list[str] = []
			for sent in self._sentences(results):
				vocab.extend(re.findall(r'[A-Za-z]{6,}', sent))
			vocab = sorted(set(vocab))
			for sent in self._sentences(results):
				words = re.findall(r'[A-Za-z]{6,}', sent)
				if not words or len(vocab) < 4:
					continue
				word = str(max(words, key=len))
				distractors = [w for w in vocab if w != word][:3]
				options = distractors + [word]
				idx = (hash(sent) % 4)
				options.insert(idx, options.pop())
				questions.append({'question': 'Fill in the blank: ' + re.sub(re.escape(word), '_____', sent, count=1),
								  'options': options, 'answer_index': idx,
								  'explanation': f'The missing word is "{word}".'})
				if len(questions) >= int(clamp(count, 1, 20, default=5)):
					break
		body = '\n\n'.join(
			f"## Question {i + 1}\n\n{q['question']}\n" + '\n'.join(
				f"{chr(65 + j)}. {o}" for j, o in enumerate(q['options']))
			+ f"\n\n**Answer:** {chr(65 + q['answer_index'])}. {q['explanation']}"
			for i, q in enumerate(questions))
		saved = self._save_note('quiz', f'Quiz: {topic}', body)
		return {'status': 'success', 'questions': questions, 'count': len(questions), 'saved_note': saved}

	def mindmap(self, topic: str = '', collection: str = '') -> dict:
		require_text(topic=topic)
		results = self._retrieve(str(topic), str(collection or ''), limit=14)
		if not results:
			return {'status': 'error', 'error': 'no matching sources found for this topic'}
		prompt = ('Build a mind map as ONLY JSON: {"title":"...","children":[{"title":"...",'
				  '"children":[{"title":"..."}]}]} (max depth 3) from these sources:\n\n'
				  + self._context(results, per_chunk=500))
		parsed = _loads_json(self._llm(prompt) or '')
		if isinstance(parsed, dict) and parsed.get('title'):
			tree = parsed
		else:  # fallback: topic -> documents -> frequent terms
			by_source: dict[str, list[str]] = {}
			for r in results:
				by_source.setdefault(str(r.get('source') or 'source'), []).append(str(r.get('text') or ''))
			children = []
			for src, texts in list(by_source.items())[:8]:
				words = re.findall(r'[A-Za-z]{5,}', ' '.join(texts).lower())
				freq: dict[str, int] = {}
				for w in words:
					if w not in ('the', 'and', 'this', 'that', 'with', 'from'):
						freq[w] = freq.get(w, 0) + 1
				terms = [w for w, _ in sorted(freq.items(), key=lambda kv: -kv[1])[:3]]
				children.append({'title': src, 'children': [{'title': t} for t in terms]})
			tree = {'title': str(topic), 'children': children}

		def _outline(node: dict, depth: int = 0) -> list[str]:
			lines = ['  ' * depth + f"- {node.get('title', '')}"]
			for child in node.get('children') or []:
				if isinstance(child, dict):
					lines.extend(_outline(child, depth + 1))
			return lines

		body = '\n'.join(_outline(tree))
		saved = self._save_note('mindmap', f'Mind map: {topic}', body)
		from core.bundle import writable_data_dir

		out_dir = writable_data_dir() / 'exports' / 'notebook'
		out_dir.mkdir(parents=True, exist_ok=True)
		path = out_dir / f'mindmap-{time.strftime("%Y%m%d-%H%M%S")}.json'
		path.write_text(json.dumps(tree, indent=2), encoding='utf-8')
		return {'status': 'success', 'mindmap': tree, 'json_path': str(path), 'saved_note': saved}

	# -- audio overview ----------------------------------------------------

	def audio_overview(self, topic: str = '', format: str = 'deep_dive', collection: str = '',
					   sources: str = '', length: str = 'default', target_minutes: str = '',
					   research: str = 'false') -> dict:
		"""Podcast from a topic search, a collection, or an explicit document
		selection (sources = comma-separated source-path substrings, e.g. a
		kb_query searched set). Topic may be empty when sources are given.

		length: short|default|long word-budget scaling, or target_minutes
		(explicit minutes, ~150 spoken words/min) to size the episode.
		research=true first gathers fresh web sources on the topic (SOTA
		context beyond the KB) and folds them into the script context.
		"""
		if not str(topic or '').strip() and not str(sources or '').strip():
			require_text(topic=topic)
		fmt = str(format or 'deep_dive').strip().lower().replace(' ', '_').replace('-', '_')
		if fmt not in _AUDIO_FORMATS:
			fmt = 'deep_dive'
		budget = self._length_budget(fmt, length, target_minutes)
		results = self._retrieve(str(topic), str(collection or ''), limit=10, sources=str(sources or ''))
		web_sources: list[str] = []
		research_error = ''
		if str(research or 'false').strip().lower() in ('true', '1', 'yes') and str(topic or '').strip():
			web_results, web_sources, research_error = self._web_research(str(topic), limit=3)
			results = results + web_results
		if not results:
			return {'status': 'error', 'error': 'no matching sources found for this podcast topic/selection',
					'research_error': research_error or None}
		script = self._script(fmt, results, str(topic), word_budget=budget)
		if not script:
			return {'status': 'error', 'error': 'could not build an overview script from the sources'}
		# Script-first artifact: persist the structured script BEFORE any
		# synthesis, so it exists (and can be edited/re-rendered) even if
		# TTS fails partway. Runtime estimated at ~150 spoken words/min.
		from core.bundle import writable_data_dir

		script_stamp = time.strftime('%Y%m%d-%H%M%S')
		script_dir = writable_data_dir() / 'exports' / 'notebook'
		script_dir.mkdir(parents=True, exist_ok=True)
		script_path = script_dir / f'podcast-script-{script_stamp}.md'
		script_lines_md: list[str] = [
			f'# Podcast script — {topic or sources or "selection"}', '',
			f'Format: {fmt} · Estimated runtime: {round(sum(len(l["text"].split()) for l in script) / 2.5)}s · Lines: {len(script)}', '']
		current_segment = None
		for entry in script:
			if entry.get('segment') != current_segment:
				current_segment = entry.get('segment') or 'body'
				script_lines_md += [f"## {current_segment.title()}", '']
			est = round(len(str(entry['text']).split()) / 2.5, 1)
			script_lines_md.append(f"**{entry['speaker']}:** {entry['text']}  _(~{est}s)_")
			script_lines_md.append('')
		script_path.write_text('\n'.join(script_lines_md), encoding='utf-8')
		estimated_runtime = round(sum(len(l['text'].split()) for l in script) / 2.5)
		# Split over-long lines at sentence boundaries (TTS engines cap
		# input length; a truncated line would silently lose its ending).
		expanded: list[dict] = []
		for entry in script:
			text = str(entry.get('text') or '')
			if len(text) <= 800:
				expanded.append(entry)
				continue
			buf = ''
			for sent in re.split(r'(?<=[.!?])\s+', text):
				if buf and len(buf) + len(sent) + 1 > 800:
					expanded.append({'segment': entry.get('segment', 'body'), 'speaker': entry['speaker'], 'text': buf})
					buf = sent
				else:
					buf = (buf + ' ' + sent).strip()
			if buf:
				expanded.append({'segment': entry.get('segment', 'body'), 'speaker': entry['speaker'], 'text': buf})
		script = expanded
		from core.tts import synthesize

		import soundfile as sf

		segments: list = []
		sr = None
		voices_used: list[str] = []
		for line in script:
			voice = '' if fmt == 'brief' else _VOICES.get(line['speaker'], '')
			# Fallback chain: speaker voice -> alternate distinct voice ->
			# engine default. Never silently collapse both hosts to the
			# default voice without recording it (that reads as one voice).
			alt = _VOICES_ALT.get(line['speaker'], '') if fmt != 'brief' else ''
			out = None
			used_voice = ''
			# Dedupe attempts (brief format: voice == alt == '' must not
			# retry the identical empty voice three times per line).
			for attempt_voice in dict.fromkeys((voice, alt, '')):
				out = synthesize(line['text'], voice=attempt_voice)
				if out.get('status') == 'success':
					used_voice = attempt_voice or '(engine default)'
					break
			voices_used.append(used_voice)
			if not out or out.get('status') != 'success':
				return {'status': 'error', 'error': f"TTS failed for line: {out.get('error') if out else 'unknown'}"}
			data, this_sr = sf.read(out['path'], dtype='float32')
			if data.ndim > 1:
				data = data[:, 0]
			if sr is None:
				sr = int(this_sr)
			elif int(this_sr) != sr:
				from core.narration_edit import resample

				data = resample(data.astype('float32'), int(this_sr), sr)
			segments.append(data.astype('float32'))
			segments.append(np.zeros(int(0.25 * sr), dtype='float32'))
			Path(out['path']).unlink(missing_ok=True)
		assert sr is not None  # set from the first synthesized line above
		audio = np.concatenate(segments) if segments else np.zeros(0, dtype=np.float32)
		peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
		if peak > 0:
			audio = audio * np.float32(10 ** (-3.5 / 20) / peak)
		from core.bundle import writable_data_dir
		from core.narration_edit import write_mp3, write_wav

		out_dir = writable_data_dir() / 'exports' / 'notebook'
		out_dir.mkdir(parents=True, exist_ok=True)
		stamp = time.strftime('%Y%m%d-%H%M%S')
		wav_path = out_dir / f'audio-overview-{stamp}.wav'
		mp3_path = out_dir / f'audio-overview-{stamp}.mp3'
		write_wav(wav_path, audio, sr)
		write_mp3(mp3_path, audio, sr)
		script_md = '\n\n'.join(f"**{l['speaker']}:** {l['text']}" for l in script)
		saved = self._save_note('audio-overview', f"Audio overview: {topic or sources or 'selection'}", script_md)
		return {'status': 'success', 'format': fmt, 'audio_mp3': str(mp3_path),
				'audio_wav': str(wav_path), 'duration_s': round(len(audio) / sr, 1) if sr else 0,
				'lines': len(script), 'script_preview': [l['text'][:120] for l in script[:4]],
				'voices_used': voices_used, 'distinct_voices': len(set(voices_used)),
				'length': str(length or 'default'), 'word_budget': budget, 'web_sources': web_sources,
				'research_error': research_error,
				'script_path': str(script_path), 'estimated_runtime_s': estimated_runtime,
				'segments': list(dict.fromkeys(str(l.get('segment') or 'body') for l in script)),
				'saved_note': saved}

	# Length presets in spoken words (~150 wpm): long deep-dive/critique/
	# debate episodes target ~30 minutes; brief stays brief by definition.
	_LENGTH_PRESETS = {
		'deep_dive': {'short': 600, 'default': 1200, 'long': 4500},
		'critique': {'short': 600, 'default': 1200, 'long': 4500},
		'debate': {'short': 600, 'default': 1200, 'long': 4500},
		'brief': {'short': 150, 'default': 260, 'long': 450},
	}

	def _length_budget(self, fmt: str, length: str = '', target_minutes: str = '') -> int:
		"""Word budget for an episode: explicit minutes win (~150 wpm,
		clamped 150..6000 words), else the per-format length preset
		(short/default/long; long = ~30 min for full formats)."""
		if str(target_minutes or '').strip():
			try:
				return max(150, min(6000, int(float(target_minutes) * 150)))
			except (TypeError, ValueError):
				pass
		presets = self._LENGTH_PRESETS.get(fmt, self._LENGTH_PRESETS['deep_dive'])
		key = str(length or 'default').strip().lower()
		return presets.get(key, presets['default'])

	def _web_research(self, topic: str, limit: int = 3) -> tuple[list[dict], list[str], str]:
		"""Fresh web sources on the topic (SOTA context beyond the KB):
		search, fetch top pages, return pseudo-chunks labelled web:<domain>.
		Third element is a visible error string when research yields nothing
		(rate limits are common) — callers surface it, never swallow it."""
		engine = self.search_engine
		if engine is None:
			try:
				from core.search_engine import DuckDuckGoSearch

				engine = DuckDuckGoSearch()
			except Exception as exc:
				return [], [], f'no web search engine available: {exc}'
		raw = None
		last_error = ''
		for _attempt in range(2):
			try:
				raw = engine.search(str(topic), num_results=max(1, int(limit or 3)))
				break
			except Exception as exc:
				last_error = f'{type(exc).__name__}: {str(exc)[:200]}'
				time.sleep(2)
		if raw is None:
			return [], [], f'web search failed: {last_error}'
		from core.knowledge_ingestion import _extract_url

		out: list[dict] = []
		domains: list[str] = []
		for hit in (raw or [])[: int(limit or 3)]:
			if not isinstance(hit, dict):
				continue
			url = str(hit.get('href') or hit.get('url') or '')
			if not url.startswith(('http://', 'https://')):
				continue
			try:
				text = _extract_url(url)
			except Exception:
				continue
			text = str(text or '').strip()
			if len(text) < 200:
				continue
			domain = url.split('/')[2] if '//' in url else url
			label = f'web:{domain}'
			out.append({'text': text[:3500], 'source': label, 'score': 0.0, 'sources': ['web']})
			domains.append(label)
		if not out:
			return [], [], 'web search returned no usable sources (rate limit or thin pages)'
		return out, domains, ''

	def _outline(self, fmt: str, results: list[dict], topic: str, beats: int = 4) -> list[dict]:
		prompt = (
			f'Outline a {fmt} audio overview about "{topic}" as ONLY a JSON array '
			'[{"segment":"intro|body|outro","goal":"..."}]. Segments: intro (hook and roadmap), '
			f'{int(beats or 4)} body beats in a logical order, outro (recap and close).\n\n'
			+ self._context(results, per_chunk=400))
		parsed = _loads_json(self._llm(prompt) or '')
		if isinstance(parsed, list) and parsed:
			segs = []
			for item in parsed:
				if isinstance(item, dict):
					seg = str(item.get('segment') or 'body').strip().lower()
					segs.append({'segment': seg if seg in ('intro', 'body', 'outro') else 'body',
								 'goal': str(item.get('goal') or '')[:160]})
			if segs:
				return segs
		# fallback outline: intro -> one beat per source -> outro
		segs = [{'segment': 'intro', 'goal': f'Introduce {topic}'}]
		seen: list[str] = []
		for r in results:
			src = str(r.get('source') or '')
			if src and src not in seen:
				seen.append(src)
				segs.append({'segment': 'body', 'goal': src})
		segs.append({'segment': 'outro', 'goal': 'Recap and close'})
		return segs[:7]

	def _intro_lines(self, fmt: str, topic: str) -> list[dict]:
		if fmt == 'brief':
			return [{'segment': 'intro', 'speaker': 'A',
					 'text': f"Here's {topic} in brief — the key takeaways from your sources."}]
		return [
			{'segment': 'intro', 'speaker': 'A',
			 'text': f"Welcome in. Today we're unpacking {topic} — what the sources actually say, where they agree, and what matters most."},
			{'segment': 'intro', 'speaker': 'B',
			 'text': "And we'll keep it grounded in the material itself. Let's start at the beginning."},
		]

	def _outro_lines(self, fmt: str) -> list[dict]:
		if fmt == 'brief':
			return [{'segment': 'outro', 'speaker': 'A',
					 'text': "And that's the brief. The details are in your notes whenever you need them."}]
		return [
			{'segment': 'outro', 'speaker': 'A',
			 'text': "That's the core of it. The full sources are linked in the transcript note if you want to go deeper."},
			{'segment': 'outro', 'speaker': 'B',
			 'text': 'Thanks for listening — see you next time.'},
		]

	_WORD_BUDGETS = {'deep_dive': 1100, 'brief': 260, 'critique': 900, 'debate': 900}

	def _script(self, fmt: str, results: list[dict], topic: str, word_budget: int | None = None) -> list[dict]:
		budget = int(word_budget) if word_budget else self._LENGTH_PRESETS.get(fmt, self._LENGTH_PRESETS['deep_dive'])['default']
		beats = 2 if budget < 400 else 3 if budget < 800 else 5 if budget < 1400 else 7 if budget < 2500 else 10
		outline = self._outline(fmt, results, topic, beats=beats)
		outline_text = '\n'.join(f"- {s['segment']}: {s['goal']}" for s in outline)
		prompt = (
			f'Write a {fmt} audio overview script about "{topic}" following this outline:\n{outline_text}\n'
			'Reply ONLY a JSON array [{"segment":"intro|body|outro","speaker":"A","text":"..."}]. '
			'Two distinct hosts A and B (single narrator "A" only for brief format). '
			'Listenability rules: each line 15-45 words; natural contractions; signpost transitions '
			'("first", "now", "and here is the thing"); ask and answer questions between hosts; '
		'callback to earlier points; no lists, headings, markdown, URLs, or bracket citations; '
		'conversational, factual, and grounded only in the sources below.\n\n'
			+ self._context(results, per_chunk=600))
		lines: list[dict] = []
		parsed = _loads_json(self._llm(prompt) or '')
		if isinstance(parsed, list):
			for i, l in enumerate(parsed):
				if not (isinstance(l, dict) and str(l.get('text') or '').strip()):
					continue
				seg = str(l.get('segment') or 'body').strip().lower()
				text = re.sub(r'[*#`_|]+', ' ', str(l.get('text') or ''))
				text = re.sub(r'https?://\S+', '', text)
				text = re.sub(r'\s+', ' ', text).strip()
				if text:
					lines.append({'segment': seg if seg in ('intro', 'body', 'outro') else 'body',
								  'speaker': _normalize_speaker(l.get('speaker'), i), 'text': text})
			if fmt == 'brief':
				for entry in lines:
					entry['speaker'] = 'A'
		if not lines:
			# extractive fallback: intro template -> body sentences -> outro template
			sents = self._sentences(results)[:10]
			lines = [{'segment': 'body', 'speaker': 'AB'[i % 2] if fmt != 'brief' else 'A', 'text': s}
					 for i, s in enumerate(sents)]
		# Length fulfilment: one-shot scripts underfill long budgets, so keep
		# requesting additional body beats until ~85% of the word budget.
		_round = 0
		_round_limit = 14 if budget >= 2500 else 4
		_more_lines = 14 if budget >= 2500 else 8
		while lines and sum(len(l['text'].split()) for l in lines) < 0.85 * budget and _round < _round_limit:
			_round += 1
			last_texts = ' | '.join(l['text'][:80] for l in lines[-2:])
			cont_prompt = (
				f'Continue the {fmt} audio overview script about "{topic}" following this outline:\n{outline_text}\n'
				f'Reply ONLY a JSON array [{{"segment":"body","speaker":"A","text":"..."}}] with {_more_lines} MORE body lines '
				'(15-45 words each) covering material not yet covered. '
				f'The script so far ends with: {last_texts}\n'
				'Same listenability rules: contractions, signpost transitions, questions between hosts, '
				'no lists, headings, markdown, URLs, or bracket citations.\n\n'
				+ self._context(results, per_chunk=600))
			more = _loads_json(self._llm(cont_prompt) or '')
			added = 0
			if isinstance(more, list):
				for i, l in enumerate(more):
					if not (isinstance(l, dict) and str(l.get('text') or '').strip()):
						continue
					text = re.sub(r'[*#`_|]+', ' ', str(l.get('text') or ''))
					text = re.sub(r'https?://\S+', '', text)
					text = re.sub(r'\s+', ' ', text).strip()
					if text:
						lines.append({'segment': 'body',
									  'speaker': _normalize_speaker(l.get('speaker'), len(lines) + i),
									  'text': text})
						added += 1
			if not added:
				break
		# enforce structure: exactly one intro block at the head, outro at the tail
		body = [l for l in lines if l.get('segment') == 'body'] or lines
		lines = self._intro_lines(fmt, topic) + body + self._outro_lines(fmt)
		if fmt == 'brief':
			for entry in lines:
				entry['speaker'] = 'A'
		# word budget for the episode length: trim middle body lines first (keep head/tail shape)
		while sum(len(l['text'].split()) for l in lines) > budget:
			body_idx = [i for i, l in enumerate(lines) if l.get('segment') == 'body']
			if len(body_idx) <= 1:
				break
			del lines[body_idx[len(body_idx) // 2]]
		return lines[:max(40, budget // 20)]

	# -- discovery ---------------------------------------------------------

	def discover(self, query: str = '', limit: int = 8) -> dict:
		require_text(query=query)
		engine = self.search_engine
		if engine is None:
			try:
				from core.search_engine import DuckDuckGoSearch

				engine = DuckDuckGoSearch()
			except Exception:
				engine = None
		if engine is None:
			return {'status': 'error', 'error': 'no web search engine available'}
		try:
			raw = engine.search(str(query), num_results=int(clamp(limit, 1, 20, default=8)))
		except Exception as exc:
			return {'status': 'error', 'error': f'web search failed: {str(exc)[:200]}'}
		results = [{'title': str(r.get('title') or ''), 'url': str(r.get('href') or r.get('url') or ''),
					'snippet': str(r.get('body') or r.get('snippet') or '')[:300]}
				   for r in (raw or []) if isinstance(r, dict)]
		return {'status': 'success', 'query': str(query), 'results': results, 'count': len(results)}

	def import_urls(self, urls: str = '', label: str = 'discovered') -> dict:
		from capabilities.bookmark_import import bookmark_filename
		from core.company_profile import get_company_profile
		from core.knowledge_ingestion import _extract_url

		items = [u.strip() for u in re.split(r'[\s,]+', str(urls or '')) if u.strip().startswith(('http://', 'https://'))]
		if not items:
			return {'status': 'error', 'error': 'no http(s) URLs given'}
		profile = get_company_profile()
		label_slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(label or 'discovered').lower()).strip('-') or 'discovered'
		imported = 0
		failures: list[dict] = []
		chunks = 0
		from capabilities.core_nodes import _host_blocked

		for url in items:
			if _host_blocked(url):
				failures.append({'url': url, 'error': 'blocked host (SSRF guard)'})
				continue
			try:
				text = _extract_url(url)
			except Exception as exc:
				failures.append({'url': url, 'error': str(exc)[:150]})
				continue
			if not str(text or '').strip():
				failures.append({'url': url, 'error': 'no text extracted'})
				continue
			title = url.rstrip('/').split('/')[-1] or url
			body = f'# {title}\n\nSource: {url}\n\n{text}\n'
			res = profile.ingest_document(f'{label_slug}/pages/{bookmark_filename(title, url)}', body)
			chunks += int(res.get('chunks_added') or 0)
			imported += 1
		return {'status': 'success', 'label': label_slug, 'imported': imported,
				'chunks_added': chunks, 'failed': len(failures), 'failures_sample': failures[:10]}

	def status(self) -> dict:
		from core.company_profile import get_company_profile

		try:
			chunks = get_company_profile()._kb.chunk_count
		except Exception:
			chunks = None
		return {'status': 'success', 'configured': True, 'kb_chunks': chunks,
				'llm_available': self.ai_engine is not None}
