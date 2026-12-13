"""SingerTap capability: discover + sync against a fake Singer tap."""
import json
import os
import stat
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from capabilities.singer_tap import SingerTap

FAKE_TAP = '''#!/usr/bin/env python3
import json, sys
if '--discover' in sys.argv:
    print(json.dumps({"streams": [
        {"tap_stream_id": "users", "schema": {"type": "object", "properties": {"id": {"type": "string"}, "email": {"type": "string"}}}},
        {"tap_stream_id": "events", "schema": {"type": "object", "properties": {"id": {"type": "string"}}}},
    ]}))
else:
    print(json.dumps({"type": "SCHEMA", "stream": "users", "schema": {"type": "object"}, "key_properties": ["id"]}))
    print(json.dumps({"type": "RECORD", "stream": "users", "record": {"id": "1", "email": "a@example.com"}}))
    print(json.dumps({"type": "RECORD", "stream": "users", "record": {"id": "2", "email": "b@example.com"}}))
    print(json.dumps({"type": "STATE", "value": {"users": {"since": "2026-12-13"}}}))
    print("not-json-noise", flush=True)
'''


def _fake_tap(tmp_path):
    script = tmp_path / 'tap-fake'
    script.write_text(FAKE_TAP)
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


class TestSingerTap:
    def test_discover_lists_streams(self, tmp_path):
        out = SingerTap().discover(_fake_tap(tmp_path))
        assert out['status'] == 'success'
        assert out['stream_count'] == 2
        assert {s['tap_stream_id'] for s in out['streams']} == {'users', 'events'}

    def test_sync_persists_records_and_state(self, tmp_path, monkeypatch):
        monkeypatch.setenv('THUON_TEST_SYNC_DIR', str(tmp_path))
        import capabilities.singer_tap as mod

        monkeypatch.setattr(mod, '_syncs_dir', lambda: tmp_path / 'syncs')
        out = SingerTap().sync(_fake_tap(tmp_path))
        assert out['status'] == 'success'
        assert out['records'] == 2
        assert out['by_stream'] == {'users': 2}
        assert out['bad_lines'] == 1
        lines = (tmp_path / 'syncs').rglob('users.jsonl')
        records = [json.loads(l) for l in next(lines).read_text().splitlines()]
        assert records[0]['email'] == 'a@example.com'
        state = json.loads(open(out['state_path']).read())
        assert state == {'users': {'since': '2026-12-13'}}

    def test_missing_tap_binary_errors_cleanly(self, tmp_path):
        out = SingerTap().sync(str(tmp_path / 'does-not-exist'))
        assert out['status'] == 'error'
