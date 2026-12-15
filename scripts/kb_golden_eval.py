# scripts/kb_golden_eval.py
"""Golden-question eval for KB retrieval + context assembly (item 5).

Pocket-sized Auto-Ontology-style eval: 20 questions over the live KB,
10 retrieval questions (expected source) and 10 context questions
(expected relation evidence located past the 700-char chunk truncation
in notebook context, so certified-relation injection can lift it).

Metrics per question: recall@8, reciprocal rank, evidence presence in
baseline context (chunk excerpts only) vs after-context (NotebookCap
with a temp ontology whose extracted relations from the retrieved
chunks are all certified — the premise of item 5: certified relations
are the trusted substrate injected beside excerpts).

Usage:
  uv run python scripts/kb_golden_eval.py [--write-dataset] [--out docs/plans/kb-golden-eval-results.md]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'thuon_platform'))

DATASET_PATH = Path(__file__).resolve().parent.parent / 'thuon_platform' / 'data' / 'kb_golden_questions.json'
_PRONOUNS = {'where', 'there', 'it', 'this', 'that', 'he', 'she', 'they', 'we',
			 'the', 'a', 'an', 'in', 'on', 'at', 'one', 'all', 'most'}


def _norm(text: str) -> str:
	return re.sub(r'\s+', ' ', str(text or '').lower()).strip()


def _clean_relation(subj: str, pred: str, obj: str, source: str = '') -> bool:
	subj = str(subj or '').strip()
	obj = str(obj or '').strip()
	if not (3 <= len(subj) <= 45 and 3 <= len(obj) <= 55):
		return False
	if subj.lower() in _PRONOUNS or obj.lower() in _PRONOUNS:
		return False
	if subj.lower() in {'your', 'imported notes'}:
		return False
	if not subj[:1].isupper() or not obj[:1].isupper():
		return False
	# Subjects lifted from the source path itself ("Imported Notes/...",
	# "Company Locations ...") are extraction artefacts, not entities.
	path_words = {w for w in re.findall(r'[a-z]+', str(source or '').lower()) if len(w) > 3}
	if {w.lower() for w in subj.split() if len(w) > 3} <= path_words:
		return False
	# Require at least 3 content words across subject+object.
	return len(subj.split()) + len(obj.split()) >= 3


def build_questions(chunks: list[dict], n_retrieval: int = 10,
					n_context: int = 10) -> list[dict]:
	"""Derive golden questions from real chunks (deterministic order)."""
	from core.ontology import extract_relations

	questions: list[dict] = []
	seen_sources: set[str] = set()
	# Retrieval set: chunks opening with a heading, diverse sources.
	for c in chunks:
		if len(questions) >= n_retrieval:
			break
		text = str(c.get('text') or '')
		source = str(c.get('source') or '')
		m = re.search(r'^#{1,6}\s+(.+)$', text, re.M)
		if not m or source in seen_sources:
			continue
		title = m.group(1).strip()
		if len(title) < 8 or len(title) > 90:
			continue
		sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text[:700])
					 if len(s.strip()) > 30 and '#' not in s]
		if not sentences:
			continue
		seen_sources.add(source)
		questions.append({
			'id': f'r{len(questions) + 1}', 'kind': 'retrieval',
			'question': f'What does the document titled "{title}" say?',
			'expected_source': source,
			'expected_evidence': sentences[0][:120]})
	# Context set: clean relation whose triple sits past char 700 while
	# its subject appears in the first 700 (baseline truncates it away).
	ctx_seen: set[str] = set()
	for c in chunks:
		if len([q for q in questions if q['kind'] == 'context']) >= n_context:
			break
		text = str(c.get('text') or '')
		if len(text) <= 750:
			continue
		for rel in extract_relations(text):
			subj, pred, obj = rel['subject'], rel['predicate'], rel['object']
			if not _clean_relation(subj, pred, obj, str(c.get('source') or '')):
				continue
			triple = f'{subj} {pred} {obj}'
			if _norm(triple) in _norm(text[:700]):
				continue
			if subj.lower() not in _norm(text[:700]) or triple in ctx_seen:
				continue
			ctx_seen.add(triple)
			questions.append({
				'id': f'c{len(ctx_seen)}', 'kind': 'context',
				'question': (f'In the document about '
							 f'{Path(str(c.get("source") or "")).stem}, '
							 f'what connects {subj} and {obj}?'),
				'expected_source': str(c.get('source') or ''),
				'expected_evidence': triple,
				'subject': subj, 'predicate': pred, 'object': obj})
			break
	return questions


def evaluate(questions: list[dict], retrieve_fn, after_ctx_fn,
			 limit: int = 8) -> dict:
	"""Pure eval loop: retrieve_fn(q) -> results; after_ctx_fn(q, results) -> str."""
	rows: list[dict] = []
	for q in questions:
		results = retrieve_fn(q)[:limit]
		rank = 0
		for i, r in enumerate(results, 1):
			if str(q.get('expected_source') or '') in str(r.get('source') or ''):
				rank = i
				break
		baseline = '\n\n'.join(
			f"[{i}] ({r.get('source')})\n{str(r.get('text') or '')[:700]}"
			for i, r in enumerate(results, 1))
		evidence = _norm(str(q.get('expected_evidence') or ''))
		before = bool(evidence) and evidence in _norm(baseline)
		after_ctx = after_ctx_fn(q, results)
		after = bool(evidence) and evidence in _norm(after_ctx)
		rows.append({'id': q.get('id'), 'kind': q.get('kind'),
					 'question': q.get('question'), 'rank': rank,
					 'recall_at_k': 1 if rank else 0,
					 'rr': round(1.0 / rank, 4) if rank else 0.0,
					 'evidence_before': before, 'evidence_after': after})
	n = len(rows) or 1
	return {'n': len(rows),
			'detail': rows,
			'recall_at_k': round(sum(r['recall_at_k'] for r in rows) / n, 3),
			'mrr': round(sum(r['rr'] for r in rows) / n, 3),
			'evidence_before': round(sum(r['evidence_before'] for r in rows) / n, 3),
			'evidence_after': round(sum(r['evidence_after'] for r in rows) / n, 3),
			'context_questions': sum(1 for r in rows if r['kind'] == 'context'),
			'context_evidence_before': round(
				sum(r['evidence_before'] for r in rows if r['kind'] == 'context')
				/ max(1, sum(1 for r in rows if r['kind'] == 'context')), 3),
			'context_evidence_after': round(
				sum(r['evidence_after'] for r in rows if r['kind'] == 'context')
				/ max(1, sum(1 for r in rows if r['kind'] == 'context')), 3)}


def _live_retrieve(q: dict) -> list[dict]:
	from capabilities.notebook import NotebookCap

	return NotebookCap()._retrieve(str(q.get('question') or ''), limit=8)


def _live_after_ctx(q: dict, results: list[dict]) -> str:
	from capabilities.notebook import NotebookCap
	from core.glossary import GlossaryStore
	from core.ontology import OntologyStore

	with tempfile.TemporaryDirectory() as td:
		onto = OntologyStore(db_path=str(Path(td) / 'onto.db'))
		chunks = [{'id': str(r.get('chunk_id') or f'c{i}'),
				   'source': str(r.get('source') or ''),
				   'text': str(r.get('text') or '')}
				  for i, r in enumerate(results)]
		onto.rebuild(chunks)
		with onto._connect() as conn:
			conn.execute('UPDATE relations SET certified = 1')
		gloss = GlossaryStore(db_path=str(Path(td) / 'gloss.db'))
		cap = NotebookCap(ontology_store=onto, glossary_store=gloss)
		return cap._context(results)


def main(argv: list[str] | None = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__)
	ap.add_argument('--write-dataset', action='store_true')
	ap.add_argument('--dataset', default=str(DATASET_PATH))
	ap.add_argument('--out', default='')
	ap.add_argument('--limit', type=int, default=8)
	args = ap.parse_args(argv)

	from core.company_profile import get_company_profile

	t0 = time.time()
	profile = get_company_profile()
	questions = build_questions(profile.active_chunks())
	print(f'built {len(questions)} golden questions in {time.time() - t0:.1f}s')
	if args.write_dataset:
		Path(args.dataset).parent.mkdir(parents=True, exist_ok=True)
		Path(args.dataset).write_text(
			json.dumps({'version': 1, 'questions': questions}, indent=2),
			encoding='utf-8')
		print(f'dataset written: {args.dataset}')
	if not args.write_dataset and Path(args.dataset).exists():
		questions = json.loads(
			Path(args.dataset).read_text(encoding='utf-8'))['questions']
		print(f'loaded {len(questions)} questions from dataset')

	result = evaluate(questions, _live_retrieve, _live_after_ctx, limit=args.limit)
	summary = {k: v for k, v in result.items() if k != 'detail'}
	print(json.dumps(summary, indent=2))
	for row in result['detail']:
		print(f"{row['id']:>4} {row['kind']:<9} rank={row['rank']} "
			  f"ev_before={row['evidence_before']} ev_after={row['evidence_after']} "
			  f"{str(row['question'])[:70]}")

	if args.out:
		lines = ['# KB golden eval — results', '',
				 'Deterministic eval (no LLM): retrieval via `NotebookCap._retrieve` '
				 '(hybrid, limit 8); baseline context = 700-char chunk excerpts; '
				 'after context = same + certified-relation neighbourhood '
				 '(temp ontology rebuilt from retrieved chunks, extracted '
				 'relations certified) via `NotebookCap._context`.', '',
				 f"- recall@{args.limit}: **{summary['recall_at_k']}**",
				 f"- MRR: **{summary['mrr']}**",
				 f"- evidence in context (all): before {summary['evidence_before']} "
				 f"→ after {summary['evidence_after']}",
				 f"- evidence in context (context questions, "
				 f"{summary['context_questions']}): before "
				 f"{summary['context_evidence_before']} → after "
				 f"{summary['context_evidence_after']}", '',
				 'Interpretation: retrieval questions are answered from chunk '
				 'excerpts alone (evidence_before already 1.0 there). Context '
				 'questions are constructed so the relation triple sits past '
				 'the 700-char excerpt truncation (before = 0.0 by '
				 'construction); certified-relation injection recovers the '
				 'triples whose subject is among the first extracted entities '
				 'and whose line survives the 12-line neighbourhood cap '
				 '(after < 1.0 because of those caps and noisy extraction '
				 'on notes). The lift is a ceiling: it assumes the retrieved '
				 'set\'s relations are certified, which is the item-5 premise.', '',
				 '| id | kind | rank | evidence before | evidence after | question |',
				 '|---|---|---|---|---|---|']
		lines += [f"| {r['id']} | {r['kind']} | {r['rank']} | {r['evidence_before']} "
				  f"| {r['evidence_after']} | {str(r['question'])[:80]} |"
				  for r in result['detail']]
		Path(args.out).write_text('\n'.join(lines) + '\n', encoding='utf-8')
		print(f'results written: {args.out}')
	return 0


if __name__ == '__main__':
	raise SystemExit(main())
