# tests/ci/test_core_nodes_untested.py
"""Tests for formerly-untested pipeline node caps (grandfather shrink).

Covers the code_node, loop_items, merge_items and wait_node caps.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


class TestCodeNode:
	def test_python_success_and_input(self):
		from capabilities.core_nodes import CodeNodeCap

		out = CodeNodeCap().run(code='output = input["x"] * 2',
								input=json.dumps({'x': 21}))
		assert out['status'] == 'success' and out['output'] == 42

	def test_python_rejections(self):
		from capabilities.core_nodes import CodeNodeCap

		cap = CodeNodeCap()
		assert 'imports are not allowed' in cap.run(code='import os')['error']
		assert 'private/dunder' in cap.run(code='output = x.__class__')['error']
		assert 'syntax error' in cap.run(code='def broken(:')['error']

	def test_runtime_error_and_language_guards(self):
		from capabilities.core_nodes import CodeNodeCap

		cap = CodeNodeCap()
		assert cap.run(code='output = 1 / 0')['status'] == 'error'
		assert 'unsupported code language' in cap.run(
			code='x', language='cobol')['error']
		js = cap.run(code='const x = require("fs")', language='javascript')
		assert 'forbid require' in js['error']


class TestLoopItems:
	def test_batches_page_through(self):
		from capabilities.core_nodes import LoopItemsCap

		cap = LoopItemsCap()
		items = json.dumps([10, 20, 30, 40, 50])
		p1 = cap.batch(items=items, batch_size=2, from_index=0)
		assert p1['items'] == [10, 20]
		assert p1['batch_count'] == 3 and p1['done'] is False
		p2 = cap.batch(items=items, batch_size=2, from_index=p1['next_index'])
		assert p2['items'] == [30, 40] and p2['batch_index'] == 1
		p3 = cap.batch(items=items, batch_size=2, from_index=p2['next_index'])
		assert p3['items'] == [50] and p3['done'] is True

	def test_empty_and_scalar_items(self):
		from capabilities.core_nodes import LoopItemsCap

		out = LoopItemsCap().batch(items='', batch_size=5)
		assert out['items'] == [] and out['batch_count'] == 0 and out['done'] is True


class TestMergeItems:
	def test_append_mode(self):
		from capabilities.core_nodes import MergeItemsCap

		out = MergeItemsCap().combine(a='[1, 2]', b='[3]', mode='append')
		assert out['items'] == [1, 2, 3] and out['count'] == 3

	def test_combine_by_position(self):
		from capabilities.core_nodes import MergeItemsCap

		out = MergeItemsCap().combine(
			a=json.dumps([{'a': 1, 'shared': 'left'}]),
			b=json.dumps([{'b': 2, 'shared': 'right'}]), mode='combine')
		assert out['items'] == [{'a': 1, 'b': 2, 'shared': 'right'}]

	def test_dedupe_by_key_and_bad_mode(self):
		from capabilities.core_nodes import MergeItemsCap

		cap = MergeItemsCap()
		out = cap.combine(a=json.dumps([{'id': 1}, {'id': 2}]),
						  b=json.dumps([{'id': 2}, {'id': 3}]),
						  mode='dedupe', key='id')
		assert [i['id'] for i in out['items']] == [1, 2, 3]
		assert cap.combine(mode='shuffle')['status'] == 'error'


class TestWaitNode:
	def test_zero_and_small_waits(self):
		from capabilities.core_nodes import WaitNodeCap

		cap = WaitNodeCap()
		assert cap.pause(seconds=0) == {'status': 'success', 'waited_s': 0.0}
		assert cap.pause(seconds=0.01)['waited_s'] == 0.01
		# Negative clamps to zero rather than sleeping backwards.
		assert cap.pause(seconds=-5)['waited_s'] == 0.0
