"""CI-only controlled authentication/provider; actual ACS workspace and storage.

This module is not packaged/deployed and binds loopback only. No live account,
provider key or production design is used.

With --designer the CI identity also has the ACS Designer, answered by an
offline Managed Agents stand-in (designer_fake_api through httpx.MockTransport):
no request leaves the process, no key is read and nothing is paid. The browser
test drives that stand-in's sessions through the loopback /test-designer route.
A saved design's deliverables are copied into a SQLite stand-in for the
acs-design-files bucket (audit DB-02), shown on /test-design-objects.
"""
import argparse
import asyncio
import copy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import struct
import sys
import threading
import time
import urllib.parse
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import acs_auth as AUTH
import acs_auth_gateway as G
import acs_plan_http as P
import acs_workspace_http as H
import acs_workspace_service as S
import acs_plan_sources as SOURCES
import acs_ready_examples as READY
import acs_plan_session as SESSION
import acs_generation_job as JOBS
from acs_plan_review import PlanError
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from test_connected_workspace import PROJECT, ACTOR, model, approvable

# The shipped page signs in only from the official site's origin, which is also
# the only origin the deployed backend's CORS accepts. Read it from the page.
OFFICIAL_ORIGIN = re.search(r'OFFICIAL_ORIGIN\s*=\s*"([^"]+)"', (
    Path(__file__).resolve().parents[2] / 'public/app/boot/api-base.js').read_text(encoding='utf-8')).group(1)


# Launch test round 1 (2026-12-02): a brief naming LAUNCH_FIXTURE:<name> builds the
# saved live revision in tests/remediation/fixtures/launch_round1/<name>.json (with
# its automatic roof), so the shipped review plan is checked on the real clinic and
# warehouse (test_launch_deliverables_browser.cjs). No provider is involved.
LAUNCH_FIXTURES=Path(__file__).resolve().parent/'fixtures'/'launch_round1'
KEEP_ALIVE_S=120   # longer than any pause of a browser case between two requests


def launch_fixture(brief):
    found=re.search(r'LAUNCH_FIXTURE:([a-z0-9_]+)',brief or '')
    if not found:
        return None
    from acs_roof import with_default_roof
    building=json.loads((LAUNCH_FIXTURES/(found.group(1)+'.json')).read_text(encoding='utf-8'))
    building.pop('_source',None)
    return with_default_roof(building)[0]


def fixture_building(brief, requirements, plot=None, option='A'):
    launch=launch_fixture(brief)
    if launch is not None:
        return launch
    kind='warehouse' if 'مستودع' in brief else 'residential'
    if kind!='residential' or not any(r.get('metric')=='unit_count' for r in requirements):
        # FB-01: the synthetic warehouse has a staff exit, since the interim exit gate holds
        # approval of a warehouse with no personnel exit (WAREHOUSE_NO_PERSONNEL_EXIT).
        return approvable(kind)
    quantities={r['metric']:r['expected'] for r in requirements if not r.get('role')}
    if any(quantities.get(key)!=number for key,number in (
            ('site_width_m',20),('site_depth_m',20),('level_count',1),('unit_count',2))):
        raise AssertionError('Unsupported synthetic residential fixture program')
    # A deterministic, explicitly synthetic two-apartment case. The fixture's
    # east-facing entrance makes B wider than 6 m, so the later width edit keeps
    # valid reciprocal openings and access. It is not evidence of live AI output.
    if plot is not None:
        # The page now sends plot rules: the synthetic plan sits inside the
        # same buildable envelope the server derives and stamps for review.
        import acs_plot_rules
        from acs_plot_layout import propose as propose_in_envelope
        building=propose_in_envelope(brief,requirements,acs_plot_rules.resolve(plot,brief,requirements,option))
    else:
        from acs_residential_layout import propose
        building=propose(brief+'\nجهة الشارع: شرق',requirements)
    if building is None:
        raise AssertionError('Synthetic two-unit fixture cannot satisfy this program')
    template=building['levels'][0]['template']
    rooms=building['floors'].pop(template)['rooms']
    a=next(room for room in rooms if not room.get('unit_id') and room['role'] in ('corridor','entrance'))
    b=next(room for room in rooms if room.get('unit_id')=='apartment_1' and room['role']=='living')
    for room,identity in ((a,'a'),(b,'b')):
        room['id']=identity;room['name']=identity.upper();room['points'][0]['id']='light-'+identity
    building['floors']['ground']={'rooms':[a,b]+[room for room in rooms if room is not a and room is not b]}
    for level in building['levels']:level['template']='ground'
    building['meta'].update(type='residential',name='Synthetic two-apartment browser fixture',
                            acs_layout_method='ci_two_unit_geometry_fixture_v1')
    building['meta']['assumptions']=[
        'نموذج اصطناعي لاختبار برنامج شقتين؛ ليس ناتجًا عن استدعاء مزود حي.',
        *(['المدخل الشرقي اختيار ثابت لهذا الاختبار، وليس جهة شارع أكدها المستخدم.'] if plot is None else []),
        *[item for item in building['meta']['assumptions'] if not item.startswith('توزيع بديل محسوب بعد تعذر')]]
    return building


PLAN_READS=[]
# Owner 2026-12-09: two «ابدأ بمثال» examples have a ready design here, read as the
# member reads public.acs_ready_examples (synthetic buildings, no provider involved).
READY_ROWS={key:{'id':key,'label':label,'brief':'مثال جاهز للاختبار: '+label+'.','requirements':[],'model':model('residential')}
            for key,label in (('villa','فيلا عائلية'),('courtyard','عمارة بفناء داخلي'))}


