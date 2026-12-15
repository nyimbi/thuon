# capabilities/image_index.py
"""Image indexing capability: OCR+metadata sidecars into the KB and
CLIP visual embeddings for text->image and image->image search."""

import re
import time
from pathlib import Path

from core.capability_support import clamp, require_text
from core.image_index import RASTER_SUFFIXES


class ImageIndexCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def index_image(self, file_path: str = '', label: str = 'images', caption: str = 'true') -> dict:
		require_text(file_path=file_path)
		path = Path(str(file_path)).expanduser()
		if not path.is_file():
			return {'status': 'error', 'error': f'image file not found: {file_path}'}
		from core.company_profile import get_company_profile
		from core.image_index import process_image, slug_for

		label_slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(label or 'images').lower()).strip('-') or 'images'
		rel = f'{label_slug}/images/{slug_for(path)}.md'
		want_caption = str(caption or 'true').strip().lower() not in ('false', '0', 'no')
		return process_image(path, get_company_profile(), rel, caption=want_caption)

	def index_directory(self, path: str = '', label: str = 'images', limit: int = 0,
						dry_run: str = 'false', caption: str = 'false') -> dict:
		require_text(path=path)
		root = Path(str(path)).expanduser()
		if not root.is_dir():
			return {'status': 'error', 'error': f'directory not found: {root}'}
		files = sorted(f for f in root.rglob('*')
					   if f.is_file() and f.suffix.lower() in RASTER_SUFFIXES)
		matched = len(files)
		cap_n = int(limit or 0)
		if cap_n > 0:
			files = files[:cap_n]
		if str(dry_run or 'false').strip().lower() in ('true', '1', 'yes'):
			return {'status': 'success', 'dry_run': True, 'matched': matched, 'selected': len(files)}
		from core.company_profile import get_company_profile
		from core.image_index import process_image, slug_for

		profile = get_company_profile()
		label_slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(label or 'images').lower()).strip('-') or 'images'
		started = time.time()
		indexed = 0
		chunks = 0
		failures: list[dict] = []
		for f in files:
			target = profile.profile_dir / 'imports' / label_slug / 'images' / f'{slug_for(f)}.md'
			if target.exists():
				continue
			try:
				want_caption = str(caption or 'false').strip().lower() in ('true', '1', 'yes')
				res = process_image(f, profile, f'{label_slug}/images/{slug_for(f)}.md', caption=want_caption)
				indexed += 1
				chunks += int(res.get('chunks_added') or 0)
			except Exception as exc:
				failures.append({'file': str(f), 'error': str(exc)[:150]})
		return {'status': 'success', 'matched': matched, 'selected': len(files),
				'indexed': indexed, 'chunks_added': chunks, 'failed': len(failures),
				'failures_sample': failures[:10], 'elapsed_s': round(time.time() - started, 1)}

	def search_images(self, query: str = '', top_k: int = 10) -> dict:
		require_text(query=query)
		from core.image_index import search_by_text

		try:
			hits = search_by_text(str(query), top_k=int(clamp(top_k, 1, 100, default=10)))
		except Exception as exc:
			return {'status': 'error', 'error': f'image search failed ({type(exc).__name__}): {str(exc)[:300]}'}
		return {'status': 'success', 'query': str(query), 'results': hits, 'count': len(hits)}

	def search_similar(self, file_path: str = '', top_k: int = 10) -> dict:
		require_text(file_path=file_path)
		path = Path(str(file_path)).expanduser()
		if not path.is_file():
			return {'status': 'error', 'error': f'image file not found: {file_path}'}
		from core.image_index import search_by_image

		try:
			hits = search_by_image(path, top_k=int(clamp(top_k, 1, 100, default=10)))
		except Exception as exc:
			return {'status': 'error', 'error': f'image search failed ({type(exc).__name__}): {str(exc)[:300]}'}
		return {'status': 'success', 'query_image': str(path), 'results': hits, 'count': len(hits)}

	def status(self) -> dict:
		import shutil

		from core.image_index import CLIP_MODEL_ID, clip_loaded, count, resolve_vision_model

		try:
			indexed = count()
		except Exception:
			indexed = None
		return {'status': 'success', 'configured': True,
				'tesseract': shutil.which('tesseract') is not None,
				'clip_model': CLIP_MODEL_ID, 'clip_loaded': clip_loaded(),
				'vision_model': resolve_vision_model(),
				'images_indexed': indexed}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'image_index': {'description': 'Index images/drawings: OCR + metadata sidecars into the KB (text-searchable) and '
	                'CLIP visual embeddings for semantic image search (text->image and image->image).',
	 'method': 'index_image',
	 'params': [{'name': 'file_path',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Image file to index (png/jpg/gif/webp/bmp/tif/svg)'},
	            {'name': 'label',
	             'type': 'str',
	             'required': False,
	             'default': 'images',
	             'description': 'Import label under company/imports/<label>/images/'},
	            {'name': 'caption',
	             'type': 'str',
	             'required': False,
	             'default': 'true',
	             'description': 'true = vision-caption the image into its sidecar (qwen2.5vl:3b, '
	                            '~20s/image); false = OCR+CLIP only'}],
	 'deps': [],
	 'module': 'capabilities.image_index',
	 'class': 'ImageIndexCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'write'},
}
