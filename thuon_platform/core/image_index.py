# core/image_index.py
"""Image indexing: OCR text + metadata sidecars (BM25/text-vector searchable)
plus CLIP image embeddings in a vec0 table (visual similarity search).

Storage stays in the same single SQLite file as text vectors
(vectors.sqlite3): table vectors_img(sha, source, path, embedding FLOAT[512])
alongside vectors_vec (384-dim text). Embedder: OpenAI CLIP ViT-B/32 via
transformers (one-time ~600MB download, then fully local). OCR via the
tesseract binary when present (best-effort, never fatal).
"""

from __future__ import annotations

import hashlib
import re
import shutil
import sqlite3
import subprocess
import threading
from pathlib import Path

IMAGE_DIM = 512
CLIP_MODEL_ID = 'openai/clip-vit-base-patch32'
RASTER_SUFFIXES = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.tif', '.tiff'}

_LOCK = threading.Lock()
_clip = None
_clip_lock = threading.Lock()


def _load_clip():
	global _clip
	if _clip is None:
		with _clip_lock:
			if _clip is None:
				import torch
				from transformers import CLIPModel, CLIPProcessor

				model = CLIPModel.from_pretrained(CLIP_MODEL_ID)
				model.eval()
				processor = CLIPProcessor.from_pretrained(CLIP_MODEL_ID)
				_clip = (model, processor, torch)
	return _clip


def clip_loaded() -> bool:
	return _clip is not None


def _normalize(vec: list[float]) -> list[float]:
	import numpy as np

	arr = np.array(vec, dtype=np.float32)
	norm = float(np.linalg.norm(arr)) or 1.0
	return (arr / norm).tolist()


def embed_image_file(path: str | Path) -> list[float]:
	import torch
	from PIL import Image

	model, processor, _torch = _load_clip()
	with Image.open(str(path)) as img:
		rgb = img.convert('RGB')
		inputs = processor(images=rgb, return_tensors='pt')  # pyrefly: ignore[unexpected-keyword]
	with torch.no_grad():
		# Manual projection path: forward() validates both modalities and
		# get_image_features() return type varies across transformers
		# versions; vision_model + visual_projection is stable.
		pooled = model.vision_model(pixel_values=inputs['pixel_values']).pooler_output
		embeds = model.visual_projection(pooled)
	return _normalize(embeds[0].tolist())


def embed_text_clip(text: str) -> list[float]:
	import torch

	model, processor, _torch = _load_clip()
	inputs = processor(text=[str(text)[:1000]], return_tensors='pt', padding=True)  # pyrefly: ignore[unexpected-keyword]
	with torch.no_grad():
		pooled = model.text_model(input_ids=inputs['input_ids'],
								  attention_mask=inputs.get('attention_mask')).pooler_output
		embeds = model.text_projection(pooled)
	return _normalize(embeds[0].tolist())


CAPTION_PROMPT = ('Describe this image for indexing: what kind of diagram/photo it is, '
                  'the main elements and labels, and any text visible. Be factual and concise (max 80 words).')

DEFAULT_VISION_MODEL = 'qwen2.5vl:3b'


def resolve_vision_model() -> str:
    """First pulled vision model among env override, settings
    ollama.vision_model, and the qwen2.5vl:3b default (small, tested)."""
    import os as _os

    candidates: list[str] = []
    env_model = str(_os.environ.get('THUON_VISION_MODEL') or '').strip()
    if env_model:
        candidates.append(env_model)
    try:
        from core.settings_manager import get_settings

        configured = str(get_settings().get_setting('ollama.vision_model', '') or '').strip()
        if configured:
            candidates.append(configured)
    except Exception:
        pass
    candidates.append(DEFAULT_VISION_MODEL)
    try:
        import requests as _rq

        from core.settings_manager import get_settings

        endpoint = str(get_settings().get_setting('ollama.endpoint', 'http://localhost:11434')).rstrip('/')
        tags = _rq.get(endpoint + '/api/tags', timeout=3).json()
        pulled = [str(m.get('name') or '') for m in (tags.get('models') or [])]
        for cand in candidates:
            if cand in pulled or any(p == cand or p.startswith(cand + ':') or cand.startswith(p + ':') for p in pulled):
                return cand
    except Exception:
        pass
    return candidates[0]


def caption_image(path: str | Path, model_name: str = '') -> str:
    """Vision caption via Ollama (qwen2.5vl default). Raises on failure —
    callers record and continue (OCR/CLIP still index the image)."""
    from core.ai_engine import OllamaVisionModel

    model = OllamaVisionModel(model_name=str(model_name or resolve_vision_model()))
    return str(model.analyze_image(str(path), CAPTION_PROMPT) or '').strip()


def ocr_image(path: str | Path) -> str:
	if shutil.which('tesseract') is None:
		return ''
	try:
		proc = subprocess.run(['tesseract', str(path), 'stdout'], capture_output=True, text=True, timeout=60)
		return (proc.stdout or '').strip()
	except Exception:
		return ''