# Owner 2026-12-10 (option «أ»): the member's consent to an approved version being used
# as a reference design. The three database functions answer as the migration does
# (20261211120000_acs_design_references.sql): only an approved version of the member's
# own project is shared, once; a withdrawal removes it. /test-references shows the calls.
REFERENCE_PREFIX='/rest/v1/rpc/acs_design_reference_'
REFERENCES={'calls':[],'shared':set()}


def reference_rpc(store,name,payload):
    project,revision=payload.get('p_project'),payload.get('p_revision')
    REFERENCES['calls'].append({'name':name,'project':project,'revision':revision})
    key=(project,revision)
    if name=='share':
        rows=S.workspace(store,project,ACTOR).history()
        if not any(r['revision_id']==revision and r['state']=='APPROVED' for r in rows):
            from acs_plan_review import PlanError
            raise PlanError('REFERENCE_NOT_APPROVED','لا يُستخدم مرجعًا إلا تصميم معتمد من مشروعك.')
        REFERENCES['shared'].add(key)
    elif name=='withdraw':
        REFERENCES['shared'].discard(key)
    elif name!='status':
        raise AssertionError(name)
    return {'shared':key in REFERENCES['shared'],**({'owner':True} if name=='status' else {})}


def plan_read_inputs(source):
    """What a plan read was given for each floor, without the provider: for a DXF
    floor, the scale line, the text and the file's own rooms the read would see
    (/test-plan-reads)."""
    import base64
    import acs_plan_dxf as DXF
    scale=source.get('scale') or {}
    unit=scale.get('units') if scale.get('kind')=='file' else None
    drawings={sha:base64.b64decode(data) for sha,data in (source.get('cad') or {}).items()}
    return {'scale':scale,'floors':[{'level':f['level'],'dxf':f.get('dxf') in drawings,'page':f.get('page'),
            'scale_text':DXF.scale_text(f.get('view'),unit) if f.get('dxf') in drawings else '',
            'text':DXF.view_text(drawings[f['dxf']],f.get('view'),unit) if f.get('dxf') in drawings else '',
            'rooms':(DXF.view_rooms(drawings[f['dxf']],f.get('view'),unit) or {}).get('rooms') if f.get('dxf') in drawings else None}
            for f in source.get('floors') or []]}


class FixtureRunner:
    def __init__(self, counts, *, delay_seconds=1.2):
        self.counts, self.delay_seconds = counts, delay_seconds

    def run(self,target,kwargs,**controls):
        if target=='acs_plan_sources:candidate':
            PLAN_READS.append(plan_read_inputs(kwargs['plan_source']))
        if target.endswith('generate_plan_candidate') or target=='acs_plan_sources:candidate':
            self.counts['generation']+=1;time.sleep(self.delay_seconds)
            return {'building':fixture_building(kwargs['brief'],kwargs['requirements'],kwargs.get('plot'),kwargs.get('option','A')),'provider_calls':1}
        if target.endswith('budgeted_chat_candidate'):
            self.counts['chat']+=1
            candidate=copy.deepcopy(kwargs['building'])
            if candidate.get('meta',{}).get('type')=='cafe':
                from test_cafe_edit_preview import furnish
                return furnish(candidate)
            rooms=[room for floor in candidate['floors'].values() for room in floor['rooms']]
            b=next((room for room in candidate['floors'].get('ground',{}).get('rooms',[]) if room['id']=='b'),None)
            if b is None:
                # the designer's own building has no room B: the edit gives its first room another name
                rooms[0]['name']=str(rooms[0].get('name') or 'غرفة')+' ٢'
                return candidate
            # Inside a plot envelope B has no free side to widen into; the
            # edit then only renames it, which still appends one revision. The
            # new name differs: a reply that leaves the plan as it was is now
            # reported as «لم يتغيّر المخطط» and saves nothing (live QA R-1).
            if 'acs_plot_rules' in (candidate.get('meta') or {}):b['name']='B ٢'
            else:b['rect'][2]=6
            return candidate
        if target.endswith('artifact_from_snapshot'):return S.artifact_from_snapshot(**kwargs)
        raise AssertionError(target)


def designer_model_glb():
    """A small glTF binary like the designer's model.glb: one box per storey,
    named L0, L1 and L2 the way the pilot's models name their storeys."""
    w,h,d=16.0,3.0,12.0
    corners=[(x,y,z) for x in (-w/2,w/2) for y in (0.0,h) for z in (-d/2,d/2)]
    positions=b''.join(struct.pack('<3f',*corner) for corner in corners)
    faces=((0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3))
    indices=b''.join(struct.pack('<6H',a,b,c,a,c,e) for a,b,c,e in faces)
    data=positions+indices
    document={'asset':{'version':'2.0','generator':'ACS CI fake designer'},'scene':0,'scenes':[{'nodes':[0,1,2]}],
              'nodes':[{'name':'L%d'%n,'mesh':0,'translation':[0,n*3.2,0]} for n in range(3)],
              'meshes':[{'primitives':[{'attributes':{'POSITION':0},'indices':1,'material':0}]}],
              'materials':[{'doubleSided':True,'pbrMetallicRoughness':{'baseColorFactor':[.87,.84,.78,1],'metallicFactor':0,'roughnessFactor':.9}}],
              'buffers':[{'byteLength':len(data)}],
              'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':len(positions),'target':34962},
                             {'buffer':0,'byteOffset':len(positions),'byteLength':len(indices),'target':34963}],
              'accessors':[{'bufferView':0,'componentType':5126,'count':8,'type':'VEC3','min':[-w/2,0,-d/2],'max':[w/2,h,d/2]},
                           {'bufferView':1,'componentType':5123,'count':36,'type':'SCALAR'}]}
    text=json.dumps(document).encode('utf-8');text+=b' '*(-len(text)%4);data+=b'\0'*(-len(data)%4)
    body=struct.pack('<I4s',len(text),b'JSON')+text+struct.pack('<I4s',len(data),b'BIN\0')+data
    return struct.pack('<4sII',b'glTF',2,12+len(body))+body


