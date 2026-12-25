"""Bounded worker progress; carries no authentication or approval authority."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import re

_channel = ContextVar('acs_workspace_progress', default=None)
_resume = ContextVar('acs_workspace_resume', default=None)
_phase = ContextVar('acs_workspace_phase', default='UNDERSTANDING')
_planning_system = ContextVar('acs_workspace_planning_system', default=None)
_job = ContextVar('acs_workspace_job', default=None)
_ask = ContextVar('acs_workspace_spend_ask', default=None)
PHASES = frozenset({'UNDERSTANDING','LAYOUT','ROOM_DETAILS','REVIEW','SAVING'})
# The job a dedicated worker process serves (acs_generation_job._child): one job
# per process, so the threads the generation starts inside it read it too. Never
# set in the server process, where several jobs share threads.
_PROCESS = {'job_id': None, 'sink': None, 'ask': None}
_JOB_ID = re.compile(r'^[A-Za-z0-9_-]{1,64}$')

@contextmanager
def channel(callback, resume=None, job_id=None, ask=None):
    c = _channel.set(callback)
    r = _resume.set(resume)
    j = _job.set(job_id if isinstance(job_id, str) and _JOB_ID.match(job_id) else None)
    a = _ask.set(ask if callable(ask) else None)
    try:
        yield
    finally:
        _channel.reset(c)
        _resume.reset(r)
        _job.reset(j)
        _ask.reset(a)

def worker(job_id, sink, ask=None):
    """Name the job this worker process serves, where its usage records go, and
    whom it asks before each AI request."""
    _PROCESS.update(job_id=job_id if isinstance(job_id, str) and _JOB_ID.match(job_id) else None,
                    sink=sink if callable(sink) else None, ask=ask if callable(ask) else None)

def may_send(number=None):
    """Before an AI request of a job (``number``: its place in the job's count,
    when known): whether the server's money ledger lets it go. The server
    answers; no answer, or any failure to ask, is a no. Where no job asks (a
    direct call outside a workspace job), nothing is held and it goes."""
    ask = _ask.get() or _PROCESS['ask']
    if ask is None:
        return True
    try:
        return ask({'spend_ask': {'request': number if type(number) is int else None}}) is True
    except Exception:
        return False

def current_job():
    """The workspace job id the running AI request belongs to, or None."""
    return _job.get() or _PROCESS['job_id']

def usage(record):
    """One AI request's tokens and estimated cost, for the job's measurement.

    Sent beside the progress events, never as one: it moves no phase and no count."""
    callback = _channel.get() or _PROCESS['sink']
    if callback is None or not isinstance(record, dict):
        return
    callback({'usage': record})

def refused(provider, status, kind=''):
    """A text service's refusal, handed to the server process (acs_openai.heard tells the
    owner there: a worker's own alert is lost with it). False where no job is listening."""
    callback = _channel.get() or _PROCESS['sink']
    if callback is None:
        return False
    callback({'refused': {'provider': provider, 'status': status, 'kind': kind}})
    return True

def saved():
    return _resume.get()

@contextmanager
def resuming(checkpoint):
    token = _resume.set(checkpoint)
    try:
        yield
    finally:
        _resume.reset(token)

def spent(count):
    emit(_phase.get(), provider_calls=count)

@contextmanager
def planning_policy(system):
    token = _planning_system.set(system)
    try:
        yield
    finally:
        _planning_system.reset(token)

def planning_system(stage):
    return _planning_system.get() if stage in {'outline','plan_chunk'} else None

def emit(phase, checkpoint=None, **counts):
    callback = _channel.get()
    if callback is None or phase not in PHASES:
        return
    event = {'phase':phase}
    _phase.set(phase)
    event.update({k:v for k,v in counts.items() if k in {'completed','total','provider_calls'} and type(v) is int and v >= 0})
    if checkpoint is not None:
        raw = json.dumps(checkpoint, ensure_ascii=False, allow_nan=False)
        if len(raw.encode()) > 2_000_000:
            raise ValueError('Checkpoint exceeds limit')
        event['checkpoint'] = json.loads(raw)
    callback(event)
