#!/usr/bin/env python3
"""Standalone Thuon job worker (no web server required).

Executes due scheduled jobs (pipeline / capability kinds) from the
shared jobs.db. This is the queue-worker half of the local scheduler:
the web server can stop while scheduled pipelines keep firing.

Usage:
  uv run python scripts/job_worker.py --once      # run due jobs once, print summary, exit
  uv run python scripts/job_worker.py             # daemon loop (polls every --poll-s seconds)

Environment overlay: set THUON_ENV=staging to isolate connector
credentials per environment (connector_credentials.staging.json).
chat_query jobs are reported as unsupported here — they need the web
chat stack and stay with the web server's runner.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'thuon_platform'))

from core.bundle import pipelines_dir  # noqa: E402
from core.job_scheduler import JobRunner, JobStore  # noqa: E402


def execute_job(job: dict) -> dict:
    """Run one due job; returns a small summary (full outputs stay in artifacts/logs)."""
    from capabilities.sub_workflow import _PlatformShim
    from core.pipeline_runner import PipelineRunner

    kind = str(job.get('kind') or '')
    target = str(job.get('target') or '')
    params = job.get('params') if isinstance(job.get('params'), dict) else {}
    if kind == 'pipeline':
        import yaml

        spec = None
        for ext in ('.yaml', '.yml'):
            path = pipelines_dir() / f'{target}{ext}'
            if path.exists():
                spec = yaml.safe_load(path.read_text(encoding='utf-8'))
                break
        if not spec:
            raise ValueError(f'pipeline {target!r} not found')
        PipelineRunner(_PlatformShim()).run(spec, params or {})
        return {'kind': kind, 'pipeline': target}
    if kind == 'capability':
        proxy = _PlatformShim().__getattr__(target)
        raw = proxy(**(params or {}))
        status = raw.get('status') if isinstance(raw, dict) else 'success'
        return {'kind': kind, 'capability': target, 'result_status': status}
    raise ValueError(f'job kind {kind!r} needs the web server (worker supports pipeline/capability)')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Thuon standalone job worker')
    parser.add_argument('--once', action='store_true', help='run due jobs once and exit')
    parser.add_argument('--poll-s', type=int, default=15, help='daemon poll interval seconds')
    args = parser.parse_args(argv)

    store = JobStore()
    runner = JobRunner(store)
    runner.register_executor(execute_job)

    if args.once:
        due = store.due_jobs()
        results = []
        for job in due:
            outcome = runner.run_job(job, scheduled=True)
            results.append({'job_id': job.get('id'), 'name': job.get('name'),
                            'status': outcome.get('status'), 'error': outcome.get('error', '')})
        print(json.dumps({'due': len(due), 'results': results}, indent=2))
        return 0

    print(f'thuon job worker polling every {args.poll_s}s (Ctrl-C to stop)', flush=True)
    try:
        while True:
            for job in store.due_jobs():
                outcome = runner.run_job(job, scheduled=True)
                print(f"[{time.strftime('%H:%M:%S')}] {job.get('name')} -> {outcome.get('status')}", flush=True)
            time.sleep(max(1, int(args.poll_s)))
    except KeyboardInterrupt:
        return 0


if __name__ == '__main__':
    sys.exit(main())
