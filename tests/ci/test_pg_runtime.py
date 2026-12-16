# tests/ci/test_pg_runtime.py
"""Phase 1 embedded-Postgres: runtime lifecycle, llm_budgets dual-mode
store, and multi-process concurrent writers (the motivation for the
migration). PG tests use the session server + per-test DB fixtures in
conftest.py; SQLite-mode tests need no server."""

import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(
	os.environ.get('THUON_POSTGRES', '').strip().lower() in ('off', '0', 'false', 'no'),
	reason='THUON_POSTGRES=off')


class TestPgRuntime:
	def test_server_starts_and_vector_extension(self, pg_runtime):
		import psycopg

		with psycopg.connect(pg_runtime.uri()) as conn, conn.cursor() as cur:
			cur.execute('SELECT version()')
			assert 'PostgreSQL' in cur.fetchone()[0]
			cur.execute('CREATE EXTENSION IF NOT EXISTS vector')
			cur.execute("SELECT '[1,2,3]'::vector <-> '[1,2,4]'::vector")
			assert cur.fetchone()[0] is not None

	def test_kill_switch(self, monkeypatch):
		from core.pg_runtime import pg_enabled

		monkeypatch.setenv('THUON_POSTGRES', 'off')
		assert pg_enabled() is False

	def test_concurrent_process_writers(self, pg_runtime, pg_uri, tmp_path):
		"""Two subprocesses write the same table at once; no loss, and
		the shared server keeps running for the parent process."""
		import psycopg

		with psycopg.connect(pg_uri, autocommit=True) as conn:
			conn.execute('CREATE TABLE hits (who text, n int)')
		script = (
			'import psycopg, sys, time\n'
			'uri, who = sys.argv[1], sys.argv[2]\n'
			'with psycopg.connect(uri, autocommit=True) as c:\n'
			'    for i in range(25):\n'
			'        c.execute("INSERT INTO hits VALUES (%s, %s)", (who, i))\n'
			'        time.sleep(0.02)\n'
		)
		script_path = tmp_path / 'writer.py'
		script_path.write_text(script)
		procs = [subprocess.Popen([sys.executable, str(script_path), pg_uri, who],
								  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
				 for who in ('A', 'B')]
		for p in procs:
			_, err = p.communicate(timeout=180)
			assert p.returncode == 0, err
		with psycopg.connect(pg_uri) as conn, conn.cursor() as cur:
			cur.execute('SELECT who, COUNT(*) FROM hits GROUP BY who ORDER BY who')
			assert cur.fetchall() == [('A', 25), ('B', 25)]


class TestLlmBudgetsPgMode:
	def test_pg_crud(self, pg_uri):
		from core.llm_budgets import LlmBudgetStore

		store = LlmBudgetStore(pg_uri=pg_uri)
		assert store._pg is True
		store.set_budget('chat', 1000)
		store.set_budget('chat', 2000)  # upsert
		assert store.budget_for('chat') == 2000
		assert store.budget_for('missing') is None
		rows = store.budgets()
		assert len(rows) == 1 and rows[0]['capability'] == 'chat'

	def test_kb_pg_parity_and_persistence(self, pg_uri, tmp_path):
		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		text1 = 'Alpha beta gamma delta. ' * 30
		text2 = 'Epsilon zeta eta theta iota kappa. ' * 30

		def exercise(pipe):
			r1 = pipe.ingest_text(text1, source='doc-a.md')
			pipe.ingest_text('Omega sigma tau upsilon phi chi psi. ' * 30,
							 source='doc-b.md')
			pipe.ingest_text('Radiation astronomy telescope orbit satellite. ' * 30,
							 source='doc-c.md')
			r2 = pipe.ingest_text(text1, source='doc-a.md')  # dedupe
			r3 = pipe.ingest_text(text2, source='doc-a.md')  # supersedes v1
			results = pipe.search('epsilon zeta', top_k=3)
			return r1, r2, r3, results

		pg_pipe = KnowledgeIngestionPipeline(pg_uri=pg_uri)
		r1, r2, r3, results = exercise(pg_pipe)
		assert r1['chunks_added'] >= 1 and r2['status'] == 'duplicate'
		assert r3['superseded'] >= 1
		assert results and results[0]['source'] == 'doc-a.md'

		sqlite_pipe = KnowledgeIngestionPipeline(store_path=str(tmp_path / 'kb.json'))
		s1, s2, s3, sresults = exercise(sqlite_pipe)
		assert (s1['chunks_added'], s3['superseded']) == (r1['chunks_added'], r3['superseded'])
		assert len(sresults) == len(results)

		# Persistence: fresh PG instance loads the same chunks.
		fresh = KnowledgeIngestionPipeline(pg_uri=pg_uri)
		assert fresh.chunk_count == pg_pipe.chunk_count
		assert fresh.active_chunks()[0]['text'] == pg_pipe.active_chunks()[0]['text']

		fresh.clear()
		assert KnowledgeIngestionPipeline(pg_uri=pg_uri).chunk_count == 0

	def test_kb_pg_legacy_import(self, pg_uri, tmp_path):
		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		store = str(tmp_path / '_company_kb.json')
		legacy = KnowledgeIngestionPipeline(store_path=store)
		legacy.ingest_text('Legacy import sentence one. ' * 20, source='legacy.md')
		legacy.ingest_text('Completely different zebra content here. ' * 20,
						   source='other.md')
		legacy.ingest_text('Third unrelated tractor manual excerpt. ' * 20,
						   source='third.md')
		expected = legacy.chunk_count
		assert expected >= 1

		# First PG start with the same store_path imports the SQLite rows.
		pg_pipe = KnowledgeIngestionPipeline(store_path=store, pg_uri=pg_uri)
		assert pg_pipe.chunk_count == expected
		assert pg_pipe.search('legacy import')[0]['source'] == 'legacy.md'

	def test_vector_pg_parity(self, pg_uri, tmp_path):
		from core.vector_store import VectorStore

		def fake_embed(texts):
			out = []
			for t in texts:
				low = str(t).lower()
				out.append([low.count('car'), low.count('insurance'),
							low.count('recipe'), len(low) % 7])
			return out

		texts = ['car insurance policy', 'pasta recipe steps', 'car accident claim']
		metas = [{'source': 'a.md'}, {'source': 'b.md'}, {'source': 'a.md'}]

		pg_store = VectorStore(pg_uri=pg_uri, embedder=fake_embed, dim=4)
		assert pg_store._pg is True
		added = pg_store.add(texts, metas)
		assert added == {'added': 3, 'skipped': 0}
		assert pg_store.add(texts, metas) == {'added': 0, 'skipped': 3}
		assert pg_store.count() == 3
		pg_hits = pg_store.search('car insurance', top_k=2)
		pg_filtered = pg_store.search('car', top_k=5, source_substring='a.md')

		sqlite_store = VectorStore(tmp_path / 'v.sqlite3', embedder=fake_embed, dim=4)
		sqlite_store.add(texts, metas)
		sqlite_hits = sqlite_store.search('car insurance', top_k=2)
		assert [h['text'] for h in pg_hits] == [h['text'] for h in sqlite_hits]
		for a, b in zip(pg_hits, sqlite_hits, strict=False):
			assert abs(a['score'] - b['score']) < 1e-6
		assert {h['metadata']['source'] for h in pg_filtered} == {'a.md'}

		keep = pg_store.shas() - {pg_hits[0]['id']}
		assert pg_store.delete_missing(keep) == 1
		assert pg_store.count() == 2

	def test_vector_pg_legacy_import(self, pg_uri, tmp_path):
		from core.vector_store import VectorStore

		def fake_embed(texts):
			return [[float(len(str(t))), 1.0, 0.0, 0.5] for t in texts]

		legacy = VectorStore(tmp_path / 'vectors.sqlite3', embedder=fake_embed, dim=4)
		legacy.add(['alpha doc', 'beta doc'],
				   [{'source': 'a.md'}, {'source': 'b.md'}])
		assert legacy.count() == 2

		# PG store pointed at the same legacy file imports stored vectors.
		pg_store = VectorStore(path=tmp_path / 'vectors.sqlite3',
							   pg_uri=pg_uri, embedder=fake_embed, dim=4)
		# pg_uri mode is not the production-default import path; import via
		# the explicit helper to prove vec0 decoding works.
		imported = pg_store._import_legacy_sqlite()
		assert imported == 2
		assert pg_store.count() == 2
		assert pg_store.search('alpha doc', top_k=1)

	def test_jobstore_pg_parity(self, pg_uri, tmp_path):
		from core.job_scheduler import JobStore

		def exercise(store):
			job = store.create('proj', 'nightly', 'capability', 'demo',
							   {'x': 1}, 'daily:02:30')
			assert job is not None and job['enabled'] is True
			assert job['params'] == {'x': 1}
			assert store.get(job['id'])['name'] == 'nightly'
			assert any(j['id'] == job['id'] for j in store.list('proj'))
			assert any(j['id'] == job['id'] for j in store.due_jobs(now=job['next_run_at']))
			updated = store.update(job['id'], enabled=False)
			assert updated['enabled'] is False
			assert store.due_jobs(now=job['next_run_at'] + 10**9) == []
			recorded = store.record_run(job['id'], 'success')
			assert recorded['last_status'] == 'success'
			assert store.delete(job['id']) is True
			assert store.get(job['id']) is None
			return job['id']

		pg_store = JobStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(JobStore(db_path=tmp_path / 'jobs.db'))

	def test_jobstore_pg_legacy_import(self, pg_uri, tmp_path):
		from core.job_scheduler import JobStore

		legacy = JobStore(db_path=tmp_path / 'jobs.db')
		legacy.create('proj', 'legacy-job', 'builtin', 'demo', {}, 'every:1h')
		expected = legacy.list()
		assert len(expected) == 1

		pg_store = JobStore(db_path=tmp_path / 'jobs.db', pg_uri=pg_uri)
		# pg_uri mode is not the default-import path; explicit helper proves decode.
		assert pg_store._import_legacy_sqlite() == 1
		rows = pg_store.list()
		assert rows[0]['name'] == 'legacy-job' and rows[0]['enabled'] is True

	def test_chatstore_pg_parity(self, pg_uri, tmp_path):
		from core.chat_store import ChatStore

		def exercise(store):
			p = store.create_project('Demo', 'instructions')
			c = store.create_conversation(p['id'], '')
			store.append_message(c['id'], 'user', 'hello there')
			store.append_message(c['id'], 'assistant', 'hi yourself')
			conv = store.get_conversation(c['id'])
			assert len(conv['messages']) == 2
			assert conv['title'] == 'hello there'
			art = store.add_artifact(p['id'], 'document', 'T', 'body')
			assert store.get_artifact(art['id'])['content'] == 'body'
			store.record_ollama_usage({'model': 'm', 'cloud': False,
									   'prompt_eval_count': 10, 'eval_count': 5,
									   'prompt_eval_duration': 100000000,
									   'total_duration': 200000000})
			stats = store.ollama_usage_stats()
			assert stats['events'] == 1 and stats['prompt_tokens'] == 10
			assert stats['by_model'][0]['model'] == 'm'
			for i in range(3):
				store.record_capability_run('demo_cap', {'i': i}, {'ok': True},
											'success', 0.1, 200, p['id'])
			verify = store.verify_run_chain()
			assert verify['ok'] is True and verify['checked'] == 3
			assert store.usage_stats()['capability_runs_total'] == 3

		pg_store = ChatStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(ChatStore(db_path=tmp_path / 'chat.db',
						   attachments_dir=tmp_path / 'att'))

	def test_chatstore_pg_legacy_import(self, pg_uri, tmp_path):
		from core.chat_store import ChatStore

		legacy = ChatStore(db_path=tmp_path / 'chat_store.db',
						   attachments_dir=tmp_path / 'att')
		p = legacy.create_project('Legacy')
		legacy.record_capability_run('demo_cap', {}, {'ok': 1}, 'success', 0.1, 200, p['id'])

		pg_store = ChatStore(db_path=tmp_path / 'chat_store.db',
							 attachments_dir=tmp_path / 'att', pg_uri=pg_uri)
		# pg_uri mode is not the default-import path; helper proves the copy.
		assert pg_store._import_legacy_sqlite() >= 2
		assert pg_store.list_projects()[0]['name'] == 'Legacy'
		assert pg_store.verify_run_chain()['ok'] is True

	def test_entities_ontology_pg_parity(self, pg_uri, tmp_path):
		from core.entities import EntityStore
		from core.ontology import OntologyStore

		chunks = [
			{'id': 'c1', 'source': 'a.md', 'text_sha': 't1',
			 'text': 'Ada Example is the CEO of Acme Labs. Ada Example works at Acme Labs.'},
			{'id': 'c2', 'source': 'b.md', 'text_sha': 't2',
			 'text': 'Ada Example is the CEO of Beta Corp. Beta Corp hired Grace Hopper.'},
		]

		def exercise(store):
			out = store.rebuild(chunks)
			assert out['entities'] >= 3
			ent = store.get('Ada Example')
			assert ent is not None and ent['mention_count'] >= 2
			assert store.list_entities(type_='person')
			assert store.stats()['entities'] >= 3
			related = store.related('Ada Example')
			assert any(r['name'] in ('Acme Labs', 'Beta Corp') for r in related)

		pg_entities = EntityStore(pg_uri=pg_uri)
		assert pg_entities._pg is True
		exercise(pg_entities)
		exercise(EntityStore(db_path=tmp_path / 'ent.db'))

		def exercise_onto(store):
			built = store.rebuild(chunks)
			assert built['relations'] >= 2
			rels = store.relations_for('Ada Example')
			assert any(r['predicate'] == 'ceo_of' for r in rels)
			assert any(c['predicate'] == 'ceo_of' for c in store.conflicts())
			assert store.predicates()
			pack = store.create_pack('people', entity_names=['Ada Example'])
			assert pack['name'] == 'people'
			assert store.get_pack('people')['entity_names'] == ['Ada Example']
			assert len(store.list_packs()) == 1

		pg_onto = OntologyStore(pg_uri=pg_uri)
		assert pg_onto._pg is True
		exercise_onto(pg_onto)
		exercise_onto(OntologyStore(db_path=tmp_path / 'ont.db'))

	def test_approvals_pg_parity(self, pg_uri, tmp_path):
		from core.approvals import ApprovalStore

		def exercise(store):
			appr = store.create('Ship it?', timeout_s=60)
			assert store.get(appr.id)['status'] == 'pending'
			assert any(p['id'] == appr.id for p in store.pending())
			assert store.decide(appr.id, True) is True
			assert store.decide(appr.id, True) is False  # already decided
			got = store.get(appr.id)
			assert got['status'] == 'approved' and got['decision'] is True
			rule = store.create_rule('demo_cap', 'run', days=1)
			assert store.find_rule('demo_cap', 'run')['id'] == rule['id']
			assert store.find_rule('demo_cap', 'other') is None
			wild = store.create_rule('demo_cap', '', days=1)
			assert store.find_rule('demo_cap', 'other')['id'] == wild['id']
			assert store.find_rule('demo_cap', 'run')['id'] == rule['id']  # exact wins
			assert len(store.list_rules()) == 2
			assert store.delete_rule(rule['id']) is True
			assert store.find_rule('demo_cap', 'run')['id'] == wild['id']

		pg_store = ApprovalStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(ApprovalStore(db_path=tmp_path / 'approvals.db'))

	def test_approvals_pg_legacy_import(self, pg_uri, tmp_path):
		from core.approvals import ApprovalStore

		legacy = ApprovalStore(db_path=tmp_path / 'approvals.db')
		appr = legacy.create('Legacy approval')
		legacy.decide(appr.id, False)

		pg_store = ApprovalStore(db_path=tmp_path / 'approvals.db', pg_uri=pg_uri)
		assert pg_store._import_legacy_sqlite() == 1
		got = pg_store.get(appr.id)
		assert got['status'] == 'rejected' and got['decision'] is False

	def test_tail_batch1_pg_parity(self, pg_uri, tmp_path):
		from core.agent_notes import AgentNotesStore
		from core.deadlines import DeadlineStore
		from core.watches import WatchStore

		def exercise_deadlines(store):
			d = store.add('Passport', '2027-01-15', kind='expiry')
			assert store.get(d['id'])['title'] == 'Passport'
			assert store.list_all(status='open')
			assert store.upcoming(400)
			assert store.set_status(d['id'], 'done')['status'] == 'done'
			assert store.delete(d['id']) is True

		def exercise_watches(store):
			store.create('alpha-watch', 'watch the alpha source')
			assert store.get_by_name('ALPHA-WATCH')['mandate']
			store.record_run('alpha-watch', 'hash1', 'summary')
			assert store.get_by_name('alpha-watch')['last_hash'] == 'hash1'
			assert store.delete('alpha-watch') is True

		def exercise_notes(store):
			n = store.add('watch-a', 'remember the thing')
			assert store.search('remember')
			assert store.list_notes(scope='watch-a')
			assert store.delete(n['id']) is True

		for exercise, pg_cls, lite_cls, lite_kw in (
			(exercise_deadlines, DeadlineStore, DeadlineStore, {'db_path': tmp_path / 'dl.db'}),
			(exercise_watches, WatchStore, WatchStore, {'db_path': tmp_path / 'w.db'}),
			(exercise_notes, AgentNotesStore, AgentNotesStore, {'db_path': tmp_path / 'n.db'}),
		):
			pg_store = pg_cls(pg_uri=pg_uri)
			assert pg_store._pg is True
			exercise(pg_store)
			exercise(lite_cls(**lite_kw))

	def test_tail_batch2_pg_parity(self, pg_uri, tmp_path):
		from core.household import HouseholdStore
		from core.journal import JournalStore

		def exercise_household(store):
			store.set_fact('city', 'Nairobi')
			store.set_fact('city', 'Mombasa')
			assert store.facts()['city'] == 'Mombasa'
			m = store.add_member('Ada', 'self')
			assert store.members()[0]['name'] == 'Ada'
			a = store.add_asset('vehicle', 'Car', expires_on='2027-05-01')
			assert store.assets(kind='vehicle')[0]['id'] == a['id']
			assert store.summary()['facts']['city'] == 'Mombasa'

		def exercise_journal(store):
			e = store.add('morning', 'today we ship', mood='focused')
			assert store.list_entries(kind='morning', days=3650)
			review = store.week_review(days=3650)
			assert review['count'] >= 1 and review['by_mood'] == {'focused': 1}

		for exercise, cls, kw in (
			(exercise_household, HouseholdStore, {'db_path': tmp_path / 'hh.db'}),
			(exercise_journal, JournalStore, {'db_path': tmp_path / 'j.db'}),
		):
			pg_store = cls(pg_uri=pg_uri)
			assert pg_store._pg is True
			exercise(pg_store)
			exercise(cls(**kw))

	def test_tail_batch3_pg_parity(self, pg_uri, tmp_path):
		from core.health import HealthStore
		from core.people import PeopleStore

		def exercise_people(store):
			p = store.add_person('Ada Example', 'friend', '1990-05-17')
			assert store.get_by_name('ada example')['id'] == p['id']
			store.log_interaction('Ada Example', 'coffee', at_date='2026-12-01')
			assert store.get(p['id'])['last_contact_date'] == '2026-12-01'
			store.add_gift_idea('Ada Example', 'notebook')
			assert 'notebook' in store.get(p['id'])['gift_ideas']
			c = store.add_commitment('Ada Example', 'send the report',
									 due_date='2020-01-01')
			assert store.overdue_commitments()
			assert store.complete_commitment(c['id'])['status'] == 'done'
			assert store.recent_interactions(days=3650)

		def exercise_health(store):
			m = store.add_medication('Vitamin D', times='08:00,20:00')
			assert store.get_medication('vitamin d')['id'] == m['id']
			store.log_dose(m['id'], taken=True)
			assert store.due_today()
			assert store.adherence(days=1)['taken'] >= 1
			store.log_symptom('headache', severity=2, tags='test')
			assert store.symptoms_since(days=3650)
			store.add_appointment('Dentist', '2099-01-01T10:00')
			assert store.appointments()
			store.log_workout('Run', 30, workout_date='2026-12-01')
			assert store.workouts_since(days=3650)['total_minutes'] == 30.0
			store.log_meal('soup', calories=300)
			assert store.meals_since(days=3650)

		for exercise, cls, kw in (
			(exercise_people, PeopleStore, {'db_path': tmp_path / 'people.db'}),
			(exercise_health, HealthStore, {'db_path': tmp_path / 'health.db'}),
		):
			pg_store = cls(pg_uri=pg_uri)
			assert pg_store._pg is True
			exercise(pg_store)
			exercise(cls(**kw))

	def test_tail_batch4_pg_parity(self, pg_uri, tmp_path):
		from core.calendar_store import CalendarStore
		from core.task_store import TaskStore

		def exercise_calendar(store):
			e = store.create('Dentist', '2099-01-05', event_type='meeting')
			assert store.get(e['id'])['title'] == 'Dentist'
			assert store.for_date('2099-01-05')
			assert store.update(e['id'], title='Dentist 2')['title'] == 'Dentist 2'
			assert store.delete(e['id']) is True

		def exercise_tasks(store):
			t = store.create('Write report', priority=1, due_date='2099-01-01',
							 project='work')
			assert store.get(t['id'])['title'] == 'Write report'
			assert store.all(project='work')
			assert store.due_soon(days=36500)
			upd = store.update(t['id'], status='completed')
			assert upd['status'] == 'completed' and upd['completed_at']
			assert store.stats()['completed'] >= 1
			assert store.delete(t['id']) is True

		for exercise, cls, kw in (
			(exercise_calendar, CalendarStore, {'db_path': tmp_path / 'cal.db'}),
			(exercise_tasks, TaskStore, {'db_path': tmp_path / 'tasks.db'}),
		):
			pg_store = cls(pg_uri=pg_uri)
			assert pg_store._pg is True
			exercise(pg_store)
			exercise(cls(**kw))

	def test_tail_batch5a_pg_parity(self, pg_uri, tmp_path):
		from core.wearables import WearableStore
		from core.webhook_events import WebhookEventStore

		def exercise_wear(store):
			e = store.record('note', text='hello wrist')
			assert store.count() >= 1
			assert store.recent()[0]['id'] == e['id']
			assert store.clear() >= 1
			assert store.count() == 0

		def exercise_webhook(store):
			eid = store.record('pipe', {'a': 1}, cap_per_pipeline=2)
			got = store.get(eid)
			assert got['payload'] == {'a': 1}
			assert store.list_for('pipe')

		for exercise, cls, kw in (
			(exercise_wear, WearableStore, {'db_path': tmp_path / 'wear.db'}),
			(exercise_webhook, WebhookEventStore, {'db_path': tmp_path / 'whk.db'}),
		):
			pg_store = cls(pg_uri=pg_uri)
			assert pg_store._pg is True
			exercise(pg_store)
			exercise(cls(**kw))

	def test_tail_batch5b_pg_parity(self, pg_uri, tmp_path):
		from core.ab_test_store import ABTestStore
		from core.feedback_store import FeedbackStore

		def exercise_ab(store):
			eid = store.create_experiment('cap', 'A desc', 'B desc', promotions_needed=2)
			assert store.get_active_experiment('cap')['id'] == eid
			for i in range(3):
				store.record_trial(eid, 'a', f'in{i}', 0.9)
				store.record_trial(eid, 'b', f'in{i}', 0.1)
			results = store.get_results(eid)
			assert len(results['trials_a']) == 3 and results['score_a'] > results['score_b']
			assert store.check_and_promote(eid) == 'a'
			assert store.get_winning_variant('cap') == 'A desc'

		def exercise_feedback(store):
			store.record_outcome('rfp1', title='T1', naics='5415', bid_score=90,
								 outcome='won', win_themes=['price'])
			store.record_outcome('rfp2', title='T2', naics='5415', bid_score=40,
								 outcome='lost')
			rate = store.win_rate(naics='5415')
			assert rate['win_pct'] == 50.0 and rate['sample_size'] == 2
			assert store.similar_outcomes(naics='5415')
			assert store.best_win_themes(naics='5415', min_win_rate=0.4)

		for exercise, cls, kw in (
			(exercise_ab, ABTestStore, {'db_path': tmp_path / 'ab.db'}),
			(exercise_feedback, FeedbackStore, {'db_path': tmp_path / 'fb.db'}),
		):
			pg_store = cls(pg_uri=pg_uri)
			assert pg_store._pg is True
			exercise(pg_store)
			exercise(cls(**kw))

	def test_checkpoint_pg_parity(self, pg_uri, tmp_path):
		from core.pipeline_checkpoint_store import PipelineCheckpointStore

		def exercise(store):
			rid = store.start_run('pipe', {'x': 1}, spec={'steps': []})
			store.save_step(rid, 'step1', 'cap', {'ok': 1}, 0.5)
			store.save_step(rid, 'step1', 'cap', {'ok': 2}, 0.6)  # upsert
			run = store.get_run(rid)
			assert run['status'] == 'running' and run['inputs'] == {'x': 1}
			resumed = store.resume_run(rid)
			assert resumed['completed_steps']['step1']['result'] == {'ok': 2}
			assert resumed['resume_from_step'] == 'step1'
			assert store.list_runs(pipeline_name='pipe')
			store.mark_completed(rid)
			assert store.get_run(rid)['status'] == 'completed'

		pg_store = PipelineCheckpointStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(PipelineCheckpointStore(db_path=tmp_path / 'cp.db'))

	def test_lineage_pg_parity(self, pg_uri, tmp_path):
		from core.lineage_store import LineageStore

		def exercise(store):
			doc = store.create_document('rfp', rfp_id='r1', title='Bid')
			sec = store.create_section(doc, 'intro', 'hello world content')
			store.add_source(sec, 'kb_file', 'company/about.md',
							 source_excerpt='hello', capability='cap', model='m1')
			store.record_edit(sec, 'editor', 'hello world content', 'hello new content')
			lineage = store.get_document_lineage(doc)
			assert lineage['document']['title'] == 'Bid'
			assert lineage['sections'][0]['sources'][0]['source_ref'] == 'company/about.md'
			assert lineage['sections'][0]['edits']
			assert store.find_sections_citing('company/about.md')
			assert store.get_section_history(sec)

		pg_store = LineageStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(LineageStore(db_path=tmp_path / 'lineage.db'))

	def test_crm_pg_parity(self, pg_uri, tmp_path):
		from core.crm_store import CRMStore

		def exercise(store):
			cid = store.upsert_contact('Ada Lovelace', 'CTO', 'Acme',
									   email='ada@acme.test', tags=['vip'])
			assert store.get_contact(cid)['tags'] == ['vip']
			cid2 = store.upsert_contact('Ada Lovelace', 'CTO', 'Acme',
										phone='123')
			assert cid2 == cid
			assert store.search_contacts(query='Ada')
			iid = store.log_interaction(cid, 'call', 'intro')
			assert store.get_contact_history(cid)[0]['id'] == iid
			oid = store.upsert_org('Acme', 'partner', certifications=['8a'])
			assert store.get_org('Acme')['certifications'] == ['8a']
			assert store.certified_partners('8a')
			pid = store.add_partnership('Acme', 'teaming')
			assert store.get_partners(partner_type='teaming')
			assert pid

		pg_store = CRMStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(CRMStore(db_path=tmp_path / 'crm.db'))

	def test_finance_accounting_pg_parity(self, pg_uri, tmp_path):
		from core.accounting import AccountingStore
		from core.finance_ledger import FinanceLedgerStore

		def exercise(ledger, accounting):
			ledger.add_transaction('2026-12-01', 'Salary', 90000,
								   category='salary', source='manual')
			ledger.add_transaction('2026-12-02', 'Naivas', -3000,
								   category='groceries', source='manual')
			txs = ledger.list_transactions(limit=10)
			out = accounting.post_ledger_transactions(txs)
			assert out['posted'] == 2
			assert accounting.post_ledger_transactions(txs)['posted'] == 0
			bs = accounting.balance_sheet()
			assert bs['balanced'] is True and bs['total_assets'] == 87000.0
			assert accounting.income_statement(month='2026-12')['net_income'] == 87000.0
			assert accounting.trial_balance()['balanced'] is True
			# Atomicity: one bad row aborts the whole PG bridge batch.
			bad = [{'id': 'bad1', 'tx_date': 'not-a-date', 'description': 'x',
					'amount': 100.0, 'category': 'salary'}]
			before = accounting.stats()['entries']
			res = accounting.post_ledger_transactions(bad)
			assert res['posted'] == 0 and res['errors']
			assert accounting.stats()['entries'] == before

		pg_ledger = FinanceLedgerStore(pg_uri=pg_uri)
		assert pg_ledger._pg is True
		exercise(pg_ledger, AccountingStore(pg_uri=pg_uri))
		exercise(FinanceLedgerStore(db_path=tmp_path / 'fin.db'),
				 AccountingStore(db_path=tmp_path / 'acc.db'))

	def test_memory_pg_parity(self, pg_uri, tmp_path):
		from core.memory_store import MemoryStore

		def exercise(store):
			store.ensure_session('s1', 'Title')
			eid = store.log_episode('s1', 'user', 'the rocket launch was amazing')
			assert eid
			hits = store.search_episodes('rocket')
			assert hits and hits[0]['content'].startswith('the rocket')
			assert store.recent_episodes(session_id='s1')
			stats = store.stats()
			assert stats['episodes'] >= 1 and stats['sessions'] >= 1
			store.add_user_fact('Likes tea')
			assert 'Likes tea' in store.read_user()

		pg_store = MemoryStore(mem_dir=tmp_path / 'mem_pg', pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(MemoryStore(mem_dir=tmp_path / 'mem_lite'))

	def test_decision_price_pg_parity(self, pg_uri, tmp_path):
		from capabilities.decision_log import DecisionStore
		from capabilities.price_watch import _Store as PriceStore

		def exercise_decisions(store):
			row = store.log('Ship it', forecast_pct=80)
			assert store.list(status='open')
			resolved = store.resolve(row['id'], 'yes')
			assert resolved['status'] == 'resolved' and resolved['brier'] is not None
			stats = store.stats()
			assert stats['resolved'] == 1 and stats['mean_brier'] is not None

		def exercise_prices(store):
			w = store.add_watch('Widget', 'https://example.test/widget', 50.0)
			assert store.get_watch(w['id'])['name'] == 'Widget'
			store.record(w['id'], 45.0)
			assert store.last_observations(w['id'])
			assert store.history(w['id'])
			assert store.delete_watch(w['id']) is True

		pg_dec = DecisionStore(pg_uri=pg_uri)
		assert pg_dec._pg is True
		exercise_decisions(pg_dec)
		exercise_decisions(DecisionStore(db_path=tmp_path / 'dec.db'))
		pg_price = PriceStore(pg_uri=pg_uri)
		assert pg_price._pg is True
		exercise_prices(pg_price)
		exercise_prices(PriceStore(db_path=tmp_path / 'pw.db'))

	def test_situation_pg_parity(self, pg_uri, tmp_path):
		from capabilities.situation_picture import SituationStore

		def exercise(store):
			s = store.suggest('approvals', 'fp1', 'approve please', 80.0,
							  action={'kind': 'open_approvals'})
			assert s['acceptance_rate'] == 0.5
			again = store.suggest('approvals', 'fp1', 'approve please v2', 80.0)
			assert again['id'] == s['id']
			assert store.decide(s['id'], True) is True
			assert store.decide(s['id'], True) is False
			assert store.list_suggestions(status='accepted')
			prev = store.watermark('approvals', 123.0)
			assert prev == 0.0
			assert store.watermark('approvals', 100.0) == 123.0
			assert store._rate_kind('approvals') == 1.0

		pg_store = SituationStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(SituationStore(db_path=tmp_path / 'sit.db'))

	def test_passkey_pg_mode(self, tmp_path, monkeypatch):
		import core.passkey_auth as pk

		monkeypatch.delenv('THUON_PASSKEY_DB_PATH', raising=False)
		monkeypatch.setenv('THUON_PGDATA_DIR', str(tmp_path / 'pgdata'))
		monkeypatch.delenv('THUON_DATA_DIR', raising=False)
		monkeypatch.delenv('THUON_CHAT_DATA_DIR', raising=False)
		pk.reset_for_tests()
		assert pk._pg_mode() is True
		added = pk.add_credential('cred-1', 'user-1', 'pubkey-1', sign_count=3, name='laptop')
		assert added['name'] == 'laptop'
		assert pk.get_credential('cred-1')['sign_count'] == 3
		pk.update_sign_count('cred-1', 7)
		assert pk.get_credential('cred-1')['sign_count'] == 7
		assert pk.list_credentials('user-1')
		assert pk.delete_credential('cred-1') is True
		assert pk.get_credential('cred-1') is None

	def test_image_index_pg_mode(self, tmp_path, monkeypatch):
		import core.image_index as img

		monkeypatch.setenv('THUON_PGDATA_DIR', str(tmp_path / 'pgdata'))
		monkeypatch.delenv('THUON_VECTOR_DB', raising=False)
		monkeypatch.delenv('THUON_DATA_DIR', raising=False)
		monkeypatch.delenv('THUON_CHAT_DATA_DIR', raising=False)
		monkeypatch.setattr(img, 'embed_image_file',
							lambda p: [1.0] + [0.0] * (img.IMAGE_DIM - 1))
		monkeypatch.setattr(img, 'embed_text_clip',
							lambda t: [1.0] + [0.0] * (img.IMAGE_DIM - 1))
		assert img._img_pg_mode() is True
		img_path = tmp_path / 'x.png'
		img_path.write_bytes(b'fake-png-bytes')
		assert img.add_image_vector(img_path, source='test') is True
		assert img.add_image_vector(img_path, source='test') is False  # dedupe
		hits = img.search_by_text('anything', top_k=3)
		assert hits and hits[0]['path'] == str(img_path)
		assert img.count() >= 1

	def test_competitor_pg_parity(self, pg_uri, tmp_path):
		from core.competitor_graph import CompetitorGraph

		def exercise(store):
			store.upsert_competitor('Acme', certifications=['8a'])
			assert store.get_competitor('Acme')['certifications'] == ['8a']
			wid = store.add_contract_win('Acme', 'NASA', 'Rocket', value_est=1000)
			assert store.add_contract_win('Acme', 'NASA', 'Rocket', value_est=1000) == wid
			store.record_rfp_appearance('Acme', 'rfp1', 'Title', 'NASA', role='incumbent')
			land = store.get_rfp_landscape('rfp1')
			assert len(land['incumbents']) == 1
			assert len(store.win_history('Acme')) == 1
			assert store.query_competitors(naics='5415') == []

		pg_store = CompetitorGraph(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(CompetitorGraph(db_path=tmp_path / 'cg.db'))

	def test_sr_dt_pg_parity(self, pg_uri, tmp_path):
		from capabilities.spaced_repetition import _Store as SrStore

		def exercise_sr(store):
			card, added = store.add_card('Q?', 'A.')
			assert added is True
			_, added2 = store.add_card('Q?', 'A.')
			assert added2 is False
			assert store.due(limit=5)
			card['reps'] = 1
			assert store.save(card)['reps'] == 1

		pg_sr = SrStore(pg_uri=pg_uri)
		assert pg_sr._pg is True
		exercise_sr(pg_sr)
		exercise_sr(SrStore(db_path=tmp_path / 'sr.db'))

	def test_data_table_pg_mode(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_PGDATA_DIR', str(tmp_path / 'pgdata'))
		monkeypatch.delenv('THUON_DATA_TABLES_DB', raising=False)
		monkeypatch.delenv('THUON_DATA_DIR', raising=False)
		monkeypatch.delenv('THUON_CHAT_DATA_DIR', raising=False)
		import capabilities.data_table as dtmod

		dtmod._imported = False
		assert dtmod._pg_mode() is True
		cap = dtmod.DataTableCap()
		assert cap.put(table='counters', key='visits', data='{"n": 1}')['status'] == 'success'
		got = cap.get(table='counters', key='visits')
		assert got['found'] is True and got['data'] == {'n': 1}
		assert cap.list(table='counters')['count'] == 1
		assert cap.delete(table='counters', key='visits')['deleted'] is True

	def test_agent_terminal_pg_parity(self, pg_uri, tmp_path):
		from core.agent_terminal import AgentTerminalManager

		def exercise(mgr):
			mgr._insert_session({'id': 's1', 'label': 'L', 'kind': 'shell',
								 'command': ['zsh'], 'created_at': 1.0, 'updated_at': 1.0})
			rec = mgr.get_session('s1')
			assert rec['label'] == 'L' and rec['command'] == ['zsh']
			assert mgr.list_sessions()
			mgr.update_session_meta('s1', label='L2')
			assert mgr.get_session('s1')['label'] == 'L2'
			mgr.save_intent('s1', {'goal': 'ship it'})
			assert mgr.get_intent('s1')['goal'] == 'ship it'
			tpl = mgr.create_template('T', {'label': 'x'}, is_default=True)
			assert mgr.get_template(tpl['id'])
			rule = mgr.create_rule('error', name='r1')
			assert mgr.get_rule(rule['id'])
			assert mgr.set_rule_enabled(rule['id'], False) is True
			fu = mgr.create_followup('s1', text='later')
			assert mgr.get_followup(fu['id'])
			assert mgr.delete_followup(fu['id']) is True
			assert mgr.delete_session('s1', purge=True) is True

		pg_mgr = AgentTerminalManager(db_path=tmp_path / 'at_pg.db', pg_uri=pg_uri)
		assert pg_mgr._pg is True
		exercise(pg_mgr)
		exercise(AgentTerminalManager(db_path=tmp_path / 'at_lite.db'))

	def test_entity_resolution_pg_parity(self, pg_uri, tmp_path):
		from core.entities import EntityStore

		chunks = [
			{'id': 'c1', 'source': 'a.md', 'text_sha': 't1',
			 'text': 'Ada Example met Grace Hopper in Nairobi.'},
			{'id': 'c2', 'source': 'b.md', 'text_sha': 't2',
			 'text': 'Grace Hopper wrote a memo about Ada Example.'},
		]

		class _FakePeople:
			def list_people(self):
				return [
					{'name': 'Ada Example', 'email': 'shared@acme.test', 'phone': ''},
					{'name': 'Ada Byron', 'email': 'shared@acme.test', 'phone': ''},
				]

		def exercise(store):
			store.rebuild(chunks)
			# variant-name entity (case/punctuation) inserted directly
			store._modify(
				'INSERT OR IGNORE INTO entities (id, name, type, mention_count, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO entities (id, name, type, mention_count, first_seen, last_seen) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING',
				('ada-variant', 'ADA EXAMPLE.', 'person', 0, 1.0, 1.0))
			byron = store.get('Grace Hopper')
			assert byron is not None
			store._modify(
				'INSERT OR IGNORE INTO entities (id, name, type, mention_count, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO entities (id, name, type, mention_count, first_seen, last_seen) VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING',
				('ada-byron', 'Ada Byron', 'person', 0, 1.0, 1.0))
			suggestions = store.suggested_merges(people_store=_FakePeople())
			pairs = {(s['a_name'].lower(), s['b_name'].lower()) for s in suggestions}
			assert any('ada example' in p and 'ada example.' in p for p in pairs), pairs
			assert any('shared email' in r for s in suggestions for r in s['reasons'])
			before = store.get('Ada Example')['mention_count']
			merged = store.merge_entity('Ada Example', 'ADA EXAMPLE.',
										reason='normalized-name match')
			assert merged['mention_count'] >= before
			assert store.get('ADA EXAMPLE.')['id'] == merged['id']  # alias-aware get
			assert store.list_aliases(merged['id'])
			assert store.stats()['aliases'] >= 1

		pg_entities = EntityStore(pg_uri=pg_uri)
		assert pg_entities._pg is True
		exercise(pg_entities)
		exercise(EntityStore(db_path=tmp_path / 'ent.db'))

	def test_kb_bitemporal_as_of(self, pg_uri, tmp_path):
		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		v1 = 'Original contract terms apply from January. ' * 40
		v2 = 'Amended contract terms apply from June. ' * 40

		def exercise(pipe):
			pipe.ingest_text(v1, source='contract.md', valid_from='2026-01-01')
			pipe.ingest_text(v2, source='contract.md', valid_from='2026-06-01')
			# transaction-time current = v2 only
			assert all('Amended' in c['text'] for c in pipe.active_chunks())
			# valid-time: March sees v1, July sees v2, December 2025 sees neither
			march = pipe.active_chunks(as_of='2026-03-01')
			assert march and all('Original' in c['text'] for c in march)
			july = pipe.active_chunks(as_of='2026-07-01')
			assert july and all('Amended' in c['text'] for c in july)
			assert pipe.active_chunks(as_of='2025-12-01') == []

		exercise(KnowledgeIngestionPipeline(pg_uri=pg_uri))
		exercise(KnowledgeIngestionPipeline(store_path=str(tmp_path / 'kb.json')))
		# Backfill: deduped re-ingest with a date stamps older chunks.
		bf = KnowledgeIngestionPipeline(pg_uri=pg_uri)
		out = bf.ingest_text(v2, source='contract.md', valid_from='')
		assert out['valid_from_backfilled'] >= 0  # v2 chunks already dated
		bf2 = KnowledgeIngestionPipeline(store_path=str(tmp_path / 'kb2.json'))
		bf2.ingest_text(v1, source='old.md')
		assert bf2.active_chunks(as_of='2020-01-01') == []
		# Simulate a pre-bi-temporal chunk (no valid_from key at all).
		for _c in bf2._chunks:
			_c.pop('valid_from', None)
		out2 = bf2.ingest_text(v1, source='old.md', valid_from='2019-05-01')
		assert out2['valid_from_backfilled'] >= 1
		assert bf2.active_chunks(as_of='2020-01-01')

	def test_events_pg_parity_and_linking(self, pg_uri, tmp_path):
		from core.events import EventsStore, extract_events, link_invoices

		text = ('Invoice INV-2026-042 from Acme Labs for KES 45,000.00 dated 2026-12-01. '
				'We paid KES 45,000.00 to Acme Labs on 2026-12-02. '
				'VAT return due date: 2027-01-15 for the filing.')
		evs = extract_events(text, chunk_id='c1', source='mail.md',
							 default_date='2026-12-01')
		types = {e['event_type'] for e in evs}
		assert 'invoice_issued' in types and 'payment' in types and 'deadline' in types
		inv = [e for e in evs if e['event_type'] == 'invoice_issued'][0]
		assert inv['amount'] == 45000.0 and inv['reference'] == 'INV-2026-042'

		chunks = [{'id': 'c1', 'source': 'mail.md', 'text_sha': 't1', 'text': text,
				   'valid_from': '2026-12-01'}]
		txs = [{'id': 'tx1', 'tx_date': '2026-12-02',
				'description': 'Payment to Acme Labs invoice',
				'amount': -45000.0, 'category': 'services'}]

		def exercise(store):
			out = store.rebuild(chunks)
			assert out['events'] >= 3
			stats = store.stats()
			assert stats['by_type'].get('invoice_issued') == 1
			events = store.list_events(event_type='invoice_issued')
			links = link_invoices(events, txs)
			assert links['paid_count'] == 1
			assert links['links'][0]['transaction_id'] == 'tx1'
			assert links['links'][0]['paid'] is True
			assert links['links'][0]['score'] >= 4.0

		pg_store = EventsStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(EventsStore(db_path=tmp_path / 'events.db'))

		# Month-first dates and plain-integer amounts also parse.
		evs2 = extract_events(
			'Invoice INV-9 from Beta Corp for KES 12000. Filing deadline December 7, 2026.',
			chunk_id='c9', source='x.md', default_date='2026-01-01')
		inv2 = [e for e in evs2 if e['event_type'] == 'invoice_issued']
		assert inv2 and inv2[0]['amount'] == 12000.0
		dl = [e for e in evs2 if e['event_type'] == 'deadline']
		assert dl and dl[0]['event_date'] == '2026-12-07'

		# Unmatched invoice stays unmatched (no fake links).
		unmatched = link_invoices(
			[{'id': 'e9', 'event_type': 'invoice_issued', 'amount': 999.0,
			  'counterparty': 'Nobody', 'event_date': '2026-01-01'}], txs)
		assert unmatched['links'] == [] and len(unmatched['unmatched_invoices']) == 1

	def test_certified_relations_and_context(self, pg_uri, tmp_path):
		from capabilities.notebook import NotebookCap
		from core.ontology import OntologyStore

		chunks = [{'id': 'c1', 'source': 'a.md', 'text_sha': 't1',
				   'text': 'Ada Example is the CEO of Acme Labs. '
						   'Ada Example works at Acme Labs in Nairobi.'}]

		def exercise(store):
			store.rebuild(chunks)
			assert store.certify_relation('Ada Example', 'ceo_of', 'Acme Labs') >= 1
			certified = store.certified_relations_for('Ada Example')
			assert certified and certified[0]['certified']
			# Certification survives a rebuild.
			store.rebuild(chunks)
			assert store.certified_relations_for('Ada Example')
			assert store.certify_relation('Ada Example', 'ceo_of', 'Acme Labs',
										  certified=False) >= 1
			assert store.certified_relations_for('Ada Example') == []

		pg_onto = OntologyStore(pg_uri=pg_uri)
		assert pg_onto._pg is True
		exercise(pg_onto)
		exercise(OntologyStore(db_path=tmp_path / 'ont.db'))

		# Context assembly: certified relations appear as a neighbourhood
		# block; uncertified relations never do.
		pg_onto.rebuild(chunks)
		pg_onto.certify_relation('Ada Example', 'ceo_of', 'Acme Labs')
		cap = NotebookCap(ontology_store=pg_onto)
		ctx = cap._context([{'source': 'a.md', 'text': chunks[0]['text']}])
		assert 'Certified relations' in ctx
		assert 'Ada Example ceo_of Acme Labs' in ctx

	def test_glossary_pg_parity_and_injection(self, pg_uri, tmp_path):
		from capabilities.notebook import NotebookCap
		from core.glossary import GlossaryStore

		def exercise(store):
			row = store.define('Runway', 'Months of cash at current burn.', 'finance')
			assert row['term_key'] == 'runway'
			assert store.lookup('RUNWAY')['definition'].startswith('Months')
			# Upsert: one canonical definition wins.
			store.define('runway', 'Cash / monthly burn rate.')
			assert len(store.list_terms()) == 1
			block = store.prompt_block('How is our runway looking?')
			assert 'Cash / monthly burn rate.' in block
			assert store.prompt_block('unrelated text') == ''

		pg_store = GlossaryStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(GlossaryStore(db_path=tmp_path / 'gloss.db'))

		# Notebook context injection with an isolated store.
		cap = NotebookCap(glossary_store=GlossaryStore(db_path=tmp_path / 'g2.db'))
		cap._glossary_store.define('Burn rate', 'Spend per month.')
		ctx = cap._context([{'source': 'a.md',
							 'text': 'Our burn rate rose sharply this quarter.'}])
		assert 'canonical definitions' in ctx and 'Spend per month.' in ctx

	def test_meal_planner_pg_parity(self, pg_uri, tmp_path):
		from core.meal_planner import MealPlannerStore, parse_ingredients

		def exercise(store):
			r = store.add_recipe('Pancakes', parse_ingredients('flour:200:g; eggs:3:pc'),
								 servings=4)
			store.plan_meal('2026-12-21', 'breakfast', recipe_id=r['id'], servings=2)
			store.set_pantry('eggs', 1, 'pc')
			g = store.grocery_list('2026-12-21', days=7)
			by_name = {i['name']: i for i in g['items']}
			assert by_name['flour']['qty'] == 100.0
			assert by_name['eggs']['qty'] == 1.5 and by_name['eggs']['to_buy'] == 0.5
			assert len(store.recipes()) == 1 and len(store.pantry()) == 1
			created = store.suggest_week('2026-12-28')
			assert len(created) == 14
			assert all(e['recipe_name'] == 'Pancakes' for e in created)

		pg_store = MealPlannerStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(MealPlannerStore(db_path=tmp_path / 'meals.db'))

	def test_habit_tracker_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.habit_tracker import HabitTrackerStore

		today = _dt.date.today()

		def exercise(store):
			store.create_habit('Meditate', target_per_week=7)
			for offset in (2, 1, 0):
				store.check_in('meditate',
							   entry_date=(today - _dt.timedelta(days=offset)).isoformat())
			summary = store.summary(today)
			assert summary['count'] == 1 and summary['due_today'] == []
			h = summary['habits'][0]
			assert h['current_streak'] == 3 and h['best_streak'] == 3
			assert h['checked_today'] is True
			assert h['adherence_7d']['checkin_days'] == 3

		pg_store = HabitTrackerStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(HabitTrackerStore(db_path=tmp_path / 'habits.db'))

	def test_recipe_vault_pg_parity(self, pg_uri, tmp_path):
		from core.recipe_vault import RecipeVaultStore, extract_jsonld_recipe

		html = ('<script type="application/ld+json">{"@type":"Recipe",'
				'"name":"Pilau","recipeIngredient":["200 g rice"],'
				'"recipeYield":"2 servings"}</script>')
		parsed = extract_jsonld_recipe(html)
		assert parsed and parsed['name'] == 'Pilau' and parsed['servings'] == 2

		def exercise(store):
			row = store.record('Pilau', 'https://x/pilau', 'web-jsonld', 'r1', html)
			got = store.get_saved(row['id'])
			assert got['title'] == 'Pilau' and got['recipe_id'] == 'r1'
			assert len(store.list_saved()) == 1
			assert store.get_saved('nope') is None

		pg_store = RecipeVaultStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(RecipeVaultStore(db_path=tmp_path / 'vault.db'))

	def test_fridge_add_or_merge_pg_parity(self, pg_uri, tmp_path):
		from core.fridge_expiry import FridgeExpiryStore

		def exercise(store):
			a = store.add_or_merge('milk', location='fridge', qty=2, unit='l')
			b = store.add_or_merge('Milk', location='fridge', qty=1, unit='l')
			assert a['merged'] is False and b['merged'] is True
			assert b['qty'] == 3.0
			assert len(store.list_items()) == 1
			c = store.add_or_merge('milk', location='fridge', qty=1, unit='pc')
			assert c['merged'] is False and len(store.list_items()) == 2

		pg_store = FridgeExpiryStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(FridgeExpiryStore(db_path=tmp_path / 'fridge.db'))

	def test_fridge_expiry_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.fridge_expiry import FridgeExpiryStore

		today = _dt.date.today()
		soon = (today + _dt.timedelta(days=2)).isoformat()
		past = (today - _dt.timedelta(days=1)).isoformat()

		def exercise(store):
			store.add_item('Old milk', expires_on=past, location='fridge')
			y = store.add_item('Yogurt', expires_on=soon, location='fridge', qty=2)
			gone = store.add_item('Gone', expires_on=soon)
			store.dispose(gone['id'])
			r = store.radar(days=7, today=today)
			assert r['expired_count'] == 1 and r['expiring_count'] == 1
			assert r['count'] == 2  # disposed excluded
			out = store.use_item(y['id'], qty=0.5)
			assert out['qty'] == 1.5

		pg_store = FridgeExpiryStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(FridgeExpiryStore(db_path=tmp_path / 'fridge.db'))

	def test_workout_planner_pg_parity(self, pg_uri, tmp_path):
		from core.workout_planner import WorkoutPlannerStore

		def exercise(store):
			store.add_exercise('Push-up', muscle='chest', equipment='')
			store.add_exercise('Squat', muscle='legs', equipment='')
			created = store.generate_week('2026-12-21', goal='general',
										  days=2, minutes=30, equipment='')
			assert created and all(e['sets'] >= 2 for e in created)
			assert store.mark_done(created[0]['id']) is True
			s = store.week_summary('2026-12-21', days=7)
			assert s['done_entries'] == 1 and s['entries'] == len(created)
			again = store.generate_week('2026-12-21', goal='general',
										days=2, minutes=30, equipment='')
			sig1 = [(e['entry_date'], e['exercise_name'], e['sets']) for e in created]
			sig2 = [(e['entry_date'], e['exercise_name'], e['sets']) for e in again]
			assert sig1 == sig2  # deterministic across backends/runs

		pg_store = WorkoutPlannerStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(WorkoutPlannerStore(db_path=tmp_path / 'workouts.db'))

	def test_nutrition_log_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.nutrition_log import NutritionLogStore

		today = _dt.date.today().isoformat()

		def exercise(store):
			store.set_targets(calories=2000, protein=100)
			store.log_entry('Oatmeal', meal_type='breakfast', date=today,
							calories=350, protein=12)
			store.log_entry('Soup (photo)', meal_type='lunch', date=today,
							source='photo-caption', photo_path='/tmp/s.jpg')
			day = store.day_summary(today)
			assert day['entry_count'] == 2
			assert day['calories'] == 350.0 and day['calories_known'] == 1
			assert day['vs_targets']['calories']['remaining'] == 1650.0
			assert store.get_targets()['calories'] == 2000.0

		pg_store = NutritionLogStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(NutritionLogStore(db_path=tmp_path / 'nutrition.db'))

	def test_home_maintenance_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.home_maintenance import HomeMaintenanceStore

		today = _dt.date.today()
		past_due = (today - _dt.timedelta(days=2)).isoformat()

		def exercise(store):
			store.add_schedule('Boiler service', 365, category='heating',
							   next_due=past_due)
			r = store.radar(days=30, today=today)
			assert r['overdue_count'] == 1
			out = store.log_completion('boiler service',
									   done_date=today.isoformat(), cost=180)
			assert out['next_due'] == (today + _dt.timedelta(days=365)).isoformat()
			r2 = store.radar(days=30, today=today)
			assert r2['overdue_count'] == 0 and r2['due_soon_count'] == 0
			assert store.spend(days=365, today=today)['total_cost'] == 180.0
			assert len(store.completions('Boiler service')) == 1

		pg_store = HomeMaintenanceStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(HomeMaintenanceStore(db_path=tmp_path / 'home.db'))

	def test_insurance_vault_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.insurance_vault import InsuranceVaultStore

		today = _dt.date.today()
		soon = (today + _dt.timedelta(days=10)).isoformat()

		def exercise(store):
			store.add_policy('Car Cover', kind='auto', premium=100,
							 premium_period='monthly', renewal_date=soon)
			pols = store.policies(today=today)
			assert pols[0]['annual_premium'] == 1200.0
			assert pols[0]['days_until_renewal'] == 10 and not pols[0]['lapsed']
			claim = store.log_claim('car cover', amount=500, status='filed')
			assert claim['policy_name'] == 'Car Cover'
			assert store.premium_summary(today=today)['annual_premium_total'] == 1200.0
			assert store.coverage_gaps(['auto', 'health'], today=today)['gaps'] == ['health']
			assert len(store.claims('Car Cover')) == 1

		pg_store = InsuranceVaultStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(InsuranceVaultStore(db_path=tmp_path / 'insurance.db'))

	def test_pet_care_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.pet_care import PetCareStore

		today = _dt.date.today()
		past = (today - _dt.timedelta(days=2)).isoformat()

		def exercise(store):
			store.add_pet('Miso', species='cat')
			store.log_event('miso', kind='weight', weight=4.2)
			store.add_task('Miso', 'Flea treatment', 30, next_due=past)
			r = store.radar(days=30, today=today)
			assert r['overdue_count'] == 1 and r['pet_count'] == 1
			assert r['stale_vet_count'] == 1
			out = store.complete_task('Miso', 'flea treatment',
									  done_date=today.isoformat())
			assert out['next_due'] == (today + _dt.timedelta(days=30)).isoformat()
			summary = store.pet_summary('Miso', today)
			assert summary['last_weight'] == 4.2 and summary['events'] == 1

		pg_store = PetCareStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(PetCareStore(db_path=tmp_path / 'pets.db'))

	def test_school_radar_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.school_radar import SchoolRadarStore

		today = _dt.date.today()

		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		def exercise(store):
			store.add_term('Summer', iso(-5), iso(20))
			store.add_event('Maths exam', iso(3), child_name='Ama', category='exam')
			store.add_event('Old form', iso(-2), child_name='Ama', category='form')
			st = store.term_status(today)
			assert st['in_term'] is True and st['days_left_in_term'] == 20
			r = store.radar(days=30, today=today)
			assert r['upcoming_count'] == 1 and r['overdue_count'] == 1
			ev = store.events(child_name='ama', today=today)[0]
			assert store.complete_event(ev['id']) is True

		pg_store = SchoolRadarStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(SchoolRadarStore(db_path=tmp_path / 'school.db'))

	def test_language_tutor_pg_parity(self, pg_uri, tmp_path):
		from core.language_tutor import LanguageTutorStore

		def exercise(store):
			for term, tr in [('bonjour', 'hello'), ('merci', 'thank you'),
							 ('chat', 'cat'), ('chien', 'dog')]:
				store.add_word('fr', term, tr)
			quiz = store.build_quiz('fr', n=3, seed='2026-12-16')
			assert len(quiz) == 3 and quiz[0]['word_id'] in quiz[0]['options']
			wid = quiz[0]['word_id']
			row = store.record_answer(wid, correct=True)
			assert row['mastery'] == 1 and row['correct'] == 1
			prog = store.progress('fr')
			assert prog['total'] == 4 and prog['by_mastery'][1] == 1
			store.set_goal('fr', daily_goal=5)
			assert store.goal()['daily_goal'] == 5

		pg_store = LanguageTutorStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(LanguageTutorStore(db_path=tmp_path / 'lang.db'))

	def test_teach_back_pg_parity(self, pg_uri, tmp_path):
		from core.teach_back import TeachBackStore, grade_explanation

		source = ('Photosynthesis is how plants convert sunlight into chemical '
				  'energy. Chlorophyll in leaves absorbs light, and the plant '
				  'uses water and carbon dioxide to produce glucose and oxygen.')
		expl = ('Photosynthesis is how plants make food from sunlight. '
				'For example, leaves absorb light thanks to chlorophyll, '
				'then use water and carbon dioxide to make glucose and '
				'release oxygen. In short, sunlight becomes chemical energy.')

		def exercise(store):
			g = grade_explanation('photosynthesis', expl, source)
			assert g['coverage'] >= 0.4 and g['overall'] >= 0.45
			row = store.record_attempt(g, expl, source)
			assert row['id']
			attempts = store.attempts('photosynthesis')
			assert len(attempts) == 1 and attempts[0]['gaps'] == g['gaps']
			prog = store.progress('photosynthesis')
			assert prog['attempts'] == 1 and prog['best_overall'] == g['overall']

		pg_store = TeachBackStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(TeachBackStore(db_path=tmp_path / 'tb.db'))

	def test_reading_queue_pg_parity(self, pg_uri, tmp_path):
		from core.reading_queue import ReadingQueueStore

		def exercise(store):
			a = store.add_item('https://e.com/a', title='A', priority=5)
			b = store.add_item('https://e.com/b', title='B', priority=1)
			dup = store.add_item('https://e.com/a', title='A2')
			assert dup['duplicate'] is True and dup['id'] == a['id']
			top = store.next_up(limit=2)
			assert [i['url'] for i in top] == ['https://e.com/b', 'https://e.com/a']
			out = store.bulk_add([{'url': 'https://e.com/c', 'title': 'C'},
								  {'url': 'https://e.com/b', 'title': 'B dup'}])
			assert out == {'added': 1, 'skipped_duplicates': 1}
			done = store.set_status(b['id'], 'done')
			assert done['finished_at'] is not None
			stats = store.stats()
			assert stats['total'] == 3 and stats['done_last_7d'] == 1

		pg_store = ReadingQueueStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(ReadingQueueStore(db_path=tmp_path / 'reading.db'))

	def test_bill_calendar_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.bill_calendar import BillCalendarStore

		today = _dt.date.today()
		past = (today - _dt.timedelta(days=2)).isoformat()

		def exercise(store):
			store.add_bill('Rent', amount=1500, day_of_month='1',
						   recurrence='monthly')
			store.add_bill('Old util', amount=100, next_due=past)
			r = store.radar(days=30, today=today)
			assert r['overdue_count'] == 1
			assert r['window_total_known'] == 1600.0
			pay = store.mark_paid('rent', paid_date=today.isoformat())
			assert pay['next_due'] is not None and pay['amount'] == 1500.0
			assert len(store.payments('Rent')) == 1
			assert len(store.bills(today)) == 2

		pg_store = BillCalendarStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(BillCalendarStore(db_path=tmp_path / 'bills.db'))

	def test_receipt_vault_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.receipt_vault import ReceiptVaultStore

		today = _dt.date.today()
		past = (today - _dt.timedelta(days=350)).isoformat()

		def exercise(store):
			store.add_receipt(vendor='TechShop', receipt_date=past, total=1000,
							  currency='KES', warranty_days=365,
							  email_subject='Your receipt', email_sender='a@b.co')
			first = store.receipts()[0]
			assert first['email_subject'] == 'Your receipt'
			store.add_receipt(vendor='TechShop', receipt_date=today.isoformat(),
							  total=500, currency='KES', return_days=7)
			r = store.radar(days=30, today=today)
			assert r['counts']['warranty_expiring'] == 1
			assert r['counts']['return_closing_soon'] == 1
			spend = store.spend_summary(days=365, today=today)
			assert spend['by_currency']['KES'] == 1500.0
			assert len(store.receipts(vendor='tech')) == 2

		pg_store = ReceiptVaultStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(ReceiptVaultStore(db_path=tmp_path / 'receipts.db'))

	def test_meeting_followthrough_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.meeting_followthrough import MeetingFollowthroughStore

		today = _dt.date.today()
		past = (today - _dt.timedelta(days=2)).isoformat()

		def exercise(store):
			store.add_meeting('Weekly sync', meeting_date=past)
			a = store.add_action('Send numbers', meeting_title='Weekly sync',
								 owner='Ama', due_date=past)
			assert a['meeting_title'] == 'Weekly sync'
			r = store.radar(days=14, today=today)
			assert r['overdue_count'] == 1 and r['overdue'][0]['owner'] == 'Ama'
			n = store.record_nudge(a['id'])
			assert n['reminded_count'] == 1 and 'Ama' in n['nudge_text']
			assert store.set_status(a['id'], 'done') is True
			assert store.radar(days=14, today=today)['overdue_count'] == 0

		pg_store = MeetingFollowthroughStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(MeetingFollowthroughStore(db_path=tmp_path / 'ft.db'))

	def test_scheduler_assistant_pg_parity(self, pg_uri, tmp_path):
		from core.scheduler_assistant import (SchedulerAssistantStore,
											  find_slots, parse_participants)

		def exercise(store):
			store.add_busy('2026-12-21T08:00:00Z', '2026-12-21T09:00:00Z',
						   label='Hold')
			busy = store.busy_blocks()
			assert len(busy) == 1
			parts = parse_participants('Ama:+03:00,Kofi:-05:00')
			slots = find_slots(busy, parts, '2026-12-21', days=1,
							   duration_minutes=60, limit=3)
			assert slots and slots[0]['fairness_penalty'] == 0.0
			assert all(not s['start_utc'].startswith('2026-12-21T08:')
					   for s in slots)
			assert len(store.list_busy()) == 1

		pg_store = SchedulerAssistantStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(SchedulerAssistantStore(db_path=tmp_path / 'sched.db'))

	def test_flight_price_watch_pg_parity(self, pg_uri, tmp_path):
		from core.flight_price_watch import FlightPriceWatchStore

		def exercise(store):
			w = store.add_watch('NBO', 'LHR', '2027-02-01',
								return_date='2027-02-08', target_price=500)
			store.record(w['id'], price=450, airline='TestAir')
			store.record(w['id'], price=420, airline='TestAir')
			listed = store.watches()
			assert listed[0]['best_price'] == 420.0
			assert listed[0]['last_price'] == 420.0
			assert listed[0]['below_target'] is True
			assert len(store.history(w['id'])) == 2
			assert store.delete_watch(w['id']) is True
			assert store.watches() == []

		pg_store = FlightPriceWatchStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(FlightPriceWatchStore(db_path=tmp_path / 'flights.db'))

	def test_recording_to_notes_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.recording_to_notes import RecordingNotesStore, resolve_due

		assert resolve_due('tomorrow', today=_dt.date(2026, 12, 21)) == '2026-12-22'
		assert resolve_due('end of week', today=_dt.date(2026, 12, 21)) == '2026-12-25'
		assert resolve_due('end of day', today=_dt.date(2026, 12, 21)) == '2026-12-21'
		assert resolve_due('2027-01-05') == '2027-01-05'
		assert resolve_due('whenever') == ''

		def exercise(store):
			row = store.record_processing('Sync', '/tmp/a.wav', 'hello actions',
										  'm1', 2, 1, 1)
			got = store.get_recording(row['id'])
			assert got['transcript'] == 'hello actions'
			assert got['actions_count'] == 2
			assert len(store.recordings()) == 1
			assert store.get_recording('nope') is None

		pg_store = RecordingNotesStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(RecordingNotesStore(db_path=tmp_path / 'recordings.db'))

	def test_hosting_planner_pg_parity(self, pg_uri, tmp_path):
		from core.hosting_planner import HostingPlannerStore

		def exercise(store):
			ev = store.create_event('Dinner party', event_date='2026-12-24',
									location='Home', expected_guests=6)
			g1 = store.add_guest(ev['id'], 'Ama', contact='a@x.com')
			g2 = store.add_guest(ev['id'], 'Kofi')
			store.set_rsvp(g1['id'], 'accepted', plus_ones=1)
			store.set_rsvp(g2['id'], 'declined')
			store.add_menu_item(ev['id'], 'Pilau', kind='food', recipe_id='r1')
			summary = store.summary(ev['id'])
			assert summary['confirmed_headcount'] == 2
			assert summary['by_status']['accepted'] == 1
			assert summary['menu'][0]['recipe_id'] == 'r1'
			invite = store.invite_text(g1['id'])
			assert 'Ama' in invite['invite_text'] and '2026-12-24' in invite['invite_text']

		pg_store = HostingPlannerStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(HostingPlannerStore(db_path=tmp_path / 'hosting.db'))

	def test_inbox_triage_pg_parity(self, pg_uri, tmp_path):
		from core.inbox_triage import InboxTriageStore

		msgs = [
			{'id': 'm1', 'subject': 'URGENT overdue invoice',
			 'from': 'Billing <b@corp.example>', 'snippet': 'Pay now'},
			{'id': 'm2', 'subject': '50% off sale unsubscribe',
			 'from': 'Deals <d@shop.example>', 'snippet': 'Sale ends'},
		]

		def exercise(store):
			out = store.ingest(msgs, vip_senders=['corp.example'])
			assert out['added'] == 2
			items = store.items(status='new')
			assert items[0]['msg_key'] == 'm1' and items[0]['bucket'] == 'high'
			assert store.ingest(msgs)['skipped_duplicates'] == 2
			assert store.set_status(items[0]['id'], 'done')['status'] == 'done'
			assert store.stats()['by_bucket']['newsletter'] == 1

		pg_store = InboxTriageStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(InboxTriageStore(db_path=tmp_path / 'inbox.db'))

	def test_focus_blocks_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.focus_blocks import FocusBlocksStore, plan_blocks

		def exercise(store):
			day = _dt.date(2026, 12, 21)
			busy = [(_dt.datetime(2026, 12, 21, 9, tzinfo=_dt.timezone.utc),
					 _dt.datetime(2026, 12, 21, 10, tzinfo=_dt.timezone.utc))]
			result = plan_blocks(
				[{'title': 'Deep work', 'estimate_minutes': 75,
				  'due_date': '2026-12-21', 'priority': 1}],
				busy, day, horizon_days=1, block_minutes=25)
			assert len(result['blocks']) == 3 and not result['unscheduled']
			stored = store.add_blocks(result['blocks'])
			assert len(store.blocks_on('2026-12-21')) == 3
			assert store.set_status(stored[0]['id'], 'done') is True
			summary = store.day_summary('2026-12-21')
			assert summary['done_minutes'] == 25

		pg_store = FocusBlocksStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(FocusBlocksStore(db_path=tmp_path / 'focus.db'))

	def test_trip_expenses_pg_parity(self, pg_uri, tmp_path):
		from core.trip_expenses import TripExpensesStore

		def exercise(store):
			store.add_expense('Coast trip', 3000, 'Ama', title='Hotel',
							  split_among='Ama,Kofi,Zuri')
			store.add_expense('Coast trip', 1200, 'Kofi', title='Fuel',
							  split_among='Ama,Kofi')
			s = store.summary('Coast trip')
			assert s['settlements']['KES']['balances'] == {
				'Ama': 1400.0, 'Kofi': -400.0, 'Zuri': -1000.0}
			assert store.trips() == ['Coast trip']
			assert len(store.expenses('coast trip')) == 2

		pg_store = TripExpensesStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(TripExpensesStore(db_path=tmp_path / 'tripexp.db'))

	def test_local_services_pg_parity(self, pg_uri, tmp_path):
		from core.local_services import LocalServicesStore

		def exercise(store):
			store.add_provider('Good Plumber', trade='plumber', area='Westlands',
							   vetted=True)
			store.add_provider('New Plumber', trade='plumber', area='Westlands')
			store.log_job('Good Plumber', description='Fix leak', cost=5000,
						  rating=5)
			store.log_job('Good Plumber', description='Tap', cost=2000, rating=4)
			recs = store.recommend('plumber')
			assert recs[0]['name'] == 'Good Plumber'
			assert recs[0]['avg_rating'] == 4.5 and recs[0]['jobs'] == 2
			assert recs[1]['avg_rating'] is None
			hist = store.provider_history('good plumber')
			assert hist['total_spent'] == 7000.0 and len(hist['jobs']) == 2

		pg_store = LocalServicesStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(LocalServicesStore(db_path=tmp_path / 'svc.db'))

	def test_energy_dashboard_pg_parity(self, pg_uri, tmp_path):
		from core.energy_dashboard import EnergyDashboardStore

		def exercise(store):
			for date, usage, cost in [('2026-09-01', 400, 4000),
									  ('2026-10-01', 420, 4200),
									  ('2026-11-01', 410, 4100),
									  ('2026-12-01', 700, 7000)]:
				store.add_reading('electricity', date, usage, unit='kWh',
								  cost=cost, currency='KES')
			t = store.trend('electricity')
			assert t['points'][3]['spike'] is True
			assert t['points'][1]['delta_pct'] == 5.0
			assert t['total_cost_known'] == 19300.0
			assert store.summary()['tracked'] == ['electricity']

		pg_store = EnergyDashboardStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(EnergyDashboardStore(db_path=tmp_path / 'energy.db'))

	def test_assets_register_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.assets_register import AssetsRegisterStore

		today = _dt.date.today()
		bought = (today - _dt.timedelta(days=340)).isoformat()

		def exercise(store):
			a = store.add_asset('Laptop', category='electronics',
								purchase_date=bought, purchase_price=120000,
								currency='KES', warranty_months=12, receipt_id='r1')
			assert a['receipt_id'] == 'r1' and a['warranty_until']
			store.log_service(a['id'], description='Battery swap', cost=8000)
			r = store.radar(days=90, today=today)
			assert [x['name'] for x in r['warranty_expiring']] == ['Laptop']
			assert r['purchase_value_by_currency'] == {'KES': 120000.0}
			hist = store.service_history(a['id'])
			assert len(hist['services']) == 1 and hist['service_spend'] == 8000.0
			assert hist['asset']['name'] == 'Laptop'

		pg_store = AssetsRegisterStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(AssetsRegisterStore(db_path=tmp_path / 'assets.db'))

	def test_screening_radar_pg_parity(self, pg_uri, tmp_path):
		import datetime as _dt

		from core.screening_radar import ScreeningRadarStore

		today = _dt.date.today()
		last = (today - _dt.timedelta(days=350)).isoformat()

		def exercise(store):
			s = store.add_screening('Ama', 'Flu vaccine', interval_days=365,
									last_done=last)
			out = store.log_done(s['id'], done_date=today.isoformat(),
								 provider='Clinic')
			assert out['next_due'] == (today + _dt.timedelta(days=365)).isoformat()
			store.add_screening('Kofi', 'Unscheduled')
			r = store.radar(days=60, today=today)
			assert r['counts']['unknown'] == 1 and r['counts']['overdue'] == 0
			hist = store.history(s['id'])
			assert len(hist['completions']) == 1
			assert len(store.screenings(person='ama')) == 1

		pg_store = ScreeningRadarStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(ScreeningRadarStore(db_path=tmp_path / 'scr.db'))

	def test_lab_trends_pg_parity(self, pg_uri, tmp_path):
		from core.lab_trends import LabTrendsStore

		def exercise(store):
			for date, val in [('2026-03-01', 5.9), ('2026-06-01', 6.1),
							  ('2026-12-01', 6.4)]:
				store.add_result('Ama', 'HbA1c', val, date, unit='%',
								 ref_low=4.0, ref_high=5.6)
			t = store.trend('Ama', 'hba1c')
			assert t['latest_flag'] == 'high' and t['delta_first_to_latest'] == 0.5
			assert len(store.out_of_range('Ama')) == 1
			assert store.list_tests('ama')[0]['readings'] == 3

		pg_store = LabTrendsStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(LabTrendsStore(db_path=tmp_path / 'labs.db'))

	def test_review_evidence_pg_parity(self, pg_uri, tmp_path):
		from core.review_evidence import ReviewEvidenceStore

		decs = [{'id': 'dec-1', 'decision': 'Adopt PG', 'rationale': 'concurrency',
				 'outcome': 'yes', 'actual': 'done', 'expected_outcome': 'no loss',
				 'created_at': 1767225600.0}]

		def exercise(store):
			out = store.import_decisions('2026-H1', decs)
			assert out['added'] == 1
			again = store.import_decisions('2026-H1', decs)
			assert again['added'] == 0 and again['skipped_duplicates'] == 1
			store.add_item('2026-H1', 'Launched v2', category='delivery',
						   detail='Cut drop-off')
			pack = store.pack('2026-H1')
			assert pack['item_count'] == 2
			assert 'Adopt PG' in pack['pack_text']
			assert store.periods() == ['2026-H1']

		pg_store = ReviewEvidenceStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(ReviewEvidenceStore(db_path=tmp_path / 'review.db'))

	def test_proactive_scan_pg_parity(self, pg_uri, tmp_path):
		from core.proactive_scan import ProactiveScanStore, run_sweep

		sources = {
			'bills': lambda: [{'kind': 'bill_overdue', 'severity': 'high',
							   'message': 'Rent overdue'}],
			'broken': lambda: (_ for _ in ()).throw(RuntimeError('down')),
		}

		def exercise(store):
			findings = run_sweep(sources)
			assert [f['kind'] for f in findings] == ['bill_overdue', 'source_error']
			row = store.record_run(findings)
			assert row['findings_count'] == 2
			latest = store.latest()
			assert latest['id'] == row['id']
			assert latest['findings'][1]['severity'] == 'warning'
			assert len(store.runs()) == 1

		pg_store = ProactiveScanStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(ProactiveScanStore(db_path=tmp_path / 'scan.db'))

	def test_grocery_list_pg_parity(self, pg_uri, tmp_path):
		from core.grocery_list import GroceryListStore

		def exercise(store):
			a = store.add_item('Milk', qty=2, unit='l')
			b = store.add_item('milk', qty=1, unit='l')
			assert b['merged'] is True and b['qty'] == 3.0
			assert b['id'] == a['id']
			store.add_item('Eggs', qty=12, unit='pc')
			out = store.set_status(a['id'], 'bought')
			assert out['bought_at'] is not None
			stats = store.stats()
			assert stats['by_status'] == {'pending': 1, 'bought': 1, 'skipped': 0}
			assert store.clear_finished() == 1
			assert len(store.list_items(status='pending')) == 1

		pg_store = GroceryListStore(pg_uri=pg_uri)
		assert pg_store._pg is True
		exercise(pg_store)
		exercise(GroceryListStore(db_path=tmp_path / 'grocery.db'))

	def test_sqlite_mode_unchanged(self, tmp_path):
		from core.llm_budgets import LlmBudgetStore

		store = LlmBudgetStore(db_path=tmp_path / 'budgets.db')
		assert store._pg is False
		store.set_budget('chat', 500)
		assert store.budget_for('chat') == 500
		assert store.budgets()[0]['daily_token_limit'] == 500
