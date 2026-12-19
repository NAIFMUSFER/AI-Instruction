#!/usr/bin/env python3
"""Check design saturation, idempotency, recovery and fallback without contacting a provider.

Run from an ACS checkout using python -B tests/performance/design_worker_capacity.py.
Exercises the workspace ASGI middleware and real designer worker threads. All
storage, identities, ledger, quota decisions and provider responses are synthetic.
"""
import asyncio
import json
import os
import sys
import threading


async def measure():
    import workspace_loopback as bench
    bench.isolate()
    os.environ.update(ACS_DESIGNER_USER_IDS='*', ACS_DESIGN_REFERENCES='0', ACS_LOG_LEVEL='error')
    import acs_openai_design as design
    import acs_workspace_http as http
    from test_workspace_job_lifecycle import JobsTable, Workspace, Allow

    if not http.SPEND.memory_backend_in_use():
        raise RuntimeError('Synthetic ledger unavailable')
    table, limiter = JobsTable(), Allow()
    middleware = http.WorkspaceMiddleware(None)
    pause, all_active, refused = threading.Event(), threading.Event(), threading.Event()
    workers, fallback = [], []
    lock = threading.Lock()

    async def authorize(scope, send):
        scope['state']['authenticated_user_id'] = scope['actor']
        return True

    def respond(*args, **kwargs):
        with lock:
            workers.append(threading.current_thread())
            if len(workers) == bench.CAPACITY:
                all_active.set()
        if not pause.wait(30):
            raise RuntimeError('Synthetic worker timed out')
        raise design.OA.Interrupted('simulated interrupted response')

    def service_refusal(*args, **kwargs):
        workers.append(threading.current_thread())
        refused.set()
        raise design.OA.Unavailable('429')

    def begin(project_id, job_id, *args, **kwargs):
        fallback.append(job_id)
        return {'kind': design.DW.KIND, 'session_id': 'sesn_inert_' + job_id}

    async def start(n):
        scope = {'type': 'http', 'path': f'/v1/projects/{bench.project(n)}/workspace',
                 'method': 'POST', 'actor': bench.actor(n), 'headers': [],
                 'state': {}, 'client': (bench.HOST, 1)}
        command = dict(action='design', brief='فيلا على أرض ٢٠ في ٢٥', confirmed=True,
                       expected_head=None, job_id=bench.job(n))
        events = []

        async def receive():
            return {'type': 'http.request', 'body': json.dumps(command).encode(), 'more_body': False}

        async def send(payload):
            events.append(payload)

        await middleware(scope, receive, send)
        result = json.loads(events[1]['body'])
        if result.get('ok') and result['job']['id'] != command['job_id']:
            raise RuntimeError('Incorrect design receipt')
        return [events[0]['status'], result.get('error', {}).get('code') or result.get('job', {}).get('state')]

    def counts():
        return dict(starts=len(workers), managed=len(fallback), holds=len(http.SPEND.MEMORY.rows),
                    quota=len(limiter.calls), inserted=len(table.rows))

    async def drain(threads):
        for worker in threads:
            await asyncio.to_thread(worker.join, 5)
            if worker.is_alive():
                raise RuntimeError('Synthetic worker did not end')

    # The process runs only this probe. Neither provider is given a credential.
    http.AUTH.authorize_asgi = authorize
    http.SESSION.authenticated_supabase_plan_store = lambda scope: table
    http.SERVICE.workspace = lambda *args: Workspace()
    http.RL.default_limiter = lambda: limiter
    design.OA.enabled = lambda: True
    design.OA.respond = respond
    design.DW.begin = begin

    size = bench.CAPACITY
    try:
        first = [await start(i) for i in range(size)]
        if not await asyncio.to_thread(all_active.wait, 10):
            raise RuntimeError(f'Initial workers did not start {first}, {counts()}')
        initial = counts()
        replay = await start(0)
        extra = await start(size)
        saturated = counts()
        bench.send_result(first=first, before=initial, replay=replay, extra=extra, after=saturated)
    finally:
        pause.set()
        await drain(workers)

    # Once seats are free, an upstream refusal should still reach the managed backup.
    design.OA.respond = service_refusal
    recovered = await start(size + 1)
    if not await asyncio.to_thread(refused.wait, 10):
        raise RuntimeError('Primary worker did not recover')
    await drain(workers[size:])
    backup_once = fallback == [bench.job(size + 1)]
    bench.send_result(upstream_429=recovered, final=counts(), fallback_once=backup_once)
    expected = dict(starts=size, managed=0, holds=size, quota=size, inserted=size)
    return (first == [[202, 'RUNNING']] * size and replay == [202, 'RUNNING']
            and extra == [503, 'GENERATION_BUSY'] and saturated == initial == expected
            and recovered == [202, 'RUNNING'] and backup_once)


if __name__ == '__main__':
    sys.exit(0 if asyncio.run(measure()) else 1)