DESIGNER_ACCESS={'listed':ACTOR,'everyone':'*'}
OTHER_ACCOUNT='33333333-3333-4333-8333-333333333333'
OTHER_HOLDS=[]     # the ledger holds of other accounts' designs booked by spend_day


def spend_other_designs():
    """FB-02: other accounts' designs fill today's designer cap in the money
    ledger (the process-local one of a test run) through the calls every
    design makes: its first hold at the start (first_hold_cents), a step at a
    time while its session runs (acs_spend_ledger.extend, as raise_paused asks
    it), settled at its session's cost when it ends. Each spends its whole
    session budget, until a new design's first hold no longer fits under the
    cap. Returns their costs in cents."""
    import acs_designer_workspace as DW
    import acs_spend_ledger as SPEND
    assert SPEND.memory_backend_in_use(),'the stand-in books only in the process-local ledger'
    cap,first,budget=SPEND.caps()['designer'],DW.first_hold_cents(),DW.session_budget_cents()
    day=datetime.now(timezone.utc).date().isoformat()
    costs=[]
    while SPEND.MEMORY.counted(day)['designer']+first<=cap:
        job=str(uuid.uuid4());hold=SPEND.hold_key('job',job)
        held=SPEND.reserve(None,hold,'designer',OTHER_ACCOUNT,first,job)['held_cents']
        while held<budget:
            need=min(held+DW.step_cents(),budget)
            if not SPEND.extend(None,hold,held,need,path='designer').get('ok'):
                break
            held=need
        SPEND.settle(None,hold,held,path='designer')
        OTHER_HOLDS.append(hold);costs.append(int(round(held)))
    assert SPEND.MEMORY.counted(day)['designer']+first>cap,'the day still has room for a design'
    return costs


def turn_other_designs_day():
    """clear_day: the day turns for the other accounts' designs. The ledger's day
    is the UTC date (03:00 in Saudi Arabia): they stay in it, counted on the day
    before. The member's own holds are left as they are."""
    import acs_spend_ledger as SPEND
    yesterday=(datetime.now(timezone.utc).date()-timedelta(days=1)).isoformat()
    with SPEND.MEMORY.lock:
        for hold in OTHER_HOLDS:
            SPEND.MEMORY.rows[hold]['day']=yesterday
    OTHER_HOLDS.clear()


def villa_bytes():
    from designer_fake_api import VILLA
    return VILLA


def baiti_bytes():
    return (Path(__file__).resolve().parent/'fixtures'/'designer'/'baiti_warehouse.building').read_bytes()


