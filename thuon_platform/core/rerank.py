# core/rerank.py
"""Optional cross-encoder reranking after hybrid fusion (Lilbee pattern).

Env-gated (THUON_RERANK=1): a cross-encoder re-reads (query, passage)
pairs and reorders fused candidates by true relevance. Model loads
lazily on first use (~90MB download once, then local). Any failure
falls back to the pre-rerank order — reranking is an enhancement,
never a dependency of search availability.
"""

from __future__ import annotations

import os
import threading

_MODEL_ID = 'cross-encoder/ms-marco-MiniLM-L-6-v2'
_state: dict = {}
_lock = threading.Lock()


def enabled() -> bool:
	return str(os.environ.get('THUON_RERANK') or '').strip().lower() in ('1', 'true', 'yes')


def _model_source() -> str:
	# Prefer a local mirror (~/Models/ms-marco-MiniLM-L-6-v2, fetchable
	# with aria2c) over the HF hub cache download.
	from pathlib import Path as _Path

	local = _Path.home() / 'Models' / 'ms-marco-MiniLM-L-6-v2'
	if (local / 'model.safetensors').is_file():
		return str(local)
	return _MODEL_ID


def _load():
	if 'model' not in _state:
		# Negative cache: a failed load (offline/no model) must not retry
		# the download attempt on every search — that taxes exactly the
		# failure path reranking is supposed to make free.
		import time as _time

		failed_at = float(_state.get('failed_at') or 0)
		if failed_at and _time.time() - failed_at < 120:
			raise RuntimeError(f'rerank model unavailable (cached failure {int(_time.time() - failed_at)}s ago)')
		with _lock:
			if 'model' not in _state:
				try:
					import torch
					from transformers import AutoModelForSequenceClassification, AutoTokenizer

					source = _model_source()
					tokenizer = AutoTokenizer.from_pretrained(source)
					model = AutoModelForSequenceClassification.from_pretrained(source)
					model.eval()
				except Exception as exc:
					_state['failed_at'] = _time.time()
					raise RuntimeError(f'rerank model load failed: {exc}') from exc
				_state['tokenizer'] = tokenizer
				_state['model'] = model
				_state['torch'] = torch
				_state.pop('failed_at', None)
	return _state['tokenizer'], _state['model'], _state['torch']


def scores(query: str, texts: list[str]) -> list[float]:
	"""Cross-encoder relevance scores aligned with texts order."""
	if not texts:
		return []
	tokenizer, model, torch = _load()
	pairs = [(str(query), str(t)[:4000]) for t in texts]
	out: list[float] = []
	with torch.no_grad():
		for i in range(0, len(pairs), 32):
			batch = pairs[i:i + 32]
			inputs = tokenizer([p[0] for p in batch], [p[1] for p in batch],
							   padding=True, truncation=True, return_tensors='pt')
			logits = model(**inputs).logits
			out.extend(float(v) for v in logits.squeeze(-1).tolist())
	return out


def rerank_results(query: str, results: list[dict]) -> tuple[list[dict], str]:
	"""Sort results by cross-encoder score desc; returns (results, error).
	On any failure returns the original order with the error recorded."""
	if len(results) < 2:
		return results, ''
	try:
		vals = scores(str(query), [str(r.get('text') or '') for r in results])
	except Exception as exc:
		return results, f'{type(exc).__name__}: {str(exc)[:200]}'
	if len(vals) != len(results):
		return results, f'rerank score count mismatch ({len(vals)} != {len(results)})'
	ranked = sorted(zip(results, vals, strict=True), key=lambda rv: -rv[1])
	out = []
	for r, v in ranked:
		entry = dict(r)
		entry['rerank_score'] = round(float(v), 4)
		out.append(entry)
	return out, ''