def image_meta(path: str | Path) -> dict:
	meta: dict = {}
	try:
		from PIL import Image

		with Image.open(str(path)) as img:
			meta = {'width': img.width, 'height': img.height, 'format': img.format or ''}
	except Exception:
		pass
	return meta


def _img_pg_mode() -> bool:
	import os as _os

	if _os.environ.get('THUON_VECTOR_DB') or _os.environ.get('THUON_DATA_DIR') \
			or _os.environ.get('THUON_CHAT_DATA_DIR'):
		return False
	from core.pg_runtime import pg_enabled

	return pg_enabled()


def _pg_connect_img():
	import psycopg

	from core.pg_runtime import get_pg_runtime

	from typing import Any, cast

	conn = psycopg.connect(get_pg_runtime().uri())
	with conn.cursor() as cur:
		cur.execute('CREATE EXTENSION IF NOT EXISTS vector')
		cur.execute(cast(Any,
			f'CREATE TABLE IF NOT EXISTS image_vectors (sha TEXT PRIMARY KEY, '
			f'source TEXT, path TEXT, embedding vector({IMAGE_DIM}))'))
	conn.commit()
	return conn


def _import_legacy_images() -> None:
	"""One-time copy of vec0 vectors_img rows (embeddings reused)."""
	from core.vector_store import db_path

	legacy = db_path()
	if not legacy.exists():
		return
	conn = _pg_connect_img()
	try:
		with conn.cursor() as cur:
			cur.execute('SELECT COUNT(*) FROM image_vectors')
			row = cur.fetchone()
			if row and int(row[0]) > 0:
				return
		import sqlite_vec

		sconn = sqlite3.connect(str(legacy), check_same_thread=False)
		sconn.enable_load_extension(True)
		sqlite_vec.load(sconn)
		sconn.enable_load_extension(False)
		try:
			rows = sconn.execute('SELECT sha, source, path, embedding FROM vectors_img').fetchall()
		except sqlite3.Error:
			return
		finally:
			sconn.close()
		import numpy as np

		migrated = []
		for sha, source, path, blob in rows:
			try:
				vec = np.frombuffer(bytes(blob), dtype=np.float32)[:IMAGE_DIM].tolist()
			except (TypeError, ValueError):
				continue
			if len(vec) == IMAGE_DIM:
				migrated.append((sha, source, path, _vec_literal(_normalize(vec))))
		with conn.cursor() as cur:
			cur.executemany(
				'INSERT INTO image_vectors (sha, source, path, embedding) VALUES (%s, %s, %s, %s::vector) '
				'ON CONFLICT (sha) DO NOTHING',
				migrated)
		conn.commit()
	finally:
		conn.close()


def _connect_img() -> sqlite3.Connection:
	import sqlite_vec

	from core.vector_store import db_path

	path = db_path()
	path.parent.mkdir(parents=True, exist_ok=True)
	conn = sqlite3.connect(str(path), check_same_thread=False)
	conn.enable_load_extension(True)
	sqlite_vec.load(conn)
	conn.enable_load_extension(False)
	conn.execute(
		f'CREATE VIRTUAL TABLE IF NOT EXISTS vectors_img USING vec0('
		f'sha TEXT PRIMARY KEY, source TEXT, path TEXT, embedding FLOAT[{IMAGE_DIM}])'
	)
	return conn


def _file_sha(path: Path) -> str:
	return hashlib.sha1(path.read_bytes()).hexdigest()


def _vec_literal(vec: list[float]) -> str:
	return '[' + ','.join(repr(float(v)) for v in vec) + ']'


def add_image_vector(path: str | Path, source: str = '') -> bool:
	"""Embed + insert one image (sha-deduped). Returns True if newly added."""
	p = Path(path)
	sha = _file_sha(p)
	if _img_pg_mode():
		_import_legacy_images()
		with _LOCK, _pg_connect_img() as conn, conn.cursor() as cur:
			cur.execute('SELECT 1 FROM image_vectors WHERE sha = %s', (sha,))
			if cur.fetchone():
				return False
			vec = embed_image_file(p)
			if len(vec) != IMAGE_DIM:
				raise ValueError(f'CLIP embedding dim {len(vec)} != store dim {IMAGE_DIM}')
			cur.execute(
				'INSERT INTO image_vectors (sha, source, path, embedding) VALUES (%s, %s, %s, %s::vector)',
				(sha, str(source or p.name), str(p), _vec_literal(_normalize(vec))))
			conn.commit()
		return True
	with _LOCK, _connect_img() as conn:
		exists = conn.execute('SELECT 1 FROM vectors_img WHERE sha = ?', (sha,)).fetchone()
		if exists:
			return False
		vec = embed_image_file(p)
		if len(vec) != IMAGE_DIM:
			raise ValueError(f'CLIP embedding dim {len(vec)} != store dim {IMAGE_DIM}')
		conn.execute('INSERT INTO vectors_img (sha, source, path, embedding) VALUES (?, ?, ?, ?)',
					 (sha, str(source or p.name), str(p), _vec_literal(vec)))
	return True


