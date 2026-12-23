"""Cheap bounded admission before external identity/auth work.

This is a process safety bound, not the paid-operation quota. It never keys on
bearer tokens. On Render every request reaches uvicorn from one of a few proxy
IPs, so the socket peer made one shared bucket for all visitors (audit
2026-11-29: one client could lock everyone out of sign-in). The key is now the
client identity the paid limiter already trusts: the right-most X-Forwarded-For
hop written by the trusted proxy (acs_rate_limit.client_identity), never a value
the client controls; without one it stays the socket peer.
"""
from __future__ import annotations
import asyncio
from collections import OrderedDict
import threading
import time


class AdmissionRejected(Exception):
    def __init__(self, status):
        self.status = status
        self.code = 'ACS_RATE_LIMITED' if status == 429 else 'ACS_AUTH_UNAVAILABLE'


class AdmissionGate:
    def __init__(self, *, concurrency=16, per_minute=120, global_per_minute=1200,
                 max_peers=4096, clock=time.monotonic, read_queue=96, read_timeout=3.5):
        self.concurrency, self.per_minute = concurrency, per_minute
        self.global_per_minute, self.max_peers = global_per_minute, max_peers
        self.clock, self.lock = clock, threading.Lock()
        self.peers, self.active = OrderedDict(), 0
        self.global_window, self.global_count = clock(), 0
        self.read_queue, self.read_timeout = read_queue, read_timeout
        self.waiting = OrderedDict()

    def acquire(self, scope, *, ticket=None):
        peer = identity(scope)
        with self.lock:
            now = self.clock()
            if now-self.global_window >= 60:
                self.global_window, self.global_count = now, 0
            while self.peers and next(iter(self.peers.values()))[0] <= now-60:
                self.peers.popitem(last=False)
            prior = self.peers.get(peer)
            count = prior[1] if prior and now-prior[0] < 60 else 0
            if count >= self.per_minute or self.global_count >= self.global_per_minute:
                raise AdmissionRejected(429)
            if prior is None and len(self.peers) >= self.max_peers:
                # No eviction of live quota windows: new identities fail closed.
                raise AdmissionRejected(429)
            self.peers[peer] = (prior[0] if count else now, count+1)
            if not count:
                self.peers.move_to_end(peer)
            self.global_count += 1
            if self.active >= self.concurrency or (ticket is not None and self.waiting):
                if (ticket is not None and len(self.waiting) < self.read_queue
                        and sum(p == peer for p in self.waiting.values()) < 8):
                    self.waiting[ticket] = peer
                    return None
                raise AdmissionRejected(503)
            self.active += 1
        return self.release

    async def acquire_read(self, scope):
        """Absorb short project-list bursts without recharging the rate limit.

        Wait outside the thread pool. Sign-in and other operations retain
        immediate admission and can take a free slot before a queued read.
        """
        ticket = object()
        release = self.acquire(scope, ticket=ticket)
        if release is not None:
            return release
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.read_timeout
        try:
            while True:
                await asyncio.sleep(0.01)
                if loop.time() >= deadline:
                    raise AdmissionRejected(503)
                with self.lock:
                    if self.active < self.concurrency and next(iter(self.waiting)) is ticket:
                        self.active += 1
                        return self.release
        finally:
            with self.lock:
                self.waiting.pop(ticket)

    def release(self):
        with self.lock:
            self.active -= 1


def identity(scope):
    """The visitor's address as the trusted proxy saw it, else the socket peer. An IPv6
    visitor is its /64: one phone holds all of it and could take a new address each time."""
    peer = str((scope.get('client') or ('unknown',))[0])[:256]
    try:
        import acs_rate_limit as RL
        found = RL.client_identity(scope.get('headers') or [], peer)
    except Exception:
        return peer
    return RL.visitor_network(found if found and found != RL.UNKNOWN_IDENTITY else peer)


GATE = AdmissionGate()


async def run(scope, function, *args, queue_read=False, **kwargs):
    """A cancelled HTTP task cannot release a still-running outbound slot."""
    release = await GATE.acquire_read(scope) if queue_read else GATE.acquire(scope)
    def worker():
        try:
            return function(*args, **kwargs)
        finally:
            release()
    # Shield preserves the thread-owned permit until actual completion. The
    # configured urllib timeout bounds that work independently of the client.
    task = asyncio.create_task(asyncio.to_thread(worker))
    def observe(done):
        if not done.cancelled():
            done.exception()  # consume an error when the HTTP caller disconnected
    task.add_done_callback(observe)
    return await asyncio.shield(task)
