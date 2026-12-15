# capabilities/narration_edit.py
"""Punch-and-roll narration editing capability (clean-room adaptation).

Record straight through; when you slip, pause and re-read. This finds
every restart against your script, keeps the last good take of each
line, rebuilds pauses from your room tone, and masters to ACX spec —
fully offline (Parakeet ASR via sherpa-onnx, models cached locally).
"""

import json
import time
from pathlib import Path

from core.capability_support import require_text


def _load_script_text(script_path: str, script_text: str) -> str:
	if str(script_text or '').strip():
		return str(script_text)
	require_text(script_path=script_path)
	p = Path(str(script_path)).expanduser()
	if not p.is_file():
		raise FileNotFoundError(f'script file not found: {script_path}')
	return p.read_text(encoding='utf-8', errors='replace')


def _out_dir() -> Path:
	from core.bundle import writable_data_dir

	d = writable_data_dir() / 'exports' / 'narration-edit'
	d.mkdir(parents=True, exist_ok=True)
	return d


class NarrationEditCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def transcribe(self, recording_path: str = '') -> dict:
		require_text(recording_path=recording_path)
		from core.narration_edit import transcribe_file

		result = transcribe_file(str(recording_path))
		return {'status': 'success', 'file': result['file'], 'duration': result['duration'],
				'word_count': len(result['words']), 'words': result['words'][:200]}

	def lines(self, script_path: str = '', script_text: str = '',
			  start_heading: str = '', end_heading: str = '') -> dict:
		from core.narration_edit import parse_script

		text = _load_script_text(script_path, script_text)
		script = parse_script(text, start_heading or None, end_heading or None)
		return {'status': 'success', 'line_count': len(script.lines),
				'word_count': sum(len(ln.tokens) for ln in script.lines),
				'lines': [{'n': i + 1, 'kind': ln.kind, 'text': ln.text} for i, ln in enumerate(script.lines)]}

	def clean(self, recording_path: str = '', script_path: str = '', script_text: str = '',
			  name: str = '', pickups_path: str = '', output: str = 'both') -> dict:
		require_text(recording_path=recording_path)
		from core.narration_edit import (build_edit, master_audio, parse_script, read_mono,
									transcribe_file, write_mp3, write_wav)

		started = time.time()
		script = parse_script(_load_script_text(script_path, script_text))
		audio_paths = [str(recording_path)]
		if str(pickups_path or '').strip():
			audio_paths.append(str(pickups_path))
		# load + join takes with the same joining silence used at edit time
		import numpy as np

		xs, sr, offsets = [], None, []
		total = 0.0
		for pth in audio_paths:
			x, this_sr = read_mono(pth)
			if sr is None:
				sr = this_sr
			elif this_sr != sr:
				from core.narration_edit import resample

				x = resample(x, this_sr, sr)
			if xs:
				xs.append(np.zeros(int(1.0 * sr), dtype=np.float32))
				total += 1.0
			xs.append(x)
			offsets.append(total)
			total += len(x) / sr
		assert sr is not None  # set from the first recording above
		audio = xs[0] if len(xs) == 1 else np.concatenate(xs)

		words: list[dict] = []
		for pth, off in zip(audio_paths, offsets, strict=False):
			tr = transcribe_file(pth)
			words.extend({**w, 'start': w['start'] + off, 'end': w['end'] + off} for w in tr['words'])
		words.sort(key=lambda w: w['start'])

		edit = build_edit(audio, sr, words, script)
		mastered, metrics = master_audio(edit.pop('audio'), sr)
		out_name = str(name or Path(str(recording_path)).stem).strip() or 'chapter'
		out = _out_dir()
		files: dict = {}
		files['wav'] = str(out / f'{out_name}.wav')
		write_wav(files['wav'], mastered, sr)
		fmt = str(output or 'both').lower()
		if fmt in ('both', 'mp3'):
			files['mp3'] = str(out / f'{out_name}.mp3')
			tp = write_mp3(files['mp3'], mastered, sr)
			metrics['mp3_true_peak_db'] = None if tp is None else round(tp, 2)
		summary = {**edit['summary'], 'elapsed_s': round(time.time() - started, 1)}
		report = {'summary': summary, 'metrics': metrics, 'pickups': edit['pickups'],
				  'cuts': edit['cuts'], 'files': files}
		(out / f'{out_name}.report.json').write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
		md = [f'# Narration edit report — {out_name}', '',
			  f"- Recorded {summary['raw_minutes']} min -> edited {summary['edited_minutes']} min",
			  f"- Lines found: {summary['lines_found']}/{summary['lines']}; pickups needed: {len(edit['pickups'])}",
			  f"- Words heard {summary['words_heard']}, cut {summary['words_cut']}",
			  f"- RMS {metrics.get('rms_db')} dB, true peak {metrics.get('true_peak_db')} dB, noise floor {metrics.get('noise_floor_db')} dB",
			  '', '## Pickups']
		for pk in edit['pickups'][:50]:
			md.append(f"- line {pk['line']}: {pk['problem']} — {pk['text'][:120]}")
		(out / f'{out_name}.report.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
		files['report_md'] = str(out / f'{out_name}.report.md')
		files['report_json'] = str(out / f'{out_name}.report.json')
		return {'status': 'success', 'name': out_name, 'files': files,
				'summary': summary, 'metrics': metrics, 'pickups': edit['pickups'][:20]}

	def verify(self, audio_path: str = '', script_path: str = '', script_text: str = '') -> dict:
		require_text(audio_path=audio_path)
		from core.narration_edit import (acx_metrics, align_words, last_take_info, parse_script,
									read_mono, spoken_tokens, transcribe_file)

		script = parse_script(_load_script_text(script_path, script_text))
		tr = transcribe_file(str(audio_path))
		x, sr = read_mono(audio_path)
		hyp: list[str] = []
		hyp_w: list[int] = []
		for wi, w in enumerate(tr['words']):
			for tok in spoken_tokens(w['text']):
				hyp.append(tok)
				hyp_w.append(wi)
		flat: list[str] = []
		sent_of: list[int] = []
		for k, ln in enumerate(script.lines):
			flat.extend(ln.tokens)
			sent_of.extend([k] * len(ln.tokens))
		events, _cost = align_words(hyp, flat)
		info = last_take_info(events, hyp, sent_of)
		kept_by_line: dict[int, list[str]] = {}
		for i, d in enumerate(info):
			if d.get('kept') and d['kind'] != 'ins':
				kept_by_line.setdefault(sent_of[d['pos']], []).append(hyp[i])
		problems = []
		for k, ln in enumerate(script.lines):
			read = kept_by_line.get(k, [])
			if not read:
				problems.append({'line': k + 1, 'problem': 'not found in finished audio', 'text': ln.text})
			elif read != ln.tokens:
				problems.append({'line': k + 1, 'problem': 'differs from script', 'text': ln.text,
								 'read': ' '.join(read)[:160]})
		metrics = acx_metrics(x, sr)
		return {'status': 'success', 'problems': problems, 'metrics': metrics,
				'acx_ok': bool(metrics['rms_ok'] and metrics['peak_ok'] and metrics['noise_ok'])}

	def models(self) -> dict:
		from core.narration_edit import ensure_models, models_dir, models_ready

		ensure_models(log=lambda _m: None)
		return {'status': 'success', 'ready': models_ready(), 'models_dir': str(models_dir())}

	def status(self) -> dict:
		from core.narration_edit import models_ready

		try:
			import sherpa_onnx  # noqa: F401

			sherpa = True
		except Exception:
			sherpa = False
		return {'status': 'success', 'configured': sherpa and models_ready(),
				'sherpa_onnx': sherpa, 'models_ready': models_ready()}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'narration_edit': {'description': 'Automatic punch-and-roll narration editing (offline Parakeet ASR): align the read '
	                'to your script, keep the last good take of every line, rebuild pauses from room '
	                'tone, master to ACX (WAV+MP3+reports). Also verify finished audio against script '
	                '+ ACX specs.',
	 'method': 'clean',
	 'params': [{'name': 'recording_path',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Narration recording (wav/mp3/flac/aiff; retries read straight '
	                            'through)'},
	            {'name': 'script_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Script file (.md/.txt); or pass script_text instead'},
	            {'name': 'script_text',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Script text inline (alternative to script_path)'},
	            {'name': 'name',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Output basename (defaults to recording stem)'},
	            {'name': 'pickups_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional pickups recording appended after the main take'},
	            {'name': 'output',
	             'type': 'str',
	             'required': False,
	             'default': 'both',
	             'description': 'wav | both (wav+mp3)'}],
	 'deps': [],
	 'module': 'capabilities.narration_edit',
	 'class': 'NarrationEditCap',
	 'category': 'content',
	 'builder': True,
	 'effects': 'write'},
}
