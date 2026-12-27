import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_start import *
import acs_type_scopes as TS, acs_programs as P
b = 'مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.'
print('start with office chosen:', design(b, building_type='office')[0])
v = json.loads(VILLA)
for label, kind in (('no type', None), ('type مكاتب', 'مكاتب'), ('type office', 'office'), ('type مبنى إداري', 'مبنى إداري')):
    m = copy.deepcopy(v); m['meta'].pop('type', None)
    if kind: m['meta']['type'] = kind
    for chosen in (None, 'office'):
        print(label, '| chosen', chosen, '| closed_plan ->', TS.closed_plan(m, b, chosen))
for t in ['مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.', 'فيلا دورين لعائلة تملك مستشفى أهليًا.', 'مبنى سكني من دورين لعائلة صاحبها يدير مدرسة أهلية.', 'استراحة لطاقم مدرسة، دور واحد مع مسبح.', 'مخزن أدوية لصيدليات، دور واحد.',
          'مستودع من دور واحد لتخزين أجهزة مستشفى.', 'معرض أثاث من دورين مكان مستوصف قديم.', 'سكن طالبات قرب الجامعة، 4 أدوار.', 'مكاتب من دورين يستأجرها أطباء للإدارة فقط، بلا عيادات.', 'مبنى مكاتب لشركة تأمين صحي وعيادات، المكاتب فقط هنا.']:
    r = P.read_type(P.owner_words(t))
    print('|', t, '->', r['type'], 'score', r.get('score'), 'runner', r.get('runner_up'), r.get('runner_up_score'), '| start:', design(t)[0][:60])
