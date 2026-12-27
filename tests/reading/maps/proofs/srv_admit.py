import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_start import *
v = json.loads(VILLA)
def go(k, b, rows=(), building=v, **cmd):
    try: st, ws, rep = admit(building, b, rows, **cmd)
    except PlanError as e: print('==', k, '|', b.replace('\n', ' // '), '\n   ADMIT REFUSED (design already paid):', e.code, str(e)[:240]); return None
    kept = json.loads(ws.get(ws.head).requirements_json)
    print('==', k, '|', b.replace('\n', ' // '), '\n   rows', [(r['metric'], r.get('expected'), r.get('source_id')) for r in kept], '\n   can_approve', rep['can_approve'])
    for i in rep['issues']:
        rid = i.get('requirement_id'); row = next((r for r in BC.current_rows(kept, b) if r.get('id') == rid), None); press = None
        if rid:
            try: S.accept_design_value(st, PROJECT, ACTOR, {"action": "accept_design_value", "expected_head": ws.head, "requirement_id": rid, "confirmed": True}); press = 'press works'
            except PlanError as e: press = 'press: ' + e.code
        print('   BLOCK', i['code'], (row or {}).get('metric'), '|', str(i.get('message'))[:230], '|', press, '| judge may excuse:', bool(row and BC.judged_key(row)))
    return st, ws, rep
if __name__ == '__main__':
    go('typed land and old house', *box('فيلا سكنية لعائلة. بيتنا الحالي على أرض 15 × 20 م وقد ضاق بنا.', site_width_m=20, site_depth_m=30))
    go('old house one storey, new two + annex', 'بيت شعبي أهدمه وكان من دور واحد، وأبني مكانه فيلا لعائلتي.')
    go('old house storeys, count words', 'فيلا لعائلتي. بيتنا القديم من 4 أدوار ويصعب صيانته.')
    go('typed 2 storeys, annex wanted by neighbour', *box('فيلا سكنية لعائلة.', level_count=2))
    # a design whose own file names no type, of a description read as a clinic
    bare = copy.deepcopy(v); bare['meta'].pop('type', None)
    go('paid design with no type, doctor owner', 'مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.', building=bare, building_type='office')
    go('same, type not chosen', 'مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان.', building=bare)
    go('partial wall neighbour', 'فيلا سكنية لعائلة. الجار بنى سورًا جزئيًا من جهة الشارع فقط.')
    go('wall not wanted', 'فيلا سكنية لعائلة. أرض الجار بدون سور.')
    go('flat they live in', 'فيلا سكنية لعائلة. نسكن الآن في شقتين متجاورتين.')
    go('open land', 'فيلا سكنية لعائلة بجانب أرض مفتوحة.')
    go('basement neighbour', 'فيلا سكنية لعائلة، بيت الجار بدون قبو.')
    go('annex neighbour', 'فيلا سكنية لعائلة. بيت الجار بدون ملحق علوي.')
    go('storeys cap neighbour', 'فيلا سكنية لعائلة. نظام الشارع الخلفي بدون دور ثالث.')
