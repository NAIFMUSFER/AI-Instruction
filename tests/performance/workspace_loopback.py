#!/usr/bin/env python3
"""Bounded ACS capacity probe. Run on Linux using the normal ACS Python environment.

    python tests/performance/workspace_loopback.py --mode smoke
    python tests/performance/workspace_loopback.py --mode admission
    python tests/performance/workspace_loopback.py --mode full --store-ms 20
    python tests/performance/workspace_loopback.py --mode portfolio --store-ms 20

Outputs JSON lines. There is no remote target option. The client owns a temporary
Uvicorn process, a private ephemeral listener, synthetic identities, a temporary
SQLite plan store, in-memory job rows and a fake finisher. No external service
or generation model is used. Use this for regressions, never as a production SLA.
Portfolio tests 1,000 distinct empty projects and job receipts in groups of 50,
then saved-project reads with competing polls. This is not 1,000 concurrent opens.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
from collections import Counter
import copy
import hashlib
import json
import math
import multiprocessing
import os
from pathlib import Path
import resource
import secrets
import socket
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit
import uuid

ROOT = Path(__file__).resolve().parents[2]
HOST = '127.0.0.1'
CAPACITY = 3
SAVED = 16
MEMBERS = 1000
BURST = 32
MODEL = SAVED
FILES = ('model', 'gltf', 'pdf')
CLOCK = time.perf_counter


def local_only(event, args):
    if event in ('socket.bind', 'socket.connect', 'socket.sendto', 'socket.sendmsg', 'socket.getnameinfo'):
        endpoint = args[0] if event == 'socket.getnameinfo' else args[1]
        if not isinstance(endpoint, tuple) or endpoint[0] != HOST:
            raise PermissionError('Non-loopback network access disabled in capacity probe')
    if event in ('socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyaddr'):
        if args[0] != HOST:
            raise PermissionError('External resolution disabled in capacity probe')


def isolate():
    sys.addaudithook(local_only)
    os.environ.clear()
    os.environ.update(PATH=os.defpath, LANG='C.UTF-8', ACS_ENV='test',
                      ACS_JOB_CAPACITY=str(CAPACITY), OPENBLAS_NUM_THREADS='1',
                      OMP_NUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1')
    sys.path[:0] = [str(ROOT), str(ROOT / 'tests/remediation')]


# The export runner spawns a separate Python process. Apply the same safeguards there.
if __name__ == '__mp_main__':
    isolate()


def ident(group, number):
    return str(uuid.UUID(int=(group << 80) + number + 1, version=4))


def actor(n):
    return ident(1, n)


def project(n):
    return ident(2, n)


def job(n):
    return ident(3, n)


def generate(n):
    return {'action': 'generate', 'job_id': job(n), 'brief': 'موقع بعرض 20 متر',
            'requirements': [{'id': 'width', 'metric': 'site_width_m', 'expected': 20,
                              'source': 'requested', 'evidence': '20', 'confirmed': True}],
            'expected_head': None, 'option': 'A', 'confirmed': True, 'max_provider_calls': 3}


def setup(path, latency, mode, secret):
    from acs_understand_api import app
    import acs_workspace_http as http
    from acs_plan_store import SQLitePlanStore
    from acs_plan_store_port import SQLitePlanStoreAdapter
    from acs_plan_persisted_commands import execute_persisted_plan_command
    from test_connected_workspace import approvable, Runner

    if not http.SPEND.memory_backend_in_use() or http.JOB_CAPACITY != CAPACITY:
        raise RuntimeError('Test sandbox unavailable')

    db = SQLitePlanStore(path)
    rows = {}
    lock = threading.Lock()
    release = asyncio.Event()
    stats = Counter()
    # Reserve identities 0-63 for the loaded fixture and admissions.
    identities = MEMBERS + 64 if mode == 'portfolio' else MEMBERS
    users = {f'Bearer local-{n}'.encode(): actor(n) for n in range(identities)}
    owners = {project(n): actor(n) for n in range(identities)}

    class LocalStore(SQLitePlanStoreAdapter):
        def __init__(self, member):
            super().__init__(db)
            self.actor_id = member

        def workspace_snapshot(self, *args, **kwargs):
            if latency:
                time.sleep(latency)
            return super().workspace_snapshot(*args, **kwargs)

        def _request(self, method, url, payload=None, **kwargs):
            if latency:
                time.sleep(latency)
            if url == http.RL.SHARED_PATH and method == 'POST':
                return {'allowed': True}
            if not url.startswith('/rest/v1/acs_workspace_jobs?'):
                raise AssertionError('Unexpected backend call')
            with lock:
                if method == 'POST':
                    key = payload['id']
                    if self.actor_id != owners[payload['project_id']] or key in rows:
                        return []
                    stats['inserted'] += 1
                    rows[key] = copy.deepcopy(payload)
                    return [payload]
                if method != 'GET':
                    raise AssertionError('Unexpected job write')
                query = parse_qs(urlsplit(url).query)
                if 'id' not in query:  # no prior jobs for saved drafts or repair allowance
                    return []
                pid = query['project_id'][0].removeprefix('eq.')
                key = query['id'][0].removeprefix('eq.')
                row = rows.get(key)
                if self.actor_id != owners[pid] or not row or row['project_id'] != pid:
                    return []
                return [copy.deepcopy(row)]

    async def authorize(scope, send):
        member = users.get(dict(scope['headers']).get(b'authorization'))
        if member is None:
            await http.HTTP._send_json(scope, send, 401, {'ok': False})
            return False
        scope.setdefault('state', {})['authenticated_user_id'] = member
        return True

    async def idle(self, store, pid, member, command):
        # Keep every admitted job alive until the burst has ended. Never call a provider.
        stats['started'] += 1
        stats['active'] += 1
        stats['peak'] = max(stats['active'], stats['peak'])
        try:
            await release.wait()
        finally:
            stats['active'] -= 1
            held = http.JOB_HOLDS.pop(command['job_id'])
            http.SPEND.release(store, held['hold'], held['path'])

    async def reset():
        release.set()
        if http.PAID_TASKS:
            await asyncio.gather(*list(http.PAID_TASKS))
        await asyncio.sleep(0)
        release.clear()
        if http.ACTIVE_PROJECTS or http.JOB_HOLDS or http.PAID_TASKS:
            raise AssertionError('Admission resources remained allocated after release')

    async def protected(scope, receive, send):
        if dict(scope['headers']).get(b'x-local-probe') != secret:
            await http.HTTP._send_json(scope, send, 403, {'ok': False})
            return
        await app(scope, receive, send)

    http.AUTH.authorize_asgi = authorize
    http.SESSION.authenticated_supabase_plan_store = lambda s: LocalStore(s['state']['authenticated_user_id'])
    http.WorkspaceMiddleware._finish = idle

    # Empty and saved projects use the real ACL, stored revision checks and review logic.
    for n in range(identities if mode == 'portfolio' else 128):
        db.create_project(project(n), owner_id=actor(n))
    revs = {}
    if mode != 'admission':
        villa = json.loads((ROOT / 'tests/remediation/fixtures/launch_r3/villa_v3_model.json').read_text())
        for n in range(SAVED):
            store = LocalStore(actor(n))
            ws = http.SERVICE.workspace(store, project(n), actor(n))
            rev = ws.propose(villa, brief=f'مشروع سكني {n}', requirements=[],
                             expected_head=None, note='local probe')
            store.save_revision(project(n), actor_id=actor(n), revision=rev, expected_head=None)
            revs[n] = rev.id
        store = LocalStore(actor(MODEL))
        revs[MODEL] = http.SERVICE.generate_and_save(store, project(MODEL), actor(MODEL),
                                                     generate(MODEL), runner=Runner(approvable()))
        execute_persisted_plan_command(store, project(MODEL), {
            'action': 'approve', 'expected_head': revs[MODEL], 'confirmed': True,
            'acknowledge_concept_only': True}, actor_id=actor(MODEL),
            verifier=http.SERVICE.existing_geometry_verifier)
        # Synthetic completed job rows. Polling does not require a workspace snapshot.
        for n in range(MEMBERS):
            key = ident(4, n)
            rows[key] = {'id': key, 'project_id': project(n), 'created_by': actor(n),
                         'state': 'SUCCEEDED', 'revision_id': f'rev-{n}',
                         'resume_command': generate(n), 'phase': 'SAVING'}
    return protected, stats, reset, revs


async def serve(listener, channel, args, secret, temp):
    import uvicorn
    app, stats, reset, revs = setup(Path(temp) / 'plans.sqlite', args.store_ms / 1000,
                                    args.mode, secret)
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, lifespan='off',
                                            host=HOST, port=0, log_level='error', ws='none'))
    task = asyncio.create_task(server.serve(sockets=[listener]))
    while not server.started:
        if task.done():
            await task
            raise RuntimeError('Uvicorn failed to start')
        await asyncio.sleep(0.01)
    channel.send(revs)
    while True:
        command = await asyncio.to_thread(channel.recv)
        if command in ('release', 'stop'):
            await reset()
        channel.send({**stats, 'cpu_s': round(time.process_time(), 5),
                      'rss_peak_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
        if command == 'stop':
            break
    server.should_exit = True
    await task


def server_process(listener, channel, args, secret, temp, cpu):
    os.sched_setaffinity(0, {cpu})
    # Retain request serialization and logging costs without filling the output files.
    with open(os.devnull, 'w') as sink:
        sys.stdout = sink
        asyncio.run(serve(listener, channel, args, secret, temp))


def send_result(**kwargs):
    print(json.dumps(kwargs, sort_keys=True), flush=True)


def request_bytes(mode, n, secret, revs):
    command = {'action': 'state'}
    path = f'/v1/projects/{project(n)}/workspace'
    method = 'POST'
    if mode == 'health':
        path, method = '/health', 'GET'
    elif mode == 'poll':
        command = {'action': 'job', 'job_id': ident(4, n)}
    elif mode == 'active':
        command = {'action': 'job', 'job_id': job(n)}
    elif mode in FILES:
        command = {'action': 'artifact', 'format': mode, 'revision_id': revs[n]}
    elif mode == 'admit':
        command = generate(n)
    body = json.dumps(command).encode() if method == 'POST' else b''
    return (f'{method} {path} HTTP/1.1\r\nHost: {HOST}\r\nX-Local-Probe: {secret.decode()}\r\n'
            f'Authorization: Bearer local-{n}\r\nContent-Type: application/json\r\n'
            f'Content-Length: {len(body)}\r\n\r\n').encode() + body


async def exchange(reader, writer, request):
    writer.write(request)
    await writer.drain()
    header = await reader.readuntil(b'\r\n\r\n')
    lines = header.lower().split(b'\r\n')
    status = int(lines[0].split()[1])
    length = int(next(v.split(b':', 1)[1] for v in lines if v.startswith(b'content-length:')))
    if not 0 <= length < 4_000_000:
        raise ValueError('Unexpected body length')
    return status, await reader.readexactly(length)


def check(mode, n, status, body, revs):
    result = json.loads(body)
    if status != (202 if mode == 'admit' else 200) or result.get('ok') is not True:
        return f"{status}:{result.get('error', {}).get('code', 'unexpected')}"
    if mode in ('poll', 'admit', 'active'):
        wanted = (ident(4, n), 'SUCCEEDED') if mode == 'poll' else (job(n), 'RUNNING')
        if (result['job']['id'], result['job']['state']) != wanted:
            return 'incorrect-receipt'
    if mode in ('empty', 'villa') and result['head'] != revs.get(n):
        return 'incorrect-head'
    if mode == 'villa':
        if result['brief'] != f'مشروع سكني {n}':
            return 'incorrect-project'
        if not (result.get('room_sizes') or {}).get('clear'):
            return 'missing-room-sizes'
        packet = result['review_packet']
        if hashlib.sha256(packet['payload_json'].encode()).hexdigest() != packet['payload_sha256']:
            return 'incorrect-review-packet'
        if json.loads(packet['payload_json'])['revision']['id'] != revs[n]:
            return 'incorrect-review-revision'
    if mode in FILES:
        raw = base64.b64decode(result['data_base64'], validate=True)
        if result['revision_id'] != revs[n] or hashlib.sha256(raw).hexdigest() != result['receipt']['artifact_sha256']:
            return 'incorrect-artifact'
        if mode == 'pdf' and not (raw.startswith(b'%PDF-') and b'%%EOF' in raw[-1024:]):
            return 'incorrect-pdf'
        if mode == 'gltf' and not json.loads(raw).get('meshes'):
            return 'incorrect-gltf'
    return str(status)


def metrics(samples, elapsed):
    durations = sorted(t * 1000 for t, _, _ in samples)

    def pct(p):
        return round(durations[math.ceil(len(durations) * p) - 1], 2)
    return dict(n=len(samples), elapsed_s=round(elapsed, 3), rps=round(len(samples) / elapsed, 1),
                p50_ms=pct(.5), p95_ms=pct(.95), p99_ms=pct(.99), max_ms=pct(1),
                mean_bytes=sum(size for _, _, size in samples) // len(samples),
                outcomes=dict(Counter(code for _, code, _ in samples)))


async def run_case(address, secret, revs, name, clients, mode, user, seconds=0, rounds=1):
    start = asyncio.Event()
    ready = asyncio.Queue()
    samples = []

    async def worker(i):
        reader, writer = await asyncio.wait_for(asyncio.open_connection(*address), 10)
        ready.put_nowait(True)
        try:
            await start.wait()
            j = 0
            while j < rounds or CLOCK() < deadline:
                n = user(i, j)
                request = request_bytes(mode, n, secret, revs)
                sent = CLOCK()
                try:
                    timeout = 90 if mode in FILES else 20
                    status, body = await asyncio.wait_for(exchange(reader, writer, request), timeout)
                    elapsed = CLOCK() - sent
                    outcome = check(mode, n, status, body, revs)
                except Exception as exc:
                    samples.append((CLOCK() - sent, type(exc).__name__, 0))
                    break
                samples.append((elapsed, outcome, len(body)))
                j += 1
        finally:
            writer.close()

    workers = [asyncio.create_task(worker(i)) for i in range(clients)]
    for _ in workers:
        await asyncio.wait_for(ready.get(), 10)
    began = CLOCK()
    deadline = began + seconds
    start.set()
    await asyncio.gather(*workers)
    report = metrics(samples, CLOCK() - began)
    send_result(case=name, concurrency=clients, **report)
    return report['outcomes']


async def scenario(args, listener, conn, secret, revs):
    address = listener.getsockname()
    issues = []

    def control(command):
        conn.send(command)
        if not conn.poll(15):
            raise TimeoutError('No server control reply')
        return conn.recv()

    async def case(*a, **kw):
        before = control('stats')
        outcomes = await run_case(address, secret, revs, *a, **kw)
        after = control('stats')
        send_result(resources_for=a[0], rss_peak_kib=after['rss_peak_kib'],
                    server_cpu_ms_per_request=round((after['cpu_s'] - before['cpu_s']) * 1000 / sum(outcomes.values()), 3))
        if any(code != '200' for code in outcomes):
            issues.append(a[0])
        return outcomes

    if args.mode == 'portfolio':
        await case('four_tabs_one_revision', 4, 'villa', lambda i, j: 0)
        await case('distinct_cold_villas', SAVED - 1, 'villa', lambda i, j: i + 1)
        await case('warm_villas', 8, 'villa', lambda i, j: (i + 8 * j) % SAVED, rounds=8)
        await case('1000_empty_projects', 50, 'empty', lambda i, j: 64 + i + 50 * j, rounds=20)
        await case('1000_receipts', 50, 'poll', lambda i, j: i + 50 * j, rounds=20)
        mixed = await asyncio.gather(
            run_case(address, secret, revs, 'competing_villas', 4, 'villa',
                     lambda i, j: (i + j * 4) % SAVED, rounds=16),
            run_case(address, secret, revs, 'competing_polls', 20, 'poll',
                     lambda i, j: i + 20 * j, rounds=50))
        if mixed != [{'200': 64}, {'200': 1000}]:
            issues.append('mixed-read')
        send_result(final_state=control('stop'), issues=issues)
        return bool(issues)

    full = args.mode == 'full'
    if args.mode != 'admission':
        await case('health', 4, 'health', lambda i, j: i, rounds=20 if full else 1)
        await case('villa_first_open', SAVED, 'villa', lambda i, j: i)
        await case('approved_model', 3, 'model', lambda i, j: MODEL)
        for fmt in ('gltf', 'pdf'):
            await case('approved_' + fmt, 1, fmt, lambda i, j: MODEL)
        await case('empty_project', 16, 'empty', lambda i, j: 64 + i, seconds=4 if full else 0)
        await case('saved_villa', 8, 'villa', lambda i, j: (i + 8 * j) % SAVED, seconds=8 if full else 0)
        await case('poll', 32, 'poll', lambda i, j: (i + j * 32) % MEMBERS, seconds=5 if full else 0)
        if full:
            await case('1000_receipts', 50, 'poll', lambda i, j: i + 50 * j, rounds=20)
            # How much does opening a loaded workspace delay unrelated job reads?
            mixed = await asyncio.gather(
                run_case(address, secret, revs, 'mixed_villa', 4, 'villa',
                         lambda i, j: (i + j * 4) % SAVED, seconds=10),
                run_case(address, secret, revs, 'mixed_poll', 16, 'poll',
                         lambda i, j: (64 + i + j * 16) % MEMBERS, seconds=10))
            if any(list(outcomes) != ['200'] for outcomes in mixed):
                issues.append('mixed-read')
        send_result(read_stage=control('stats'))

    replay = await run_case(address, secret, revs, 'same_job_replay', 16, 'admit', lambda i, j: 100)
    if args.mode != 'admission':
        await case('active_job', 3, 'active', lambda i, j: 100, rounds=10 if full else 1)
    state = control('release')
    send_result(after_replay=state)
    if replay != {'202': 16} or state['started'] != 1 or state['inserted'] != 1:
        issues.append('idempotency')
    outcomes = await run_case(address, secret, revs, 'generate_burst', BURST, 'admit',
                              lambda i, j: 32 + i)
    end = control('release')
    send_result(after_burst=end)
    if (end['peak'] != CAPACITY or end['started'] - state['started'] != CAPACITY
            or end['inserted'] - state['inserted'] != CAPACITY or outcomes != {
                '202': CAPACITY, '503:GENERATION_BUSY': BURST - CAPACITY}):
        issues.append('admission-capacity')
    recovered = await run_case(address, secret, revs, 'recovery', 1, 'admit', lambda i, j: 101)
    final = control('stop')
    send_result(final_state=final)
    if recovered != {'202': 1} or final['started'] - end['started'] != 1:
        issues.append('recovery')
    send_result(issues=issues)
    return bool(issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--mode', choices=['admission', 'smoke', 'full', 'portfolio'], default='smoke')
    parser.add_argument('--store-ms', type=int, choices=[0, 5, 20, 50], default=0)
    args = parser.parse_args()
    isolate()
    cpus = sorted(os.sched_getaffinity(0))
    os.nice(10)
    os.sched_setaffinity(0, {cpus[-1]})
    ctx = multiprocessing.get_context('spawn')
    secret = secrets.token_hex(24).encode()
    with tempfile.TemporaryDirectory(prefix='acs-loopback-') as temp, socket.socket() as listener:
        listener.bind((HOST, 0))
        listener.listen(128)
        primary, child = ctx.Pipe()
        process = ctx.Process(target=server_process, args=(listener, child, args, secret, temp, cpus[0]))
        process.start()
        child.close()
        try:
            if not primary.poll(60):
                raise TimeoutError('Server did not start')
            revs = primary.recv()
            send_result(mode=args.mode, store_ms=args.store_ms, server_cpu=cpus[0], client_cpu=cpus[-1],
                        generation_slots=CAPACITY, python=sys.version.split()[0])
            failed = asyncio.run(scenario(args, listener, primary, secret, revs))
            process.join(10)
            if process.exitcode != 0:
                raise RuntimeError(f'Server exit code {process.exitcode}')
            return int(failed)
        finally:
            primary.close()
            if process.is_alive():
                process.kill()
                process.join(5)


if __name__ == '__main__':
    sys.exit(main())
