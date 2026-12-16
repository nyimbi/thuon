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

from core.capability_support import clamp, require_text, text_engine
from core.notebook_podcast import _loads_json, _normalize_speaker
from core import notebook_podcast as _nbpod

__all__ = ['NotebookCap', '_normalize_speaker']  # re-export (tests import it here)

_REPORT_INSTRUCTIONS = {
	'briefing': 'a briefing document: executive summary, key facts with evidence, open questions',
	'study_guide': 'a study guide: learning objectives, key concepts explained simply, review questions',
	'faq': 'a FAQ: likely questions about the material with grounded answers',
	'timeline': 'a timeline: events and developments in chronological order with dates where given',
	'toc': 'a table-of-contents style outline: main sections and subsections with one-line descriptions',
	'custom': 'a structured report following the user instructions',
}






class NotebookCap:
	def __init__(self, ai_engine=None, search_engine=None, ontology_store=None,
				 glossary_store=None, transcriber=None, sr_store=None):  # sr_store: spaced-repetition store override
		self.ai_engine = ai_engine
		self.search_engine = search_engine
		self._ontology_store = ontology_store
		self._glossary_store = glossary_store
		self._transcriber = transcriber
		self._sr_store = sr_store
	def _sr_cap(self):
		from capabilities.spaced_repetition import SpacedRepetitionCap
		return SpacedRepetitionCap(store=self._sr_store)
	def flashcards_to_sr(self, topic: str = '', count: int = 10,
						 difficulty: str = 'medium', collection: str = '') -> dict:
		return _nbpod.flashcards_to_sr(self, topic=topic, count=count,
									   difficulty=difficulty, collection=collection)
	def slides(self, topic: str = '', count: int = 8,
			   difficulty: str = 'medium', collection: str = '') -> dict:
		return _nbpod.slides(self, topic=topic, count=count,
							 difficulty=difficulty, collection=collection)
	def infographic(self, topic: str = '', collection: str = '') -> dict:
		return _nbpod.infographic(self, topic=topic, collection=collection)
	def site(self, collection: str = '', topic: str = '') -> dict:
		return _nbpod.site(self, collection=collection, topic=topic)
	def comics(self, topic: str = '', panels: int = 6, collection: str = '') -> dict:
		return _nbpod.comics(self, topic=topic, panels=panels, collection=collection)

	# -- retrieval helpers -------------------------------------------------

	def _collection_needles(self, collection: str) -> list[str]:
		"""Resolve a collection argument: a first-class notebook name
		expands to its member source substrings (persisted membership,
		name != path); anything else is a raw source substring."""
		name = str(collection or '').strip()
		if not name:
			return []
		try:
			from core.company_profile import get_company_profile

			members = get_company_profile().notebook_sources(name)
		except Exception:
			members = None
		if members is not None:
			return [str(m).strip().lower() for m in members if str(m).strip()]
		return [name.lower()]

	def _retrieve(self, topic: str, collection: str = '', limit: int = 12, sources: str = '') -> list[dict]:
		# Explicit selection (specific documents / a searched set): chunks
		# whose source contains any of the comma-separated substrings.
		# With a topic, selection chunks are ranked by topic-term overlap.
		selected_needles = [s.strip().lower() for s in str(sources or '').split(',') if s.strip()]
		notebook_needles: list[str] = []
		if not selected_needles and str(collection or '').strip():
			notebook_needles = self._collection_needles(str(collection))
		if notebook_needles and len(notebook_needles) == 1 and str(topic or '').strip():
			# Single-member notebook: keep hybrid retrieval, filter to it.
			collection = notebook_needles[0]
			notebook_needles = []
		if notebook_needles and not selected_needles:
			selected_needles = notebook_needles
		if selected_needles:
			from core.company_profile import get_company_profile

			chunks = [c for c in get_company_profile().all_chunks()
					  if any(n in str(c.get('source') or '').lower() for n in selected_needles)]
			terms = [t for t in re.findall(r'[a-z0-9]+', str(topic or '').lower()) if len(t) > 2]
			if terms:
				def _overlap(c: dict) -> int:
					text = str(c.get('text') or '').lower()
					return sum(1 for t in set(terms) if t in text)

				chunks = sorted(chunks, key=lambda c: -_overlap(c))
			return [{'text': str(c.get('text') or ''), 'source': str(c.get('source') or ''),
					 'chunk_id': c.get('id'), 'text_sha': c.get('text_sha'),
					 'start_line': c.get('start_line'), 'end_line': c.get('end_line'),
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

			needles = self._collection_needles(str(collection or ''))
			chunks = get_company_profile().all_chunks()
			picked = [c for c in chunks if any(n in str(c.get('source') or '').lower() for n in needles)] if needles else chunks
			results = [{'text': str(c.get('text') or ''), 'source': str(c.get('source') or ''),
						'chunk_id': c.get('id'), 'text_sha': c.get('text_sha'),
						'score': 0.0, 'sources': ['kb']} for c in picked[:limit]]
		return results

	def _context(self, results: list[dict], per_chunk: int = 700) -> str:
		blocks = []
		for n, r in enumerate(results, 1):
			blocks.append(f"[{n}] ({r.get('source')})\n{str(r.get('text') or '')[:per_chunk]}")
		neighbourhood = self._neighbourhood_block(results)
		if neighbourhood:
			blocks.append(neighbourhood)
		try:
			from core.glossary import GlossaryStore

			gloss = (self._glossary_store or GlossaryStore()).prompt_block(
				' '.join(str(r.get('text') or '') for r in results))
			if gloss:
				blocks.append(gloss)
		except Exception:
			pass
		return '\n\n'.join(blocks)

	def _neighbourhood_block(self, results: list[dict]) -> str:
		"""Certified-relation neighbourhood for entities in the retrieved
		chunks (context assembly upgrade): only user-certified relations
		are injected, so extraction noise never pollutes grounding."""
		try:
			from core.entities import extract_entities
			from core.ontology import OntologyStore

			store = self._ontology_store or OntologyStore()
			names: list[str] = []
			for r in results:
				for ent in extract_entities(str(r.get('text') or '')):
					if ent.get('name') and ent['name'] not in names:
						names.append(str(ent['name']))
			lines: list[str] = []
			seen: set[str] = set()
			for name in names[:20]:
				for rel in store.certified_relations_for(name, limit=5):
					line = (f"{rel.get('subject_name') or ''} "
							f"{rel.get('predicate') or ''} "
							f"{rel.get('object_name') or ''}").strip()
					if line and line not in seen:
						seen.add(line)
						lines.append(line)
			if not lines:
				return ''
			return 'Certified relations (user-verified):\n' + '\n'.join(
				f'- {line}' for line in lines[:12])
		except Exception:
			return ''

	def _citations(self, results: list[dict]) -> list[dict]:
		out: list[dict] = []
		for i, r in enumerate(results):
			entry: dict = {'n': i + 1, 'source': r.get('source'), 'excerpt': str(r.get('text') or '')[:300]}
			if r.get('chunk_id'):
				entry['chunk_id'] = r.get('chunk_id')
			if r.get('text_sha'):
				entry['text_sha'] = r.get('text_sha')
			else:
				from core.knowledge_ingestion import _chunk_sha

				entry['text_sha'] = _chunk_sha(r.get('text') or '')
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

	# -- first-class notebooks (named membership) -------------------------

	def _profile(self):
		from core.company_profile import get_company_profile

		return get_company_profile()

	def list_notebooks(self) -> dict:
		notebooks = self._profile().list_notebooks()
		return {'status': 'success', 'notebooks': notebooks, 'count': len(notebooks)}

	def create_notebook(self, name: str = '', sources: str = '', description: str = '') -> dict:
		try:
			out = self._profile().create_notebook(name, sources, description)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def add_to_notebook(self, name: str = '', source: str = '') -> dict:
		try:
			out = self._profile().add_notebook_source(name, source)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def remove_from_notebook(self, name: str = '', source: str = '') -> dict:
		try:
			out = self._profile().remove_notebook_source(name, source)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def delete_notebook(self, name: str = '') -> dict:
		try:
			out = self._profile().delete_notebook(name)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	# -- chat / guides / reports ------------------------------------------

	def chat(self, question: str = '', collection: str = '', style: str = 'default',
			 save_note: str = 'false', sources: str = '', history: str = '') -> dict:
		require_text(question=question)
		results = self._retrieve(str(question), str(collection or ''), limit=8, sources=str(sources or ''))
		if not results:
			return {'status': 'success',
					'answer': 'No matching sources were found in the knowledge base for this question.',
					'citations': [], 'sources_used': 0, 'saved_note': None, 'grounded': False,
					'citation_checks': [], 'claims_supported': 0, 'refusal': True,
					'stale_citations': [],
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
		# Per-citation support: token coverage of the sentence(s) carrying
		# each [n] against THAT cited chunk (not any retrieved chunk).
		citation_checks = self._citation_support(str(answer), results, valid_refs)
		supported_refs = {c['n'] for c in citation_checks if c['supported']}
		for c in citations:
			c['referenced'] = c['n'] in refs
			check = next((x for x in citation_checks if x['n'] == c['n']), None)
			if check:
				c['supported'] = check['supported']
				c['support_coverage'] = check['coverage']
		# Prune unreferenced citations from the reply: when the answer cites
		# nothing (refusal or pure synthesis), presenting retrieved-but-unused
		# sources as citations would overstate grounding.
		refusal = bool(re.search(
			r"(do not contain|does not contain|no matching|no relevant|not covered|"
			r"not addressed|not mentioned|insufficient (information|evidence)|"
			r"cannot be answered from|sources? (do|does) not)", str(answer or '').lower()))
		grounded = (bool(supported_refs) or any(q['verified'] for q in quote_checks)) and not refusal
		if refs:
			citations = [c for c in citations if c['referenced']]
		elif not grounded:
			citations = []
		stale = self._citation_drift(citations)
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
				'invalid_citation_refs': invalid_refs,
				'citation_checks': citation_checks,
				'claims_supported': len(supported_refs),
				'refusal': refusal, 'stale_citations': stale}

	_SUPPORT_STOP = {'the', 'and', 'for', 'with', 'that', 'this', 'from', 'are', 'was', 'were',
					 'has', 'have', 'had', 'its', 'it', 'in', 'on', 'of', 'to', 'a', 'an', 'is'}

	def _content_tokens(self, *args, **kwargs): return _nbpod._content_tokens(self, *args, **kwargs)
	def _citation_support(self, *args, **kwargs): return _nbpod._citation_support(self, *args, **kwargs)
	def _citation_drift(self, *args, **kwargs): return _nbpod._citation_drift(self, *args, **kwargs)
	def citation_drift(self, citations: str = '') -> dict:
		"""Check a JSON list of citations [{chunk_id, text_sha, n}] for
		drift against the current KB (e.g. citations saved in a note)."""
		parsed = _loads_json(citations)
		if not isinstance(parsed, list):
			return {'status': 'error', 'error': 'citations must be a JSON array of {chunk_id, text_sha}'}
		stale = self._citation_drift([c for c in parsed if isinstance(c, dict)])
		return {'status': 'success', 'stale_citations': stale, 'checked': len(parsed)}

	def _verify_quotes(self, *args, **kwargs): return _nbpod._verify_quotes(self, *args, **kwargs)
	def source_guide(self, source: str = '') -> dict:
		require_text(source=source)
		from core.company_profile import get_company_profile

		profile = get_company_profile()
		chunks = [c for c in profile.all_chunks() if str(source) in str(c.get('source') or '')]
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

	def _sentences(self, *args, **kwargs): return _nbpod._sentences(self, *args, **kwargs)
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

	def _parse_script_file(self, *args, **kwargs): return _nbpod._parse_script_file(self, *args, **kwargs)
	def _synthesize_script(self, *args, **kwargs): return _nbpod._synthesize_script(self, *args, **kwargs)
	def audio_overview(self, topic: str = '', format: str = 'deep_dive',
					   collection: str = '', sources: str = '',
					   length: str = 'default', target_minutes: str = '',
					   research: str = 'false', script_path: str = '') -> dict:
		return _nbpod.audio_overview(self, topic=topic, format=format,
									collection=collection, sources=sources,
									length=length, target_minutes=target_minutes,
									research=research, script_path=script_path)

	def import_youtube(self, urls: str = '', label: str = 'youtube') -> dict:
		"""Import YouTube transcripts into the KB (comma/newline separated
		URLs): subtitles via yt-dlp (auto captions when no manual subs),
		VTT cleaned to text, ingested under imports/<label>/youtube-*.md
		so hourly reloads keep them. Per-URL failures are enumerated."""
		raw_urls = [u.strip() for u in re.split(r'[,\n]+', str(urls or '')) if u.strip()]
		if not raw_urls:
			require_text(urls=urls)
		try:
			import yt_dlp
		except ImportError:
			return {'status': 'error', 'error': 'yt-dlp is not installed (uv add yt-dlp); transcript import unavailable'}
		from capabilities.core_nodes import _host_blocked
		from urllib.parse import urlparse

		label_slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(label or 'youtube').lower()).strip('-') or 'youtube'
		imported: list[dict] = []
		failures: list[dict] = []
		from typing import Any as _Any, cast as _cast

		opts = _cast(_Any, {'quiet': True, 'no_warnings': True, 'skip_download': True})
		for url in raw_urls:
			host = re.sub(r'^www\.', '', str(urlparse(url).hostname or '').lower())
			if host not in ('youtube.com', 'youtu.be', 'm.youtube.com', 'music.youtube.com'):
				failures.append({'url': url, 'error': 'not a YouTube URL'})
				continue
			if _host_blocked(url):
				failures.append({'url': url, 'error': 'blocked host (SSRF guard)'})
				continue
			try:
				with yt_dlp.YoutubeDL(opts) as ydl:
					info = ydl.extract_info(url, download=False) or {}
				title = str(info.get('title') or 'YouTube video')
				video_id = str(info.get('id') or 'video')
				tracks = {}
				for src in (info.get('subtitles') or {}), (info.get('automatic_captions') or {}):
					for lang, entries in (src or {}).items():
						tracks.setdefault(lang, entries)
				lang = next((l for l in ('en', 'en-US', 'en-GB') if l in tracks),
							next((l for l in tracks if l.startswith('en')), None))
				if not lang:
					failures.append({'url': url, 'error': 'no English subtitles/captions available'})
					continue
				vtt_url = next((e.get('url') for e in tracks[lang] if e.get('ext') == 'vtt'), None)
				if not vtt_url:
					failures.append({'url': url, 'error': f'no VTT caption track for language {lang}'})
					continue
				from capabilities.core_nodes import _checked_request

				resp, _final = _checked_request('GET', str(vtt_url), {'User-Agent': 'Thuon/1.0'}, None, 20.0)
				vtt = resp.text
				text = self._vtt_to_text(vtt)
				if not text:
					failures.append({'url': url, 'error': 'caption track empty after cleaning'})
					continue
				slug = re.sub(r'[^A-Za-z0-9_-]+', '-', title.lower()).strip('-')[:48] or 'video'
				channel = str(info.get('channel') or info.get('uploader') or '')
				content = (f'# {title}\n\nSource: {url}\nChannel: {channel}\n'
						   f'Video ID: {video_id}\n\nTranscript (captions, {lang}):\n\n{text}\n')
				res = self._profile().ingest_document(f'{label_slug}/youtube-{video_id}-{slug}.md', content)
				imported.append({'url': url, 'title': title, 'video_id': video_id,
								 'source': res.get('clip_file'), 'chunks_added': res.get('chunks_added', 0)})
			except Exception as exc:
				failures.append({'url': url, 'error': f'{type(exc).__name__}: {str(exc)[:220]}'})
		return {'status': 'success', 'imported': imported, 'count': len(imported),
				'failed': len(failures), 'failures_sample': failures[:10]}

	def import_audio(self, audio_paths: str = '', label: str = 'audio') -> dict:
		return _nbpod.import_audio(self, audio_paths=audio_paths, label=label)

	@staticmethod
	def _vtt_to_text(*args, **kwargs): return _nbpod._vtt_to_text(*args, **kwargs)
	def video_overview(self, topic: str = '', format: str = 'deep_dive',
					  collection: str = '', sources: str = '',
					  length: str = 'default', script_path: str = '') -> dict:
		return _nbpod.video_overview(self, topic=topic, format=format,
									collection=collection, sources=sources,
									length=length, script_path=script_path)

	def _length_budget(self, *args, **kwargs): return _nbpod._length_budget(self, *args, **kwargs)
	def _web_research(self, *args, **kwargs): return _nbpod._web_research(self, *args, **kwargs)
	def _outline(self, *args, **kwargs): return _nbpod._outline(self, *args, **kwargs)
	def _intro_lines(self, *args, **kwargs): return _nbpod._intro_lines(self, *args, **kwargs)
	def _outro_lines(self, *args, **kwargs): return _nbpod._outro_lines(self, *args, **kwargs)
	def _script(self, *args, **kwargs): return _nbpod._script(self, *args, **kwargs)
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
			chunks = get_company_profile().chunk_count
		except Exception:
			chunks = None
		return {'status': 'success', 'configured': True, 'kb_chunks': chunks,
				'llm_available': self.ai_engine is not None}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'notebook': {'description': 'NotebookLM-style grounded work over the KB: cited chat (hybrid retrieval), '
	                'per-source guides, briefing/study/FAQ/timeline reports, flashcards, quizzes, mind '
	                'maps, two-host audio overviews, and web discovery + URL import into labelled '
	                'collections. Other methods (discoverable in the Workflow Builder / via method '
	                'dispatch): source_guide(source), report(topic, kind, collection, sources), '
	                'flashcards(topic, difficulty, count), quiz(topic, difficulty, count), '
	                'mindmap(topic, collection), audio_overview(topic, '
	                'format=deep_dive|brief|critique|debate, length=short|default|long ~30min, '
	                'target_minutes, research=true for fresh web SOTA sources, collection, sources), '
	                'discover(topic, limit), import_urls(urls, collection), '
	                'create_notebook/list_notebooks/add_to_notebook/remove_from_notebook/delete_notebook '
	                '(first-class named memberships; pass the notebook name as collection), '
	                'import_youtube(urls, label), citation_drift(citations). '
	                'audio_overview/video_overview also accept script_path to re-render an edited '
	                'script.',
	 'method': 'chat',
	 'params': [{'name': 'question',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Question to answer from notebook sources'},
	            {'name': 'collection',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Source collection filter (substring, e.g. imports/icloud-notes/)'},
	            {'name': 'style',
	             'type': 'str',
	             'required': False,
	             'default': 'default',
	             'description': 'default | learning_guide | custom instruction'},
	            {'name': 'save_note',
	             'type': 'str',
	             'required': False,
	             'default': 'false',
	             'description': 'true = save Q&A as a KB note (becomes a source)'},
	            {'name': 'sources',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Explicit selection: comma-separated source-path substrings to answer '
	                            'from (overrides collection)'},
	            {'name': 'history',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Prior Q&A context (optional, for follow-up grounding)'}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.notebook',
	 'class': 'NotebookCap',
	 'category': 'research',
	 'builder': True,
	 'effects': 'read',
	 'method_effects': {'report': 'write',
	                    'flashcards': 'write',
	                    'flashcards_to_sr': 'write',
	                    'slides': 'write',
	                    'infographic': 'write',
	                    'site': 'write',
	                    'comics': 'write',
	                    'quiz': 'write',
	                    'mindmap': 'write',
	                    'audio_overview': 'write',
	                    'video_overview': 'write',
	                    'import_urls': 'write',
	                    'import_youtube': 'write',
	                    'import_audio': 'write',
	                    'discover': 'write',
	                    'create_notebook': 'write',
	                    'add_to_notebook': 'write',
	                    'remove_from_notebook': 'write',
	                    'delete_notebook': 'irreversible'}},
}