def _search_vec(vec: list[float], top_k: int) -> list[dict]:
	k = max(1, int(top_k or 10))
	if _img_pg_mode():
		_import_legacy_images()
		with _pg_connect_img() as conn, conn.cursor() as cur:
			cur.execute(
				'SELECT sha, source, path, 1 - (embedding <=> %s::vector) AS score '
				'FROM image_vectors ORDER BY embedding <=> %s::vector LIMIT %s',
				(_vec_literal(_normalize(vec)), _vec_literal(_normalize(vec)), k))
			rows = cur.fetchall()
		return [{'path': path, 'source': source,
				 'score': max(-1.0, min(1.0, float(score or 0.0))), 'sha': sha}
				for sha, source, path, score in rows]
	with _connect_img() as conn:
		rows = conn.execute(
			'SELECT sha, source, path, distance FROM vectors_img '
			'WHERE embedding MATCH ? AND k = ? ORDER BY distance',
			(_vec_literal(_normalize(vec)), k)).fetchall()
	return [{'path': path, 'source': source, 'score': max(-1.0, min(1.0, 1.0 - float(d or 0.0) ** 2 / 2.0)),
			 'sha': sha} for sha, source, path, d in rows]


def search_by_text(query: str, top_k: int = 10) -> list[dict]:
	return _search_vec(embed_text_clip(str(query)), top_k)


def search_by_image(path: str | Path, top_k: int = 10) -> list[dict]:
	return _search_vec(embed_image_file(path), top_k)


def count() -> int:
	if _img_pg_mode():
		_import_legacy_images()
		with _pg_connect_img() as conn, conn.cursor() as cur:
			cur.execute('SELECT COUNT(*) FROM image_vectors')
			row = cur.fetchone()
			return int(row[0]) if row else 0
	with _connect_img() as conn:
		return int(conn.execute('SELECT COUNT(*) FROM vectors_img').fetchone()[0])


def slug_for(path: Path) -> str:
	stem = re.sub(r'[^A-Za-z0-9_-]+', '-', path.stem.lower()).strip('-')[:48] or 'image'
	return f"{stem}-{_file_sha(path)[:8]}"


def process_image(path: str | Path, profile, rel_target: str, caption: bool = False) -> dict:
	"""Full per-image pipeline: OCR (+ optional vision caption) +
	metadata sidecar into the KB (BM25 + text vectors), plus CLIP
	vector. Never raises for OCR/caption/CLIP failures — they are
	recorded in the result. Captioning costs ~20s/image with the
	default small VL model, so bulk callers leave it off."""
	p = Path(path)
	result: dict = {'status': 'success', 'path': str(p), 'clip_indexed': False}
	meta = image_meta(p)
	result.update({k: meta[k] for k in ('width', 'height', 'format') if k in meta})
	ocr = ''
	if p.suffix.lower() == '.svg':
		try:
			xml = p.read_text(encoding='utf-8', errors='replace')
			parts = re.findall(r'<text[^>]*>([^<]+)</text>', xml) + re.findall(r'<title>([^<]+)</title>', xml)
			ocr = ' '.join(t.strip() for t in parts if t.strip())
		except Exception as exc:
			result['ocr_error'] = str(exc)[:200]
	else:
		try:
			ocr = ocr_image(p)
		except Exception as exc:
			result['ocr_error'] = str(exc)[:200]
	result['ocr_chars'] = len(ocr)
	caption_text = ''
	if caption and p.suffix.lower() != '.svg':
		try:
			caption_text = caption_image(p)
			result['caption_model'] = resolve_vision_model()
		except Exception as exc:
			result['caption_error'] = f'{type(exc).__name__}: {str(exc)[:200]}'
	result['caption_chars'] = len(caption_text)
	tokens = ' '.join(re.findall(r'[A-Za-z0-9]+', p.stem))
	content = (f'# {p.name}\n\nSource: {p}\nType: image '
			   f"{meta.get('width', '?')}x{meta.get('height', '?')} {meta.get('format', '')}\n\n"
			   f'## OCR text\n{ocr or "(no text detected)"}\n\n'
			   + (f'## Caption\n{caption_text}\n\n' if caption_text else '')
			   + f'## Filename\n{tokens}\n')
	ingested = profile.ingest_document(rel_target, content)
	result['chunks_added'] = ingested.get('chunks_added', 0)
	result['sidecar'] = ingested.get('clip_file')
	try:
		result['clip_indexed'] = add_image_vector(p, source=f'body:{rel_target}')
	except Exception as exc:
		result['clip_error'] = f'{type(exc).__name__}: {str(exc)[:200]}'
	return result
