"""Bound streamed input before any framework JSON/multipart parser runs."""
from __future__ import annotations
import asyncio
import time
import acs_api_errors as E


async def bounded_body(scope, receive, max_bytes, *, deadline_seconds=30):
    lengths=[v for k,v in scope.get('headers',[]) if k.lower()==b'content-length']
    if len(lengths)>1:
        raise E.AcsApiError(E.ACS_BAD_REQUEST)
    if lengths:
        try:
            declared=int(lengths[0])
            if declared<0: raise ValueError()
        except (TypeError,ValueError):
            raise E.AcsApiError(E.ACS_BAD_REQUEST) from None
        if declared>max_bytes:
            raise E.AcsApiError(E.ACS_PAYLOAD_TOO_LARGE)
    body=bytearray()
    deadline=time.monotonic()+deadline_seconds
    while True:
        try:
            remaining=deadline-time.monotonic()
            if remaining<=0: raise asyncio.TimeoutError()
            message=await asyncio.wait_for(receive(),remaining)
        except asyncio.TimeoutError:
            raise E.AcsApiError(E.ACS_BAD_REQUEST, 'انتهت مهلة إرسال الطلب قبل اكتماله.',status=408) from None
        if not isinstance(message,dict):raise E.AcsApiError(E.ACS_BAD_REQUEST)
        if message.get('type')=='http.disconnect':return None
        if message.get('type')!='http.request':raise E.AcsApiError(E.ACS_BAD_REQUEST)
        chunk=message.get('body',b'')
        if not isinstance(chunk,(bytes,bytearray)):raise E.AcsApiError(E.ACS_BAD_REQUEST)
        # Check before extend: never copy an already oversized chunk.
        if len(body)+len(chunk)>max_bytes:raise E.AcsApiError(E.ACS_PAYLOAD_TOO_LARGE)
        body.extend(chunk)
        if not message.get('more_body',False):break
    if lengths and declared!=len(body):raise E.AcsApiError(E.ACS_BAD_REQUEST)
    return bytes(body)


def replay(body, receive):
    sent=False
    async def bounded_receive():
        nonlocal sent
        if not sent:
            sent=True
            return {'type':'http.request','body':body,'more_body':False}
        return await receive()
    return bounded_receive


# Every route that takes a body has its own cap (workspace 128 KB, plan sources
# 10 MB, uploads 12 MB, sign-in 32 KB), except the FastAPI routes that parse a
# body model before their own guard: the admin designer routes read a 28 MB
# body without a token (audit 2026-11-29, +134 MB on a 512 MB instance).
GLOBAL_MAX_BYTES = 16 * 1024 * 1024
ADMIN_MAX_BYTES = 16 * 1024


class BodyCap:
    """Refuses a declared body over the global cap, and any admin body that is
    unbounded or over 16 KB, before a parser or a guard reads it."""

    def __init__(self, app, global_max=GLOBAL_MAX_BYTES, admin_max=ADMIN_MAX_BYTES):
        self.app, self.global_max, self.admin_max = app, global_max, admin_max

    async def __call__(self, scope, receive, send):
        if scope.get('type') != 'http':
            return await self.app(scope, receive, send)
        lengths = [v for k, v in scope.get('headers', []) if k.lower() == b'content-length']
        declared = None
        if len(lengths) == 1:
            try:
                declared = int(lengths[0])
            except (TypeError, ValueError):
                declared = None
        admin = scope.get('path', '').startswith('/admin/') and scope.get('method') in ('POST', 'PUT', 'PATCH')
        chunked = any(k.lower() == b'transfer-encoding' for k, _ in scope.get('headers', []))
        too_big = (declared is not None and declared > self.global_max) or (
            admin and (declared is None and chunked or (declared or 0) > self.admin_max))
        if not too_big:
            return await self.app(scope, receive, send)
        err = E.AcsApiError(E.ACS_PAYLOAD_TOO_LARGE)
        body = __import__('json').dumps(err.envelope(E.new_request_id()), ensure_ascii=False).encode('utf-8')
        await send({'type': 'http.response.start', 'status': err.status,
                    'headers': [(b'content-type', b'application/json; charset=utf-8'), (b'connection', b'close')]})
        await send({'type': 'http.response.body', 'body': body})
