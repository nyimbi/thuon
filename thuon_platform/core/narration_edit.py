# core/narration_edit.py
"""Automatic punch-and-roll editing for narration recordings.

Clean-room implementation in Thuon idiom of the punch-and-roll
editing technique (find restarts against the script, keep the last
good take per line, rebuild pauses, master to ACX) — architecture
adapted, no code copied from any existing implementation.

Pipeline: Parakeet ASR (sherpa-onnx, offline) -> word-level DP alignment
to the script (last reading of each word wins) -> edit with rebuilt
pauses from your own room tone -> ACX mastering (level, true-peak
limiter, optional noise reduction) -> WAV + MP3 + reports.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Any
from pathlib import Path

import numpy as np

SR16 = 16000
ASR_NAME = 'sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8'
_RELEASE = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models'
FILLERS = {'uh', 'um', 'erm', 'uhm', 'hmm', 'mm', 'ah', 'er', 'sorry', 'yeah', 'okay', 'ok', 'oops'}
MAX_CELLS = 400_000_000


# ---------------------------------------------------------------- models

def models_dir() -> Path:
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'models' / 'narration_edit'


def _download(url: str, dest: Path, log=print, retries: int = 3) -> None:
	dest.parent.mkdir(parents=True, exist_ok=True)
	part = dest.with_name(dest.name + '.part')
	last_exc: Exception | None = None
	for _attempt in range(retries):
		try:
			req = urllib.request.Request(url, headers={'User-Agent': 'thuon-narration-edit'})
			with urllib.request.urlopen(req, timeout=120) as r, open(part, 'wb') as f:
				total = int(r.headers.get('Content-Length') or 0)
				done = 0
				while True:
					buf = r.read(1 << 20)
					if not buf:
						break
					f.write(buf)
					done += len(buf)
			if total and done != total:
				raise IOError(f'download stopped early ({done} of {total} bytes)')
			part.replace(dest)
			return
		except Exception as exc:  # retry transient network failures
			last_exc = exc
			time.sleep(2)
	raise IOError(f'download failed for {url}: {last_exc}')


def _safe_extract(archive: Path, out_dir: Path) -> None:
	out = out_dir.resolve()
	with tarfile.open(archive, 'r:bz2') as tar:
		for m in tar.getmembers():
			target = (out / m.name).resolve()
			if not str(target).startswith(str(out)) or m.issym() or m.islnk():
				raise IOError(f'refusing suspicious path {m.name!r}')
			if m.isdir():
				target.mkdir(parents=True, exist_ok=True)
			elif m.isfile():
				target.parent.mkdir(parents=True, exist_ok=True)
				src = tar.extractfile(m)
				assert src is not None  # regular file member guaranteed by isfile()
				with open(target, 'wb') as f:
					while True:
						buf = src.read(1 << 20)
						if not buf:
							break
						f.write(buf)


def ensure_models(log=print) -> dict:
	root = models_dir()
	root.mkdir(parents=True, exist_ok=True)
	vad = root / 'silero_vad.onnx'
	if not vad.is_file():
		log(f'Fetching voice activity model into {root}')
		_download(f'{_RELEASE}/silero_vad.onnx', vad, log)
	asr_dir = root / ASR_NAME
	needed = ('encoder.int8.onnx', 'decoder.int8.onnx', 'joiner.int8.onnx', 'tokens.txt')
	if not all((asr_dir / f).is_file() for f in needed):
		log('Fetching Parakeet speech model (about 480 MB, once)')
		archive = root / f'{ASR_NAME}.tar.bz2'
		if not archive.is_file():
			_download(f'{_RELEASE}/{ASR_NAME}.tar.bz2', archive, log)
		log('  unpacking ...')
		_safe_extract(archive, root)
		missing = [f for f in needed if not (asr_dir / f).is_file()]
		if missing:
			raise IOError(f'model archive missing {missing}; delete {archive} and retry')
		archive.unlink()
	return {'asr_dir': asr_dir, 'vad': vad}


def models_ready() -> bool:
	root = models_dir()
	return (root / 'silero_vad.onnx').is_file() and all(
		(root / ASR_NAME / f).is_file()
		for f in ('encoder.int8.onnx', 'decoder.int8.onnx', 'joiner.int8.onnx', 'tokens.txt'))


# ---------------------------------------------------------------- audio

def read_mono(path: str | Path):
	import soundfile as sf

	try:
		data, sr = sf.read(str(path), dtype='float32', always_2d=True)
		if data.shape[1] == 1:
			return np.ascontiguousarray(data[:, 0]), int(sr)
		return data.mean(axis=1, dtype=np.float32), int(sr)
	except Exception as e:
		if not shutil.which('ffmpeg'):
			raise RuntimeError(f"can't read {path}: {e}") from e
		sr = 48000
		r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(sr),
							'-f', 'f32le', 'pipe:1'], capture_output=True)
		if r.returncode != 0 or not r.stdout:
			raise RuntimeError(f"can't read {path}: {r.stderr.decode(errors='replace').strip()[-300:]}") from e
		return np.frombuffer(r.stdout, dtype='<f4').astype(np.float32), sr


def resample(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
	if sr_from == sr_to:
		return x
	from fractions import Fraction

	from scipy.signal import resample_poly

	f = Fraction(sr_to, sr_from)
	return resample_poly(x, f.numerator, f.denominator).astype(np.float32)


BLOCK = 1 << 20


def rms_db(z: np.ndarray) -> float:
	if len(z) == 0:
		return -120.0
	total = 0.0
	for a in range(0, len(z), BLOCK):
		seg = z[a:a + BLOCK].astype(np.float64)
		total += float(np.dot(seg, seg))
	return float(10 * np.log10(total / len(z) + 1e-24))


def frame_db(x: np.ndarray, sr: int, hop_s: float = 0.005):
	hop = max(1, int(hop_s * sr))
	n = len(x) // hop
	out = np.empty(n, dtype=np.float32)
	step = max(1, (1 << 22) // hop)
	for a in range(0, n, step):
		b = min(n, a + step)
		fr = x[a * hop:b * hop].reshape(b - a, hop).astype(np.float64)
		np.square(fr, out=fr)
		out[a:b] = 10 * np.log10(fr.mean(axis=1) + 1e-20)
	if n:
		out = np.maximum(out, np.concatenate([out[1:], out[-1:]]))
	return out, hop


def _true_abs_blocks(y: np.ndarray, block: int):
	from scipy.signal import resample_poly

	pad = 64
	for a in range(0, len(y), block):
		lo, n = max(0, a - pad), min(block, len(y) - a)
		o = np.abs(resample_poly(y[lo:min(len(y), a + block + pad)].astype(np.float64), 4, 1))
		yield a, o.reshape(-1, 4).max(axis=1)[a - lo:a - lo + n]


def true_peak_db(y: np.ndarray) -> float:
	peak = 0.0
	for _a, m in _true_abs_blocks(y, BLOCK):
		if len(m):
			peak = max(peak, float(m.max()))
	return float(20 * np.log10(peak + 1e-12))


def noise_floor_db(y: np.ndarray, sr: int, win_s: float = 0.5) -> float:
	w = int(win_s * sr)
	if len(y) < w * 2:
		return rms_db(y)
	least = np.inf
	for s in range(0, len(y) - w, w // 2):
		seg = y[s:s + w].astype(np.float64)
		least = min(least, float(np.dot(seg, seg)))
	return float(10 * np.log10(least / w + 1e-24))


# ---------------------------------------------------------------- ASR

class Recognizer:
	def __init__(self, threads: int = 2):
		import sherpa_onnx

		paths = ensure_models(log=lambda _m: None)
		d = paths['asr_dir']
		self._so = sherpa_onnx
		self._vad_model = str(paths['vad'])
		self.rec = sherpa_onnx.OfflineRecognizer.from_transducer(
			encoder=str(d / 'encoder.int8.onnx'), decoder=str(d / 'decoder.int8.onnx'),
			joiner=str(d / 'joiner.int8.onnx'), tokens=str(d / 'tokens.txt'),
			num_threads=max(1, int(threads or 2)), model_type='nemo_transducer')

	def vad(self, x16: np.ndarray) -> list[tuple[int, int]]:
		so = self._so
		cfg = so.VadModelConfig(
			silero_vad=so.SileroVadModelConfig(model=self._vad_model, threshold=0.5,
											   min_silence_duration=0.3, min_speech_duration=0.2,
											   max_speech_duration=25),
			sample_rate=SR16, num_threads=1)
		vad = so.VoiceActivityDetector(cfg, buffer_size_in_seconds=120)
		segs: list[tuple[int, int]] = []

		def drain():
			while not vad.empty():
				s = vad.front
				segs.append((int(s.start), int(s.start + len(s.samples))))
				vad.pop()

		for i in range(0, len(x16), 512):
			vad.accept_waveform(x16[i:i + 512])
			drain()
		vad.flush()
		drain()
		return segs

	def decode(self, x16: np.ndarray, a: int, b: int) -> list[dict]:
		a0, b0 = max(0, a - 3200), min(len(x16), b + 3200)
		st = self.rec.create_stream()
		st.accept_waveform(SR16, x16[a0:b0])
		self.rec.decode_stream(st)
		r = st.result
		toks, ts = list(r.tokens), list(r.timestamps)
		durs = list(getattr(r, 'durations', []) or [])
		off = a0 / SR16
		words: list[dict] = []
		boundary = False
		for i, tok in enumerate(toks):
			raw = tok.replace('▁', ' ')
			text = raw.strip()
			if not text:
				boundary = boundary or bool(raw)
				continue
			start = off + ts[i]
			end = start + (durs[i] if len(durs) == len(toks) and durs[i] > 0 else 0.0)
			punct = not any(c.isalnum() for c in text)
			starts_word = raw.startswith(' ') or boundary or not words
			boundary = False
			if starts_word and not punct:
				words.append({'text': text, 'start': start, 'end': end})
			elif words:
				words[-1]['text'] += text
				if not punct:
					words[-1]['end'] = max(words[-1]['end'], end)
		for i, w in enumerate(words):
			if w['end'] <= w['start']:
				nxt = words[i + 1]['start'] if i + 1 < len(words) else b / SR16
				w['end'] = min(nxt, w['start'] + 0.6, b / SR16 + 0.1)
		return [w for w in words if any(c.isalnum() for c in w['text'])]


def _transcript_cache_dir() -> Path:
	from core.bundle import writable_data_dir

	d = writable_data_dir() / 'cache' / 'narration_edit'
	d.mkdir(parents=True, exist_ok=True)
	return d


def _file_key(path: Path) -> str:
	h = hashlib.sha1(f'{path.stat().st_size}:{ASR_NAME}'.encode())
	with open(path, 'rb') as f:
		h.update(f.read(1 << 20))
		if path.stat().st_size > 2 << 20:
			f.seek(-(1 << 20), 2)
			h.update(f.read(1 << 20))
	return h.hexdigest()[:16]


def transcribe_file(path: str | Path, recognizer=None, log=print) -> dict:
	"""Word timings for one recording file (cached by content key)."""
	p = Path(path)
	cache_file = _transcript_cache_dir() / f'{p.stem}-{_file_key(p)}.words.json'
	if cache_file.is_file():
		return json.loads(cache_file.read_text(encoding='utf-8'))
	x, sr = read_mono(p)
	x16 = resample(x, sr, SR16)
	rec = recognizer or Recognizer()
	segs = rec.vad(x16)
	# merge segments into <=20s chunks with <1.2s gaps (short phrases alone decode empty)
	chunks: list[tuple[int, int]] = []
	for a, b in segs:
		if chunks and a - chunks[-1][1] < 1.2 * SR16 and b - chunks[-1][0] < 20 * SR16:
			chunks[-1] = (chunks[-1][0], b)
		else:
			chunks.append((a, b))
	words: list[dict] = []
	for a, b in chunks:
		ws = rec.decode(x16, a, b)
		if not ws:
			ws = rec.decode(x16, a, b)  # one retry: chunk-boundary drops happen
		words.extend(ws)
		log(f'  chunk {a / SR16:.0f}-{b / SR16:.0f}s: {len(ws)} words')
	words.sort(key=lambda w: w['start'])
	out = {'file': str(p), 'duration': round(len(x) / sr, 3),
		   'words': [{'text': w['text'], 'start': round(w['start'], 3), 'end': round(w['end'], 3)} for w in words]}
	cache_file.write_text(json.dumps(out), encoding='utf-8')
	return out


# ---------------------------------------------------------------- text

_TOKEN_RE = re.compile(r"[a-z0-9']+")
_CURRENCY = {'$': 'dollars', '€': 'euros', '£': 'pounds'}


def _num_word(s: str) -> str:
	from num2words import num2words

	s = s.replace(',', '')
	try:
		return num2words(float(s)) if '.' in s else num2words(int(s))
	except (ValueError, OverflowError):
		return s


def spoken_tokens(text: str) -> list[str]:
	"""Normalize text to spoken-form word tokens (numbers expanded)."""
	t = str(text or '').lower()
	t = t.replace('’', "'").replace('‘', "'")
	t = re.sub(r'(\d[\d,]*(?:\.\d+)?)\s?%', lambda m: _num_word(m.group(1)) + ' percent', t)
	t = re.sub(r'([$€£])\s*(\d[\d,]*(?:\.\d+)?)', lambda m: f" {_num_word(m.group(2))} {_CURRENCY[m.group(1)]} ", t)
	t = re.sub(r'\b(\d[\d,]*(?:\.\d+)?)\b',
			   lambda m: _num_word(m.group(1)) if not (len(m.group(1).replace(',', '')) == 4
													  and 1000 <= int(m.group(1).replace(',', '')) <= 2099) else m.group(1), t)
	toks = []
	for tok in _TOKEN_RE.findall(t):
		tok = tok.strip("'")
		if tok:
			toks.append(tok)
	return toks


@dataclass
class ScriptLine:
	text: str
	tokens: list[str]
	kind: str = 'body'        # heading | body
	para_break_before: bool = False


@dataclass
class Script:
	lines: list[ScriptLine] = field(default_factory=list)


def parse_script(text: str, start: str | None = None, end: str | None = None) -> Script:
	"""Markdown/text manuscript -> read lines. Headings (#) are their own
	lines; blank lines mark paragraph breaks. start/end select a section
	by heading substring (start inclusive, end exclusive)."""
	raw_lines: list[ScriptLine] = []
	para_break = True
	for raw in str(text or '').splitlines():
		stripped = raw.strip()
		if not stripped:
			para_break = True
			continue
		if stripped.startswith('#'):
			raw_lines.append(ScriptLine(text=stripped.lstrip('#').strip(),
										tokens=spoken_tokens(stripped.lstrip('#')),
										kind='heading', para_break_before=para_break))
		else:
			raw_lines.append(ScriptLine(text=stripped, tokens=spoken_tokens(stripped),
										kind='body', para_break_before=para_break))
		para_break = False
	if start:
		needle = str(start).lower()
		idx = next((i for i, ln in enumerate(raw_lines)
					if ln.kind == 'heading' and needle in ln.text.lower()), None)
		if idx is None:
			raise ValueError(f'start heading not found: {start!r}')
		raw_lines = raw_lines[idx:]
	if end:
		needle = str(end).lower()
		cut = next((i for i, ln in enumerate(raw_lines[1:], 1)
					if ln.kind == 'heading' and needle in ln.text.lower()), None)
		if cut is not None:
			raw_lines = raw_lines[:cut]
	return Script(lines=[ln for ln in raw_lines if ln.tokens])


# ---------------------------------------------------------------- alignment

def _lev1(a: str, b: str) -> bool:
	if len(a) > len(b):
		a, b = b, a
	if len(b) - len(a) > 1:
		return False
	i = 0
	while i < len(a) and a[i] == b[i]:
		i += 1
	if len(a) == len(b):
		return a[i + 1:] == b[i + 1:]
	return a[i:] == b[i + 1:]


def _near(a: str, b: str) -> bool:
	if a == b or a.rstrip('s') == b.rstrip('s'):
		return True
	return min(len(a), len(b)) >= 5 and _lev1(a, b)


@dataclass
class AlignCosts:
	near: int = 3
	insert: int = 10
	insert_filler: int = 4
	delete: int = 10
	substitute: int = 11


def align_words(hyp: list[str], script: list[str], costs: AlignCosts | None = None):
	"""Word-level DP alignment. Returns (events, cost) where events are
	('match'|'sub'|'ins', hyp_idx, script_idx) / ('del', script_idx).
	Tie-breaking prefers diagonal moves, so repeated phrases align their
	LAST reading to the script and earlier readings become insertions.
	"""
	c = costs or AlignCosts()
	N, M = len(hyp), len(script)
	if (N + 1) * (M + 1) > MAX_CELLS:
		raise ValueError(f'too big to align in one piece ({N} spoken x {M} script words); split the job')
	# vocabulary cost matrix (exact / near / substitute)
	svocab = {w: i for i, w in enumerate(sorted(set(script)))}
	hvocab = {w: i for i, w in enumerate(sorted(set(hyp)))}
	cm = np.full((len(hvocab), len(svocab)), c.substitute, dtype=np.int32)
	by_len: dict[int, list[str]] = {}
	by_stem: dict[str, list[str]] = {}
	for w in svocab:
		by_len.setdefault(len(w), []).append(w)
		by_stem.setdefault(w.rstrip('s'), []).append(w)
	for h, hi in hvocab.items():
		cands = set(by_stem.get(h.rstrip('s'), ()))
		if len(h) >= 4:
			for L in (len(h) - 1, len(h), len(h) + 1):
				cands.update(by_len.get(L, ()))
		for w in cands:
			if w == h:
				cm[hi, svocab[w]] = 0
			elif _near(h, w):
				cm[hi, svocab[w]] = c.near
		if h in svocab:
			cm[hi, svocab[h]] = 0
	sid = np.array([svocab[w] for w in script], dtype=np.int32)
	hid = np.array([hvocab[w] for w in hyp], dtype=np.int32)
	filler = np.array([w in FILLERS for w in hyp], dtype=bool)

	D = np.empty((N + 1, M + 1), dtype=np.int32)
	D[0] = np.arange(M + 1, dtype=np.int32) * c.delete
	arange_m = np.arange(M + 1, dtype=np.int32)
	for i in range(1, N + 1):
		prev = D[i - 1]
		ins_cost = c.insert_filler if filler[i - 1] else c.insert
		row = prev + ins_cost
		diag = np.empty(M + 1, dtype=np.int32)
		diag[0] = 10**9
		diag[1:] = prev[:-1] + cm[hid[i - 1]][sid]
		np.minimum(row, diag, out=row)
		# deletion closure within the row (cummin trick), int64 headroom
		row64 = row.astype(np.int64)
		closed = np.minimum.accumulate(row64 - c.delete * arange_m) + c.delete * arange_m
		D[i] = closed.astype(np.int32)

	events: list[tuple] = []
	i, j = N, M
	while i > 0 or j > 0:
		if i > 0 and j > 0:
			sub = int(cm[hid[i - 1], sid[j - 1]])
			if int(D[i, j]) == int(D[i - 1, j - 1]) + sub:
				events.append(('match' if sub == 0 else 'sub', i - 1, j - 1))
				i -= 1
				j -= 1
				continue
		if i > 0 and j >= 0:
			ins = c.insert_filler if filler[i - 1] else c.insert
			# insertion may sit on top of a deletion-closed row value; accept
			# when consistent with the diagonal-preferred walk
			if int(D[i, j]) == int(D[i - 1, j]) + ins or j == 0:
				events.append(('ins', i - 1, j))
				i -= 1
				continue
		# deletion
		events.append(('del', j - 1))
		j -= 1
	events.reverse()
	return events, int(D[N, M]) / 10.0


def last_take_info(events, hyp: list[str], sent_of: list[int]) -> list[dict]:
	"""One dict per hyp token: kind/pos kept+why under last-reading-wins.

	Insertions between two kept neighbours of the same line (run <= 2,
	non-filler) survive as ad-libs; everything else unkept is a cut.
	"""
	n = len(hyp)
	info: list[dict | None] = [None] * n
	for e in events:
		if e[0] in ('match', 'sub'):
			info[e[1]] = {'kind': e[0], 'pos': e[2]}
		elif e[0] == 'ins':
			info[e[1]] = {'kind': 'ins', 'pos': e[2]}
	filled: list[dict] = [d if d is not None else {'kind': 'ins', 'pos': 0} for d in info]
	winner: dict[int, int] = {}
	for idx, d in enumerate(filled):
		if d['kind'] != 'ins':
			winner[d['pos']] = idx
	for idx, d in enumerate(filled):
		if d['kind'] != 'ins':
			d['kept'] = winner[d['pos']] == idx
			d['why'] = None if d['kept'] else 're-read later'
	i = 0
	while i < n:
		if filled[i]['kind'] != 'ins':
			i += 1
			continue
		j = i
		while j < n and filled[j]['kind'] == 'ins':
			j += 1
		prev = filled[i - 1] if i > 0 else None
		nxt = filled[j] if j < n else None
		ok = (prev is not None and nxt is not None and prev.get('kept') and nxt.get('kept')
			  and prev['kind'] != 'ins' and nxt['kind'] != 'ins'
			  and sent_of[prev['pos']] == sent_of[nxt['pos']]
			  and nxt['pos'] > prev['pos'] and j - i <= 2)
		for g in range(i, j):
			filler = hyp[g] in FILLERS
			filled[g]['kept'] = bool(ok and not filler)
			if filled[g]['kept']:
				filled[g]['why'] = None
			elif filler:
				filled[g]['why'] = 'filler'
			elif prev is None or nxt is None:
				filled[g]['why'] = 'outside the text'
			elif not (prev.get('kept') and nxt.get('kept')):
				filled[g]['why'] = 're-read later'
			elif sent_of[prev['pos']] != sent_of[nxt['pos']]:
				filled[g]['why'] = 'between lines'
			else:
				filled[g]['why'] = 'aside'
		i = j
	return filled


# ---------------------------------------------------------------- edit + master

def _room_tone(x: np.ndarray, sr: int, words: list[dict], seconds: float = 1.0) -> np.ndarray:
	db, hop = frame_db(x, sr, 0.01)
	busy = np.zeros(len(db), bool)
	for w in words:
		a, b = int(w['start'] * sr / hop), int(w['end'] * sr / hop) + 1
		busy[max(0, a):min(len(db), b)] = True
	quiet = db[(~busy) & (db > -90)]
	n = int(seconds * sr)
	if not len(quiet) or not (~busy).any():
		return np.zeros(n, dtype=np.float32)
	floor = float(np.percentile(quiet, 20))
	gate = floor + 6
	best_start, best_len = 0, 0
	run_start, run_len = None, 0
	for idx, is_quiet in enumerate((db < gate) & (~busy)):
		if is_quiet:
			if run_start is None:
				run_start, run_len = idx, 0
			run_len += 1
			if run_len > best_len:
				best_len, best_start = run_len, run_start
		else:
			run_start, run_len = None, 0
	start = best_start * hop
	seg = x[start:start + n]
	if len(seg) < n:
		seg = np.concatenate([seg, np.zeros(n - len(seg), dtype=np.float32)])
	return seg.astype(np.float32)


def _loop_tone(bed: np.ndarray, n: int, sr: int) -> np.ndarray:
	if n <= 0:
		return np.zeros(0, dtype=np.float32)
	if len(bed) == 0:
		return np.zeros(n, dtype=np.float32)
	xf = min(int(0.02 * sr), len(bed) // 2)
	out = bed.copy()
	while len(out) < n:
		if xf:
			ramp = (np.sin(np.linspace(0, np.pi / 2, xf)) ** 2).astype(np.float32)
			out = np.concatenate([out[:-xf], out[-xf:] * ramp[::-1] + bed[:xf] * ramp, bed[xf:]])
		else:
			out = np.concatenate([out, bed])
	return out[:n].astype(np.float32)


def build_edit(x: np.ndarray, sr: int, words: list[dict], script: Script) -> dict:
	"""Align + render. Returns audio + summary + pickups + cuts + edl."""
	hyp: list[str] = []
	hyp_w: list[int] = []
	for wi, w in enumerate(words):
		for tok in spoken_tokens(w['text']):
			hyp.append(tok)
			hyp_w.append(wi)
	if not hyp:
		raise ValueError('no speech was recognized in the recording')
	flat: list[str] = []
	sent_of: list[int] = []
	line_start: list[int] = []
	for k, ln in enumerate(script.lines):
		line_start.append(len(flat))
		flat.extend(ln.tokens)
		sent_of.extend([k] * len(ln.tokens))

	events, cost = align_words(hyp, flat)
	info = last_take_info(events, hyp, sent_of)
	kept_words = sorted({hyp_w[i] for i, d in enumerate(info) if d.get('kept')})
	if not kept_words:
		raise ValueError('nothing in the recording matched the script; check the script section')

	# pieces: runs of consecutive kept words
	pieces: list[list[int]] = []
	for wi in kept_words:
		if pieces and wi == pieces[-1][-1] + 1:
			pieces[-1].append(wi)
		else:
			pieces.append([wi])

	# script line index per kept word (majority/first kept token of the word)
	first_pos: dict[int, int] = {}
	for i, d in enumerate(info):
		if d.get('kept') and d['kind'] != 'ins':
			first_pos.setdefault(hyp_w[i], d['pos'])

	def line_of(word_idx: int) -> int:
		pos = first_pos.get(word_idx)
		return sent_of[pos] if pos is not None else -1

	bed = _room_tone(x, sr, words)

	def gap_target(wa: int, wb: int) -> float:
		ka, kb = line_of(wa), line_of(wb)
		if ka < 0 or kb < 0 or ka == kb:
			return 0.25
		a, b = script.lines[ka], script.lines[kb]
		if a.kind == 'heading':
			return 1.2
		if b.kind == 'heading' or b.para_break_before:
			return 1.2
		return 0.7

	xf = int(0.008 * sr)
	ramp = (np.sin(np.linspace(0, np.pi / 2, xf)) ** 2).astype(np.float32)
	segments: list[tuple[str, Any]] = [('tone', 1.5)]
	rendered_len = 0.0

	def add_span(a_s: float, b_s: float, note: str) -> None:
		nonlocal rendered_len
		a, b = int(a_s * sr), int(b_s * sr)
		if b - a >= 3 * xf:
			segments.append(('span', (a, b, note)))
			rendered_len += (b - a) / sr

	for pi, piece in enumerate(pieces):
		start_s = max(0.0, words[piece[0]]['start'] - 0.03)
		end_s = min(len(x) / sr, words[piece[-1]]['end'] + 0.04)
		if pi == 0:
			add_span(start_s, end_s, 'start')
			continue
		prev_word = pieces[pi - 1][-1]
		consecutive = piece[0] == prev_word + 1
		natural_gap = words[piece[0]]['start'] - words[prev_word]['end']
		if consecutive and natural_gap <= 2.5:
			# keep the reader's own pause: extend previous span by replacing
			# the gap segment approach — simplest: span from prev piece end region
			segments.append(('tone', 0.0))  # placeholder removed below
			segments.pop()
			add_span(words[prev_word]['end'] + 0.04, end_s, 'natural')
			# NOTE: previous span ended at prev end+0.04; this span starts there,
			# crossfade joins them seamlessly.
			continue
		gap = gap_target(prev_word, piece[0])
		segments.append(('tone', gap))
		add_span(start_s, end_s, 'cut')
	segments.append(('tone', 3.0))

	# render with crossfades
	parts: list[np.ndarray] = []
	for kind, arg in segments:
		if kind == 'tone':
			n = int(round(float(arg) * sr))
			if n < 3 * xf:
				continue
			parts.append(_loop_tone(bed, n, sr))
		else:
			a, b, _note = arg
			if b - a >= 3 * xf:
				parts.append(x[a:b].copy())
	if not parts:
		raise ValueError('edit produced no audio')
	total = sum(len(p) for p in parts) - xf * (len(parts) - 1)
	y = np.zeros(total, dtype=np.float32)
	pos = 0
	for idx, p in enumerate(parts):
		seg = p.copy()
		if idx > 0:
			seg[:xf] *= ramp
		if idx < len(parts) - 1:
			seg[-xf:] *= ramp[::-1]
		y[pos:pos + len(seg)] += seg
		pos += len(seg) - xf

	# pickups: lines whose kept reading differs materially from script
	pickups = []
	kept_by_line: dict[int, list[str]] = {}
	for i, d in enumerate(info):
		if d.get('kept') and d['kind'] != 'ins':
			kept_by_line.setdefault(sent_of[d['pos']], []).append(hyp[i])
	for k, ln in enumerate(script.lines):
		read = kept_by_line.get(k, [])
		if not read:
			pickups.append({'line': k + 1, 'text': ln.text, 'problem': 'not found in the recording'})
			continue
		sm = difflib.SequenceMatcher(None, ln.tokens, read, autojunk=False)
		problems = []
		for tag, i1, i2, j1, j2 in sm.get_opcodes():
			if tag == 'equal':
				continue
			A, B = ln.tokens[i1:i2], read[j1:j2]
			if ' '.join(A).replace(' ', '') == ' '.join(B).replace(' ', ''):
				continue
			if len(A) == len(B) and all(_near(p, q) for p, q in zip(A, B, strict=True)):
				continue
			problems.append(f"{tag}: script {' '.join(A)!r} read {' '.join(B)!r}")
		if problems:
			pickups.append({'line': k + 1, 'text': ln.text, 'problem': '; '.join(problems)})
	cuts = []
	run: list[int] = []
	kept_set = set(kept_words)
	for wi in list(range(len(words))) + [None]:
		if wi is not None and wi not in kept_set:
			run.append(wi)
			continue
		if run:
			whys = sorted({str(info[i].get('why')) for i in range(len(hyp)) if hyp_w[i] in run and info[i].get('why')})
			cuts.append({'raw': words[run[0]]['start'], 'words': ' '.join(words[w]['text'] for w in run),
						 'why': ', '.join(whys) or 'cut'})
		run = []
	summary = {
		'raw_minutes': round(len(x) / sr / 60, 2), 'edited_minutes': round(len(y) / sr / 60, 2),
		'lines': len(script.lines),
		'lines_found': sum(1 for k in range(len(script.lines)) if kept_by_line.get(k)),
		'words_heard': len(words), 'words_cut': len(words) - len(kept_set),
		'alignment_cost': cost,
	}
	return {'audio': y, 'sr': sr, 'summary': summary, 'pickups': pickups, 'cuts': cuts,
			'kept_words': len(kept_set)}


def master_audio(y: np.ndarray, sr: int, log=print) -> tuple[np.ndarray, dict]:
	"""ACX mastering: high-pass, gentle compression, spectral noise gate
	when the floor needs it, RMS level to -20 dB under a look-ahead
	true-peak limiter at -3.5 dB."""
	from scipy.ndimage import minimum_filter1d, uniform_filter1d
	from scipy.signal import butter, sosfilt

	# noise gate first (before compression lifts the floor)
	floor = noise_floor_db(y, sr)
	reduced = 0.0
	if floor > -62.0:
		try:
			y = _spectral_gate(y, sr)
			reduced = 12.0
			log(f'  noise floor was {floor:.1f} dB: spectral gate applied')
		except Exception as exc:
			log(f'  noise reduction skipped ({exc})')

	# high-pass, blockwise with carried filter state
	sos = np.asarray(butter(2, 70, btype='highpass', fs=sr, output='sos'))
	zi = np.zeros((sos.shape[0], 2))
	hp = np.empty_like(y)
	for a in range(0, len(y), BLOCK):
		seg, zi = sosfilt(sos, y[a:a + BLOCK], zi=zi)
		hp[a:a + len(seg)] = seg
	y = hp

	# gentle compression on frame RMS (10 ms hop)
	db, hop = frame_db(y, sr, 0.01)
	over = np.maximum(0.0, db - (-26.0))
	target = -over * 0.5
	a_att = float(np.exp(-hop / (sr * 0.010)))
	a_rel = float(np.exp(-hop / (sr * 0.150)))
	g = np.empty_like(target)
	cur = 0.0
	for i, tval in enumerate(target):
		a = a_att if tval < cur else a_rel
		cur = a * cur + (1 - a) * tval
		g[i] = cur
	centers = np.arange(len(g)) * hop + hop // 2
	comp = np.empty_like(y)
	for a in range(0, len(y), BLOCK):
		b = min(len(y), a + BLOCK)
		comp[a:b] = y[a:b] * (10 ** (np.interp(np.arange(a, b), centers, g) / 20)).astype(np.float32)
	y = comp

	# level + look-ahead limiter on true-peak magnitude
	def _apply(gain: float, out: np.ndarray | None = None):
		mag = _true_abs(y * np.float32(gain))
		L = max(1, int(sr * 0.006))
		ceil = 10 ** (-3.5 / 20)
		pad = 3 * L
		total = 0.0
		res = out if out is not None else np.empty_like(y)
		for a in range(0, len(y), BLOCK):
			lo, hi = max(0, a - pad), min(len(y), a + BLOCK + pad)
			z = y[lo:hi] * np.float32(gain)
			gg = np.minimum(1.0, ceil / (mag[lo:hi] + 1e-12)).astype(np.float32)
			gg = uniform_filter1d(minimum_filter1d(gg, size=2 * L + 1), size=L + 1)
			seg = (z * gg)[a - lo:a - lo + min(BLOCK, len(y) - a)]
			total += float(np.dot(seg.astype(np.float64), seg.astype(np.float64)))
			res[a:a + len(seg)] = seg
		return res, total

	gain = 1.0
	for _ in range(10):
		_tmp, total = _apply(gain)
		cur = 10 * np.log10(total / max(1, len(y)) + 1e-24)
		err = -20.0 - cur
		if abs(err) < 0.05:
			break
		gain *= 10 ** (err / 20)
	out, _t = _apply(gain)
	over = true_peak_db(out) - (-3.5)
	if over > 0.02:
		out = out * np.float32(10 ** (-over / 20))
	metrics = acx_metrics(out, sr)
	metrics['noise_reduction_db'] = reduced
	return out, metrics


def _true_abs(y: np.ndarray) -> np.ndarray:
	out = np.empty(len(y), dtype=np.float32)
	for a, m in _true_abs_blocks(y, BLOCK):
		out[a:a + len(m)] = m
	return out


def _spectral_gate(y: np.ndarray, sr: int, reduce_db: float = 12.0) -> np.ndarray:
	"""Simple spectral gate: profile from the quietest 20% of frames,
	per-bin gains floored at -reduce_db, time-smoothed. In-place copy out."""
	from scipy.ndimage import uniform_filter1d
	from scipy.signal import istft, stft

	n = 2048 if sr >= 44100 else 1024
	_f, _t, Z = stft(y, fs=sr, window='hann', nperseg=n, noverlap=n - n // 4)
	mag = np.abs(Z)
	frame_rms = np.sqrt((mag ** 2).mean(axis=0) + 1e-24)
	thresh_db = np.percentile(20 * np.log10(frame_rms + 1e-12), 20)
	quiet = (20 * np.log10(frame_rms + 1e-12)) <= thresh_db + 3
	if quiet.sum() < 4:
		return y
	profile = mag[:, quiet].mean(axis=1, keepdims=True)
	floor_gain = 10 ** (-reduce_db / 20)
	gains = np.clip(1.0 - 1.5 * profile / (mag + 1e-12), floor_gain, 1.0)
	gains = uniform_filter1d(gains, size=5, axis=1)
	_t2, z = istft(Z * gains, fs=sr, window='hann', nperseg=n, noverlap=n - n // 4)
	out = np.zeros_like(y)
	out[:min(len(y), len(z))] = z[:min(len(y), len(z))]
	return out.astype(np.float32)


def acx_metrics(y: np.ndarray, sr: int) -> dict:
	rms = rms_db(y)
	tp = true_peak_db(y)
	peak = float(max(np.max(np.abs(y)) if len(y) else 0.0, 1e-12))
	nf = noise_floor_db(y, sr)
	return {'rms_db': round(rms, 1), 'true_peak_db': round(tp, 2),
			'sample_peak_db': round(20 * np.log10(peak), 2),
			'noise_floor_db': round(nf, 1),
			'rms_ok': bool(-23 <= rms <= -18), 'peak_ok': bool(tp <= -3),
			'noise_ok': bool(nf < -60)}


def write_wav(path: str | Path, y: np.ndarray, sr: int, subtype: str = 'PCM_16') -> None:
	import soundfile as sf

	rng = np.random.default_rng(0)
	with sf.SoundFile(str(path), 'w', sr, 1, subtype=subtype) as f:
		for a in range(0, len(y), BLOCK):
			z = y[a:a + BLOCK].astype(np.float32)
			if subtype == 'PCM_16':
				z = z + (rng.random(len(z), dtype=np.float32) - rng.random(len(z), dtype=np.float32)) / 32768
			f.write(np.clip(z, -1, 1))


def write_mp3(path: str | Path, y: np.ndarray, sr: int, kbps: int = 192, out_sr: int = 44100,
			  ceiling_db: float = -3.5) -> float | None:
	z = resample(y, sr, out_sr)
	tp: float | None = None
	for _ in range(3):
		_encode_mp3(path, z, kbps, out_sr)
		try:
			import soundfile as sf

			data, _sr = sf.read(str(path), dtype='float32')
			tp = true_peak_db(np.ascontiguousarray(data[:, 0] if data.ndim > 1 else data))
		except Exception:
			return None
		if tp <= ceiling_db:
			break
		z = z * np.float32(10 ** ((ceiling_db - tp - 0.05) / 20))
	return tp


def _encode_mp3(path: str | Path, z: np.ndarray, kbps: int, out_sr: int) -> None:
	try:
		import lameenc

		enc = lameenc.Encoder()
		enc.set_bit_rate(int(kbps))
		enc.set_in_sample_rate(int(out_sr))
		enc.set_channels(1)
		enc.set_quality(2)
		with open(path, 'wb') as f:
			for a in range(0, len(z), BLOCK):
				pcm = (np.clip(z[a:a + BLOCK], -1, 1) * 32767).astype('<i2')
				f.write(bytes(enc.encode(pcm.tobytes())))
			f.write(bytes(enc.flush()))
		return
	except ImportError:
		pass
	if not shutil.which('ffmpeg'):
		raise RuntimeError("MP3 export needs 'lameenc' or ffmpeg on PATH")
	import tempfile

	with tempfile.TemporaryDirectory() as d:
		tmp = Path(d) / 'x.wav'
		import soundfile as sf

		with sf.SoundFile(str(tmp), 'w', out_sr, 1, subtype='PCM_16') as f:
			for a in range(0, len(z), BLOCK):
				f.write((np.clip(z[a:a + BLOCK], -1, 1) * 32767).astype('<i2'))
		subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(tmp), '-c:a', 'libmp3lame',
						'-b:a', f'{kbps}k', str(path)], check=True)