def designer_stand_in():
    """The Managed Agents API as the browser journey drives it. A session runs
    until the test moves it: to the grader's review, to a finished design with
    the files a run delivers, or to its budget with no building written. A
    start can be refused for the AI credit, and another account's spend can
    fill the day's cap."""
    from designer_fake_api import DesignerAPI
    import httpx

    class BrowserDesigner(DesignerAPI):
        def __init__(self):
            super().__init__()
            self.lock=threading.Lock()
            self.refuse_start=None
            self.content_reads={}    # file id -> downloads from the provider's session

        def __call__(self,request):
            # Polls and file reads arrive on worker threads.
            with self.lock:
                if request.url.path.startswith('/v1/files/') and request.url.path.endswith('/content'):
                    fid=request.url.path.split('/')[3];self.content_reads[fid]=self.content_reads.get(fid,0)+1
                if self.refuse_start=='credit' and request.method=='POST' and request.url.path=='/v1/sessions':
                    self.sent.append(request)
                    return httpx.Response(400,json={'type':'error','error':{'type':'invalid_request_error',
                        'message':'Your credit balance is too low to access the Anthropic API.'}})
                return super().__call__(request)

        def running(self):
            return [sid for sid,s in self.sessions.items()
                    if s.get('status')=='running' and (s.get('metadata') or {}).get('acs')=='designer']

        def control(self,command):
            op=command.get('op')
            with self.lock:
                if op=='review':
                    # The grader scoring the first iteration (its result reads
                    # "evaluating" until it ends).
                    for sid in self.running():
                        self.sessions[sid].update(outcome_evaluations=[{'result':'evaluating','iteration':0}],
                                                  usage={'active_seconds':900})
                elif op=='revise':
                    # The grader sent the first iteration back to be improved; the
                    # agent works on the second (launch test 2026-12-02: one phase
                    # line for 34 minutes, the rounds now said under it).
                    for sid in self.running():
                        self.sessions[sid].update(outcome_evaluations=[{'result':'needs_revision','iteration':0},
                                                                       {'result':'running','iteration':1}],
                                                  usage={'active_seconds':1500})
                elif op=='long':
                    # Past the usual 20 to 37 minutes (acs_agent_designer.USUAL_MINUTES;
                    # live 2026-11-29: a hospital ran 40).
                    for sid in self.running():
                        self.sessions[sid]['usage']={'active_seconds':2400}
                elif op=='oversize':
                    # Live 2026-11-29: a hospital the designer finished was too large
                    # to save. Its building.json is past the review's limit; its
                    # drawings, model and report are delivered like any design's.
                    import acs_plan_review
                    building=json.loads(villa_bytes())
                    building.setdefault('meta',{})['ci_padding']='x'*(acs_plan_review.MAX_BYTES+1024)
                    raw=json.dumps(building,ensure_ascii=False).encode('utf-8')
                    for sid in self.running():
                        self.finish(sid,building=raw)
                        model=designer_model_glb();report='# تقرير التصميم\n'.encode('utf-8')
                        self.files[sid]+=[{'id':'file_glb0000001','filename':'model.glb','size_bytes':len(model)},
                                          {'id':'file_rep0000001','filename':'report.md','size_bytes':len(report)}]
                        self.contents.update(file_glb0000001=model,file_rep0000001=report)
                elif op=='finish':
                    # stale: the live warehouse of 2026-11-29 (E-6, E-12): stopped at its
                    # budget before the grader finished, a report of an earlier
                    # iteration (two stairs in a one-stair villa, a room it does not
                    # have) and no section among its renders.
                    stale=bool(command.get('stale'))
                    # building 'baiti': the warehouse «بيتي» (owner 2026-12-01), its docks written by position.
                    building=baiti_bytes() if command.get('building')=='baiti' else villa_bytes()
                    for sid in self.running():
                        self.finish(sid,result='needs_revision' if stale else 'satisfied',building=building)
                        if stale:   # its whole budget (USD 20 a design since 2026-11-30)
                            self.sessions[sid]['usage']={'list_cost':dict(self.sessions[sid]['budget']['max_list_cost']),'active_seconds':2640}
                        model=designer_model_glb()
                        # The report in the designer's Markdown, and four of its renders
                        # (the page names them by what they show, QA 2026-11-29).
                        report=('# تقرير التصميم\n\nفهمنا **فيلا سكنية** من دورين وملحق.\n\n'
                                '## البرنامج\n\n- مجلس رجال قرب المدخل\n- أربع غرف نوم\n\n'
                                '| الدور | المساحة |\n|---|---|\n| الأرضي | 180 م² |\n')
                        if stale:
                            report+=('\nفي الفيلا درجان.\n\n| الفراغ | المساحة (م²) |\n|---|---|\n'
                                     '| مجلس الرجال | 37.52 |\n| غرفة السينما | 30.00 |\n')
                        report=report.encode('utf-8')
                        png=b'\x89PNG\r\n\x1a\n'+b'\0'*24
                        self.files[sid]+=[{'id':'file_glb0000001','filename':'model.glb','size_bytes':len(model)},
                                          {'id':'file_rep0000001','filename':'report.md','size_bytes':len(report)},
                                          {'id':'file_png0000001','filename':'view_1.png','size_bytes':len(png)},
                                          {'id':'file_png0000002','filename':'plan_L0.png','size_bytes':len(png)},
                                          {'id':'file_png0000003','filename':'variant_plan_L0.png','size_bytes':len(png)}]
                        if not stale:
                            self.files[sid].append({'id':'file_png0000004','filename':'section_1.png','size_bytes':len(png)})
                        self.contents.update(file_glb0000001=model,file_rep0000001=report,file_png0000001=png,
                                             file_png0000002=png,file_png0000003=png,file_png0000004=png)
                elif op=='credit':
                    # Live 2026-11-30 (job b6ae01a0): the account's credit ran out after
                    # 915 s and USD 3.24; the session went idle, its outcome never
                    # graded, with the provider's error among its events. The drawings
                    # it had written are kept.
                    for sid in self.running():
                        self.finish(sid,result='running')
                        self.files[sid]=[f for f in self.files[sid] if f['filename']!='building.json']
                        self.sessions[sid]['usage']={'list_cost':{'amount':'324','currency':'USD'},'active_seconds':915}
                        self.events[sid]=[{'type':'session.error','id':'sevt_credit0000001',
                            'processed_at':datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ'),
                            'error':{'type':'billing_error','retry_status':{'type':'exhausted'},
                                     'message':'Your credit balance is too low to access the Anthropic API. '
                                               'Please go to Plans & Billing to upgrade or purchase credits.'}}]
                elif op=='budget':
                    for sid in self.running():
                        self.finish(sid,result='needs_revision')
                        self.files[sid]=[f for f in self.files[sid] if f['filename']!='building.json']
                        self.sessions[sid]['usage']={'list_cost':dict(self.sessions[sid]['budget']['max_list_cost']),'active_seconds':2640}
                elif op=='spend_day':
                    # Another account's designs today fill the designer's daily cap.
                    # FB-02: that cap is counted in the money ledger, no longer from
                    # the provider's sessions; each design is booked there as a real
                    # one is (spend_other_designs) and leaves its session idle at its cap.
                    for number,cents in enumerate(spend_other_designs(),start=1):
                        sid='sesn_others%08d'%number
                        self.sessions[sid]={'id':sid,'status':'idle','metadata':{'acs':'designer','actor':OTHER_ACCOUNT},
                            'usage':{'list_cost':{'amount':str(cents),'currency':'USD'}},
                            'budget':{'type':'limit','max_list_cost':{'amount':str(cents),'currency':'USD'}},
                            'created_at':datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')}
                elif op=='clear_day':
                    for sid in [sid for sid in self.sessions if sid.startswith('sesn_others')]:
                        self.sessions.pop(sid)
                    turn_other_designs_day()
                elif op=='refuse_start':
                    self.refuse_start=command.get('value')
                elif op=='access':
                    os.environ['ACS_DESIGNER_USER_IDS']=DESIGNER_ACCESS[command['value']]
                elif op=='per_account':
                    if command.get('value') is None:os.environ.pop('ACS_DESIGNER_PER_ACCOUNT_DAILY',None)
                    else:os.environ['ACS_DESIGNER_PER_ACCOUNT_DAILY']=str(int(command['value']))
                elif op=='limit_since':
                    if command.get('value') is None:os.environ.pop('ACS_DESIGNER_LIMIT_SINCE',None)
                    else:os.environ['ACS_DESIGNER_LIMIT_SINCE']=str(command['value'])
                else:
                    raise AssertionError(op)
            return self.summary()

        def summary(self):
            with self.lock:
                return {'access':'listed' if os.environ.get('ACS_DESIGNER_USER_IDS')==ACTOR else 'everyone',
                        'refuse_start':self.refuse_start,'content_reads':dict(self.content_reads),
                        'sessions':[{'id':sid,'status':s.get('status'),'actor':(s.get('metadata') or {}).get('actor'),
                                     'job':(s.get('metadata') or {}).get('job'),
                                     'outcomes':[o.get('result') for o in s.get('outcome_evaluations') or []],
                                     'files':sorted(f['filename'] for f in self.files.get(sid,[])),
                                     # The owner's own drawing mounted for the designer, and the task that holds it.
                                     'plans':[r.get('mount_path') for r in s.get('resources') or []
                                              if str(r.get('mount_path','')).startswith('/owner_plan/')],
                                     'plan_task':'The owner uploaded their own plan drawing' in
                                                 str(((s.get('initial_events') or [{}])[0]).get('description'))}
                                    for sid,s in self.sessions.items()]}

    return BrowserDesigner()


def install_designer():
    """Turn the designer on for the CI identity, answered by the stand-in."""
    import httpx
    import acs_agent_designer as D
    import acs_designer_workspace as DW
    from designer_fake_api import KEY
    api=designer_stand_in()
    real=D.Client
    D.Client=lambda *a,**k:real(key=KEY,transport=httpx.MockTransport(api))
    D._UPLOADED.clear()
    DW.POLL_EVERY_S=0          # every poll of the page asks the session; the test sets its pace
    os.environ['ACS_DESIGNER_USER_IDS']=ACTOR
    for name in ('ACS_DESIGNER_DAILY_CAP_CENTS','ACS_DESIGNER_PER_ACCOUNT_DAILY','ACS_DESIGNER_PER_ACCOUNT',
                 'ACS_DESIGNER_LIMIT_SINCE'):
        os.environ.pop(name,None)
    return api


def listed(document,query):
    """The PostgREST filters the workspace sends on its job listings."""
    for key,values in query.items():
        value=values[0]
        if key in ('project_id','error_code','state','created_by'):
            if document.get(key)!=value.removeprefix('eq.'):return False
        elif key.startswith('checkpoint->>'):
            found=(document.get('checkpoint') or {}).get(key[len('checkpoint->>'):])
            if value=='not.is.null':
                if found is None:return False
            elif found!=value.removeprefix('eq.'):return False
        elif key=='created_at' and value.startswith('gte.'):
            if str(document.get('created_at') or '')<value[len('gte.'):]:return False
    return True


def application(database,designer=False,cafe=False):
    os.environ.pop('FAL_KEY',None)     # never a paid render from CI: the button says the service is off
    db=SQLitePlanStore(database)
    try:db.create_project(PROJECT,owner_id=ACTOR)
    except Exception:pass
    counts={'generation':0,'chat':0}
    projects=[{'id':PROJECT,'name':'مشروع التحقق','owner_id':ACTOR}]
    storing=threading.Lock()   # a file is stored before its project's deletion or refused after it
    with sqlite3.connect(database) as con:
        con.execute('create table if not exists ci_jobs(id text primary key, document text)')
        con.execute('create table if not exists ci_sources(id text primary key, document text)')
        con.execute('create table if not exists ci_source_objects(key text primary key, data blob)')
        con.execute('create table if not exists ci_design_objects(key text primary key, data blob, media text)')
    design_reads={}    # object name -> reads served from the design-files stand-in

    class Store(SQLitePlanStoreAdapter):
        def _request(self,method,path,payload=None,**kwargs):
            # The photoreal route (acs_photoreal) reads membership and the project's
            # renders; this CI server has no FAL_KEY, so the 3D views say the
            # service is not on yet and nothing is rendered or sent.
            if path.startswith('/rest/v1/acs_projects?'):
                return [{'id':pid} for pid in [p['id'] for p in projects] if 'id=eq.'+pid in path][:1]
            if path.startswith('/rest/v1/acs_photoreal_renders'):
                return []
            if path.startswith(REFERENCE_PREFIX) and method=='POST':
                return reference_rpc(self,path[len(REFERENCE_PREFIX):],payload or {})
            if path.startswith(READY.TABLE):
                query=urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
                if 'id' in query:
                    wanted=query['id'][0].removeprefix('eq.')
                    return [copy.deepcopy(READY_ROWS[wanted])] if wanted in READY_ROWS else []
                return [{'id':r['id'],'label':r['label']} for r in READY_ROWS.values()]
            with sqlite3.connect(database) as con:
                if path.startswith(SOURCES.TABLE):
                    if method=='POST':
                        con.execute('insert or ignore into ci_sources values(?,?)',(payload['id'],json.dumps(payload)));return None
                    query=urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
                    documents=[json.loads(row[0]) for row in con.execute('select document from ci_sources')]
                    found=[d for d in documents if d['project_id']==query['project_id'][0][3:] and all(
                        str(d.get(key))==query[key][0][3:] for key in ('id','sha256') if key in query)]
                    if method=='DELETE':
                        # Row-level security: only the member who uploaded a source deletes it.
                        found=[d for d in found if d['created_by']==ACTOR]
                        for d in found:con.execute('delete from ci_sources where id=?',(d['id'],))
                    return found
                if method=='POST':
                    # The designer's daily count and its stale-start check read
                    # created_at, which the database sets on insert.
                    if designer:payload=dict(payload,created_at=datetime.now(timezone.utc).isoformat())
                    cur=con.execute('insert or ignore into ci_jobs values(?,?)',(payload['id'],json.dumps(payload)))
                    return [copy.deepcopy(payload)] if cur.rowcount else []
                query=urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
                if 'id' not in query:  # job listings: newest first, filtered
                    documents=[json.loads(row[0]) for row in con.execute('select document from ci_jobs order by rowid desc')]
                    # The aliases a select names (session_id:checkpoint->>session_id) and its limit, as PostgREST gives them.
                    aliases=[part.split(':checkpoint->>',1) for part in query.get('select',[''])[0].split(',') if ':checkpoint->>' in part]
                    rows=[d for d in documents if listed(d,query)][:int(query.get('limit',['5'])[0])]
                    return [dict(d,**{name:(d.get('checkpoint') or {}).get(key) for name,key in aliases}) for d in rows]
                job_id=query['id'][0].removeprefix('eq.')
                row=con.execute('select document from ci_jobs where id=?',(job_id,)).fetchone()
                if not row:return []
                data=json.loads(row[0])
                if method=='PATCH':
                    data.update(payload);con.execute('update ci_jobs set document=? where id=?',(json.dumps(data),job_id))
                return [data]

    async def authorize(scope,send):
        headers=dict(scope.get('headers',[]))
        if headers.get(b'authorization') != b'Bearer fixture-access':
            await P._send_json(scope,send,401,{'ok':False,'error':{'code':'AUTH_REQUIRED','message':'Fixture authentication required'}});return False
        scope.setdefault('state',{})['authenticated_user_id']=ACTOR
        return True

    def gateway(method,path,**kwargs):
        if path.startswith('/auth/v1/token?'):
            return 200,{'access_token':'fixture-access','refresh_token':'fixture-refresh','expires_in':3600,'user':{'id':ACTOR,'email':'fixture@example.test'}}
        if path=='/auth/v1/user':return 200,{'id':ACTOR,'email':'fixture@example.test'}
        if path=='/rest/v1/acs_projects' and method=='POST':
            project={'id':str(uuid.uuid4()),'name':kwargs['payload']['name'],'owner_id':ACTOR}
            db.create_project(project['id'],owner_id=ACTOR);projects.append(project);return 201,[project]
        if method=='GET' and path.startswith('/rest/v1/acs_project_members?'):
            # The signed-in fixture owns each project. Mirror the account-scoped
            # PostgREST embedding used by the gateway, newest projects first.
            query=urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
            assert query['select'][0].startswith('user_id,role,project:acs_projects!inner(')
            assert query['user_id']==['eq.'+ACTOR] and query['role']==['in.(owner,editor)']
            assert query['order']==['project(created_at).desc']
            rows=[{'user_id':ACTOR,'role':'owner','project':p} for p in reversed(projects) if p['owner_id']==ACTOR]
            return 200,rows[:int(query['limit'][0])]
        if path.startswith('/rest/v1/acs_projects?') and method=='PATCH':
            # Audit UXAD-09: an owner renames a project; the name is the only column written.
            query=urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
            if set(kwargs['payload'])!={'name'}:return 403,{'message':'permission denied for table acs_projects'}
            rows=[p for p in projects if query.get('id')==['eq.'+p['id']] and query.get('owner_id')==['eq.'+p['owner_id']]]
            for p in rows:p['name']=kwargs['payload']['name']
            return 200,rows
        if path.startswith('/rest/v1/acs_projects?'):
            query=urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)
            selected=query.get('id',[None])[0]
            rows=[p for p in projects if selected is None or selected=='eq.'+p['id']]
            return 200,rows[:1] if query.get('limit')==['1'] else rows
        if path.startswith('/rest/v1/acs_workspace_jobs?'):
            # The account's latest job, newest first (acs_auth_gateway._last_used:
            # a sign-in opens the project used last, launch test 2026-12-02).
            with sqlite3.connect(database) as con:
                latest=[json.loads(row[0]) for row in con.execute('select document from ci_jobs order by rowid desc limit 1')]
            return 200,[{'project_id':d.get('project_id'),'created_at':d.get('created_at')} for d in latest]
        if path=='/auth/v1/logout?scope=local':return 200,{}   # this device only
        # Project and account deletion (audit DB-01): the RPCs and the Storage call
        # in the order acs_auth_gateway sends them; the real authorisation is
        # tested on PostgreSQL in test_project_delete_postgres.py.
        # Both buckets (audit DB-02): plan files by name, the designer's prefixed.
        if path=='/rest/v1/rpc/acs_project_delete_prepare':
            pid=kwargs['payload']['p_project']
            if not any(p['id']==pid for p in projects):return 400,{'code':'P0001','message':'ACS_PROJECT_ACCESS_DENIED'}
            with sqlite3.connect(database) as con:
                return 200,([k for (k,) in con.execute('select key from ci_source_objects where key like ?',(pid+'/%',))]
                            +['acs-design-files:'+k for (k,) in con.execute('select key from ci_design_objects where key like ?',(pid+'/%',))])
        if path in ('/storage/v1/object/acs-plan-sources','/storage/v1/object/acs-design-files') and method=='DELETE':
            table='ci_source_objects' if path.endswith('acs-plan-sources') else 'ci_design_objects'
            with sqlite3.connect(database) as con:
                for key in kwargs['payload']['prefixes']:con.execute('delete from '+table+' where key=?',(key,))
            return 200,[]
        if path=='/rest/v1/rpc/acs_delete_project':
            pid=kwargs['payload']['p_project']
            with storing,sqlite3.connect(database) as con:
                left=[k for table in ('ci_source_objects','ci_design_objects')
                      for (k,) in con.execute('select key from '+table+' where key like ?',(pid+'/%',))]
                if left:return 400,{'code':'P0001','message':'ACS_PROJECT_FILES_REMAIN'}
                projects[:]=[p for p in projects if p['id']!=pid]
            return 200,{'deleted':pid,'revisions':0}
        # Review 2026-11-30 (#14): asked before any project is deleted; nothing in
        # this fixture holds the account (the real check runs on PostgreSQL).
        if path=='/rest/v1/rpc/acs_account_delete_blockers':return 200,[]
        if path=='/rest/v1/rpc/acs_delete_my_account':
            projects.clear();return 200,{'deleted':ACTOR}
        raise AssertionError(path)

    AUTH.authorize_asgi=authorize
    def source_object(store,method,project_id,source_id,part,raw=None,media=None):
        db.project_state(project_id,actor_id=ACTOR)
        key='/'.join([project_id,source_id,part])
        with sqlite3.connect(database) as con:
            if method=='POST':con.execute('insert or ignore into ci_source_objects values(?,?)',(key,raw));return b''
            if method=='DELETE':con.execute('delete from ci_source_objects where key=?',(key,));return b''
            row=con.execute('select data from ci_source_objects where key=?',(key,)).fetchone()
            if not row:raise SOURCES.PlanError('PLAN_SOURCE_UNAVAILABLE','Fixture source unavailable')
            return row[0]
    SOURCES.object_request=source_object
    def design_object(store,method,name,raw=None,media=None):
        # acs-design-files as the Storage API keeps it: never replaced, one that
        # exists counts as done (acs_designer_workspace.object_request's contract).
        # A file still being copied when its project is deleted is refused, as the live
        # policy refuses it (acs_design_file_objects_insert: a member of a project that exists).
        import acs_designer_workspace as DW
        with storing,sqlite3.connect(database) as con:
            if method=='POST' and not any(p['id']==name.split('/')[0] for p in projects):
                raise DW.PlanError('STORE_UNAVAILABLE','Fixture project deleted')
            if method=='POST':con.execute('insert or ignore into ci_design_objects values(?,?,?)',(name,raw,media));return None
            if method=='DELETE':con.execute('delete from ci_design_objects where key=?',(name,));return None
            row=con.execute('select data from ci_design_objects where key=?',(name,)).fetchone()
            if not row:raise DW.StoredMissing(name)
            design_reads[name]=design_reads.get(name,0)+1
            return bytes(row[0])
    if designer:
        import acs_designer_workspace as DW
        DW.object_request=design_object
    if cafe:
        from test_cafe_edit_preview import seed_cafe
        projects[0]['name']='مقهى تجريبي'
        seed_cafe(Store(db))
    SESSION.authenticated_supabase_plan_store=lambda scope:Store(db)
    G._request=gateway
    JOBS.default_runner=lambda:FixtureRunner(counts)
    stand_in=install_designer() if designer else None
    # The next paid start: seconds it takes to be admitted, and the server's words where it is refused then.
    admission={'seconds':0,'refuse':None,'code':'STORE_UNAVAILABLE'}
    def slowly(start):
        async def held(self,*args,**kwargs):
            seconds,refuse,code=admission['seconds'],admission['refuse'],admission['code'];admission.update(seconds=0,refuse=None,code='STORE_UNAVAILABLE')
            await asyncio.sleep(seconds)
            if refuse:raise PlanError(code,refuse)
            return await start(self,*args,**kwargs)
        return held
    for name in ('_start','_start_design'):setattr(H.WorkspaceMiddleware,name,slowly(getattr(H.WorkspaceMiddleware,name)))
    app=FastAPI()
    @app.post('/test-admission')
    def next_admission(command:dict):admission.update(command);return admission
    if stand_in is not None:
        @app.get('/test-designer')
        def designer_sessions():return stand_in.summary()
        @app.post('/test-designer')
        def designer_control(command:dict):return stand_in.control(command)
    @app.get('/test-stats')
    def stats():return counts
    @app.post('/test-seed-launch')
    def seed_launch(command:dict):
        # FB-01: clinics are closed during the trial on every path, so the saved live
        # clinic (LAUNCH_FIXTURE) can no longer come through a generation. It stands as
        # a draft saved before the closure, which stays viewable: the head of the
        # project, put there as it was. No provider, no job.
        store=Store(db);project=str(command['project'])
        ws=S.workspace(store,project,ACTOR);expected=ws.head
        width=command['width']
        revision=ws.propose(launch_fixture('LAUNCH_FIXTURE:'+command['fixture']),
            brief='نموذج اختبار الإطلاق المحفوظ: مسودة حُفظت قبل الفترة التجريبية؛ عرض الأرض %s متر.'%width,
            requirements=[{'id':'width','metric':'site_width_m','expected':width,'source':'requested',
                           'evidence':'عرض الأرض %s متر'%width,'confirmed':True}],
            expected_head=expected,note='مسودة محفوظة قبل الفترة التجريبية')
        store.save_revision(project,actor_id=ACTOR,revision=revision,expected_head=expected)
        return {'revision_id':revision.id}
    @app.post('/test-seed-street')
    def seed_street(command:dict):
        # A synthetic villa whose review asks him about the street (test_street_answer), as the first
        # version of the project. No provider, no job.
        from acs_agent_designer import fill_3d_defaults
        from test_street_answer import ASKED,seed
        plan=ASKED[command['question']]['plan']();fill_3d_defaults(plan)     # what its approved 3D needs
        return {'revision_id':seed(Store(db),str(command['project']),ACTOR,plan)}
    @app.post('/test-seed-plain')
    def seed_plain(command:dict):
        # The synthetic building with one confirmed requirement it meets, as the project's first version:
        # nothing in it stops the approval. No provider, no job. With a ``brief``: the requirements are what
        # the server itself reads in those words, so the differences are its own.
        import acs_agent_designer as DESIGNER
        store=Store(db);project=str(command['project']);model=approvable('residential');brief=command.get('brief')
        revision=S.workspace(store,project,ACTOR).propose(model,brief=brief or 'موقع بعرض 20 متر',
            requirements=DESIGNER.requirements_for(model,[],brief) if brief else
                [{'id':'width','metric':'site_width_m','expected':20,'source':'requested','evidence':'20','confirmed':True}],
            expected_head=None,note='V1')
        store.save_revision(project,actor_id=ACTOR,revision=revision,expected_head=None)
        return {'revision_id':revision.id}
    @app.get('/test-plan-reads')
    def plan_reads():return PLAN_READS
    @app.get('/test-references')
    def references():
        return {'calls':REFERENCES['calls'],'shared':sorted(r for _,r in REFERENCES['shared'])}
    @app.get('/test-source-objects')
    def source_objects():
        # Loopback-only, synthetic files: sizes and whether camera metadata survived.
        with sqlite3.connect(database) as con:
            return [{'key':key,'bytes':len(data),'exif':b'Exif' in bytes(data[:65536])}
                    for key,data in con.execute('select key,data from ci_source_objects order by key')]
    @app.get('/test-design-objects')
    def design_objects():
        # Loopback-only, synthetic designer files: names, sizes, and reads served from the bucket.
        with sqlite3.connect(database) as con:
            return {'objects':[{'key':key,'bytes':len(data),'media':media}
                               for key,data,media in con.execute('select key,data,media from ci_design_objects order by key')],
                    'reads':dict(design_reads)}
    @app.get('/test-diagnostics')
    def diagnostics():
        # This loopback-only synthetic server deliberately exposes no command,
        # source bytes, credentials, or provider payload in failure diagnostics.
        keys=('id','project_id','state','phase','revision_id','expected_head',
              'error_code','provider_calls','finished_at')
        with sqlite3.connect(database) as con:
            documents=[json.loads(row[0]) for row in con.execute(
                'select document from ci_jobs order by rowid desc limit 12')]
        return {'counts':dict(counts),'active_jobs':sorted(H.ACTIVE_JOBS),
                'pending_tasks':len(H.PAID_TASKS),
                'jobs':[{key:doc.get(key) for key in keys} for doc in documents],
                **({'designer':stand_in.summary()} if stand_in is not None else {})}
    @app.get('/health')
    def health():
        # The operator's alerts, as the production /health lists them (acs_understand_api).
        import acs_logging
        return {'ok':True,'api_key_configured':True,'alerts':acs_logging.recent_alerts()}
    app.add_middleware(P.PlanCommandMiddleware)
    app.add_middleware(H.WorkspaceMiddleware)
    app.add_middleware(CORSMiddleware,allow_origins=[OFFICIAL_ORIGIN],allow_headers=['*'],allow_methods=['*'])
    return app


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,required=True);p.add_argument('--database',required=True)
    p.add_argument('--cafe',action='store_true',help='seed the synthetic cafe draft')
    p.add_argument('--designer',action='store_true',help='turn the ACS Designer on for the CI identity, offline')
    args=p.parse_args()
    # The browser tests forward the page's requests over kept-alive sockets (Playwright's
    # route.fetch). uvicorn closes one idle for 5 s by default, and a POST sent as it closes
    # is reset (ECONNRESET, CI 2026-12-04, twice, the case without WebGL). Keep them open.
    uvicorn.run(application(args.database,designer=args.designer,cafe=args.cafe),host='127.0.0.1',port=args.port,log_level='warning',
                timeout_keep_alive=KEEP_ALIVE_S)
