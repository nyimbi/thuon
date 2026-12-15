# tests/ci/test_reading_queue.py
"""Reading queue cap: dedupe, triage order, lifecycle, bookmark import."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.reading_queue import ReadingQueueCap
	from core.reading_queue import ReadingQueueStore

	return ReadingQueueCap(store=ReadingQueueStore(db_path=tmp_path / 'reading.db'))


class TestReadingQueueCap:
	def test_add_dedupes_by_url(self, tmp_path):
		cap = _cap(tmp_path)
		a = cap.add_item(url='https://example.com/a', title='A')
		assert a['status'] == 'success' and a['duplicate'] is False
		b = cap.add_item(url='https://example.com/a', title='A again')
		assert b['duplicate'] is True and b['item']['id'] == a['item']['id']
		assert cap.stats()['total'] == 1

	def test_next_up_priority_then_age(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_item(url='https://e.com/low', priority='5')
		cap.add_item(url='https://e.com/high', priority='1')
		cap.add_item(url='https://e.com/mid', priority='3')
		top = cap.next_up(limit='3')
		assert [i['url'] for i in top['items']] == [
			'https://e.com/high', 'https://e.com/mid', 'https://e.com/low']

	def test_lifecycle_timestamps(self, tmp_path):
		cap = _cap(tmp_path)
		item = cap.add_item(url='https://e.com/x')['item']
		reading = cap.set_status(item_id=item['id'], status='reading')
		assert reading['item']['started_at'] is not None
		done = cap.set_status(item_id=item['id'], status='done')
		assert done['item']['finished_at'] is not None
		assert cap.next_up()['count'] == 0
		stats = cap.stats()
		assert stats['by_status']['done'] == 1 and stats['done_last_7d'] == 1
		assert cap.set_status(item_id=item['id'], status='lost')['status'] == 'error'
		assert cap.set_status(item_id='nope', status='done')['status'] == 'error'

	def test_import_bookmarks_dedupes(self, tmp_path):
		cap = _cap(tmp_path)
		data = {'roots': {'bookmark_bar': {'type': 'folder', 'name': 'Bar', 'children': [
			{'type': 'url', 'name': 'One', 'url': 'https://e.com/1'},
			{'type': 'url', 'name': 'Two', 'url': 'https://e.com/2'},
			{'type': 'url', 'name': 'Local', 'url': 'file:///etc/passwd'},
		]}}}
		p = tmp_path / 'Bookmarks'
		p.write_text(json.dumps(data), encoding='utf-8')
		out = cap.import_bookmarks(file_path=str(p))
		assert out['status'] == 'success' and out['parsed'] == 2 and out['added'] == 2
		again = cap.import_bookmarks(file_path=str(p))
		assert again['added'] == 0 and again['skipped_duplicates'] == 2
		assert cap.import_bookmarks(file_path=str(tmp_path / 'missing'))[
			'status'] == 'error'

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_item(url='ftp://x')['status'] == 'error'
		assert cap.add_item(url='example.com/no-scheme')['status'] == 'error'
		assert cap.add_item(url='https://e.com/x', est_minutes='soon')[
			'status'] == 'error'
