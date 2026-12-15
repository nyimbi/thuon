# tests/ci/test_pantry_scan.py
"""Pantry scan cap: photo/text → detected items merged into fridge stock."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))

_CAPTION = ('The fridge shelf holds 2 l of milk, a carton of eggs, '
			'200 g cheese, tomatoes and a bottle of orange juice.')


_VISION_JSON = ('[{"name":"milk","qty":2,"unit":"l"},{"name":"eggs","qty":1,"unit":"pc"},'
				'{"name":"cheese","qty":200,"unit":"g"},{"name":"tomatoes","qty":1,"unit":"pc"},'
				'{"name":"orange juice","qty":1,"unit":"l"}]')


def _cap(tmp_path, describer=None, vision=None):
	from capabilities.pantry_scan import PantryScanCap
	from core.fridge_expiry import FridgeExpiryStore

	return PantryScanCap(
		store=FridgeExpiryStore(db_path=tmp_path / 'fridge.db'),
		describer=describer or (lambda p: _CAPTION),
		vision=vision if vision is not None else (lambda p: _VISION_JSON))


class TestPantryScanCap:
	def test_extract_items_quantities(self, tmp_path):
		from core.pantry_scan import extract_items

		items = {i['name']: i for i in extract_items(_CAPTION)}
		assert items['milk']['qty'] == 2.0 and items['milk']['unit'] == 'l'
		assert items['cheese']['qty'] == 200.0 and items['cheese']['unit'] == 'g'
		assert items['eggs']['qty'] == 1.0
		assert 'tomatoes' in items and 'orange juice' in items
		assert extract_items('An empty shelf.') == []

	def test_scan_photo_merges_into_stock(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.scan_photo(photo_path='/tmp/fridge.jpg', location='fridge',
							 expiry_days='7')
		assert out['status'] == 'success' and out['detected'] >= 4
		stock = {i['name']: i for i in cap._store.list_items()}
		assert stock['milk']['qty'] == 2.0
		exp = (_dt.date.today() + _dt.timedelta(days=7)).isoformat()
		assert stock['milk']['expires_on'] == exp
		# Second scan merges quantities instead of duplicating rows.
		out2 = cap.scan_photo(photo_path='/tmp/fridge.jpg', expiry_days='7')
		merged = [a for a in out2['added'] if a['name'] == 'milk'][0]
		assert merged['merged'] is True and merged['qty'] == 4.0
		assert len(cap._store.list_items()) == len(out['added'])

	def test_scan_text_and_empty(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.scan_text(text='rice 2 kg, eggs x6, coffee')
		assert out['status'] == 'success'
		names = {a['name'] for a in out['added']}
		assert {'rice', 'eggs', 'coffee'} <= names
		empty = cap.scan_text(text='nothing here')
		assert empty['detected'] == 0 and 'no grocery items' in empty['note']

	def test_vision_json_preferred_then_caption_fallback(self, tmp_path):
		# Vision JSON path: items come from the model, even off-lexicon.
		cap = _cap(tmp_path, vision=lambda p: '[{"name":"dragon fruit","qty":3,"unit":"pc"}]')
		out = cap.scan_photo(photo_path='/tmp/x.jpg')
		assert out['extraction'] == 'vision-json' and out['detected'] == 1
		assert out['added'][0]['name'] == 'dragon fruit'
		# Garbage vision output falls back to caption+lexicon.
		cap2 = _cap(tmp_path / 'b', vision=lambda p: 'I can see food maybe')
		out2 = cap2.scan_photo(photo_path='/tmp/x.jpg')
		assert out2['extraction'] == 'caption-lexicon'
		assert out2['detected'] >= 4

	def test_errors(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.scan_photo(photo_path='')['status'] == 'error'
		boom = _cap(tmp_path, vision=lambda p: '',
					describer=lambda p: (_ for _ in ()).throw(OSError('no model')))
		assert boom.scan_photo(photo_path='/tmp/x.jpg')['status'] == 'error'
		assert cap.scan_text(text='')['status'] == 'error'
