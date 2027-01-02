"""Synthetic café. Real SQLite revisions, review and draft/approval boundaries."""
import base64
import copy
import json
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acs_plan_persisted_commands import execute_persisted_plan_command

from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
import acs_workspace_service as service
from acs_plan_review import PlanError
from acs_plan_bridge import admit_bound_chat_edit_candidate
from acs_edit_preview import draft_file, draft_model
from test_connected_workspace import ACTOR, JOB, PROJECT, command, model


def seed_cafe(store):
    ws = service.workspace(store, PROJECT, ACTOR)
    building = model()
    room = building['floors']['ground']['rooms'][0]
    room.setdefault('objects',[])
    room.update(name='صالة المقهى', walls=['N','S','E','W'], rect=[4,3,12,9],
                furniture=[dict(id='counter',name='كاونتر',mat='counter',x=6,z=7.7,w=3,d=.7,h=1.1)],
                windows=[dict(id='glass', edge='S',offset=7,width=6,height=2.5,sill=.2)])
    building['floors']['ground']['rooms'] = [room]
    building['meta'] = {'name':'مقهى تجريبي','type':'cafe'}
    rev = ws.propose(building, brief='مقهى على موقع بعرض 20 متر', requirements=command()['requirements'],
                     expected_head=None, note='تصميم ACS Designer · task:'+JOB)
    store.save_revision(PROJECT,actor_id=ACTOR,revision=rev,expected_head=None)
    return rev


def furnish(building):
    room = building['floors']['ground']['rooms'][0]
    room.setdefault('objects',[])
    for i,x in enumerate((4,9)):
        room['objects'].append(dict(kind='table',id='table'+str(i),name='طاولة',x=x,z=5,w=1.6,d=.9,h=.78,mat='furn'))
        for j,z in enumerate((4,6)):
            room['objects'].append(dict(id='chair%d%d'%(i,j),kind='chair',name='كرسي',x=x,z=z,w=.55,d=.55,h=.9))
    return building


class CafeEdit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(temp.name+'/plans.db')
        db.create_project(PROJECT,owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)
        self.base = seed_cafe(self.store)

    def change(self, fn):
        ws = service.workspace(self.store, PROJECT, ACTOR)
        rev = admit_bound_chat_edit_candidate(ws,[{'text':'أضف للمقهى طاولتين وأربعة كراسي'}],
                                               expected_head=self.base.id,candidate=fn(copy.deepcopy(self.base.model)))
        self.store.save_revision(PROJECT,actor_id=ACTOR,revision=rev,expected_head=self.base.id)
        return rev,service.view(self.store,PROJECT,ACTOR)

    def test_what_his_request_is_now_is_told_with_the_edit_that_changed_it(self):
        from acs_plan_bridge import CHAT_FOLLOWED_LEAD
        told = CHAT_FOLLOWED_LEAD + 'العدد من «5 طاولات» إلى «4 طاولات». تُراجع هذه النسخة على طلبك الجديد.'
        def follows(model):
            model['floors']['ground']['rooms'][0]['finish'] = 'أبيض'
            model.setdefault('meta', {}).setdefault('assumptions', []).insert(0, told)
            return model
        rev, data = self.change(follows)
        self.assertEqual((data['edit_preview']['asked'], data['edit_preview']['additions']), (told, 0))
        # The line stays in the version's notes: the next edit, which changes no line of his, does not say it again.
        # Written back by the reply with its full stop changed, it is still that edit's.
        drawn = furnish(copy.deepcopy(rev.model))
        drawn['meta']['assumptions'] = [told[:-1] + '।' if a == told else a for a in drawn['meta']['assumptions']]
        later = admit_bound_chat_edit_candidate(service.workspace(self.store, PROJECT, ACTOR), [{'text': 'أضف طاولتين وأربعة كراسي'}],
                                                expected_head=rev.id, candidate=drawn)
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=later, expected_head=rev.id)
        self.assertTrue([a for a in later.model['meta']['assumptions'] if a.startswith(CHAT_FOLLOWED_LEAD)])
        preview = service.view(self.store, PROJECT, ACTOR)['edit_preview']
        self.assertNotIn('asked', preview)
        self.assertEqual(preview['additions'], 6)

    def test_reopen_and_approval(self):
        first = service.view(self.store,PROJECT,ACTOR)
        self.assertTrue(first['authority']['can_approve_concept'],first['review_findings'])
        self.assertNotIn('edit_preview',first)
        rev,data = self.change(furnish)
        preview = data['edit_preview']
        self.assertEqual((preview['revision_id'],preview['parent_id'],preview['model_hash']),
                         (rev.id,self.base.id,rev.model_hash))
        self.assertEqual((preview['additions'],preview['removals'],preview['total']),(6,0,7))
        self.assertEqual(dict(preview['added']),{'طاولة':2,'كرسي':4})
        self.assertNotIn('seating_overlap',preview)
        shown = draft_model(self.store,PROJECT,ACTOR,rev.id)
        self.assertEqual((shown['revision_id'],shown['model_hash']),(rev.id,rev.model_hash))
        self.assertEqual(shown['building'],rev.model,'drawn from the plan that is saved, nothing left out')
        self.assertEqual(shown['changed_level'],0,'the one storey the edit changed')
        self.assertNotIn('edit_preview',service.view(self.store,PROJECT,ACTOR,self.base.id))
        self.assertEqual(service.view(self.store,PROJECT,ACTOR)['edit_preview'],preview)
        with self.assertRaises(PlanError):
            service.artifact(self.store,PROJECT,ACTOR,dict(action='artifact',format='model',revision_id=rev.id))
        with self.assertRaises(PlanError):
            draft_model(self.store,PROJECT,'00000000-0000-4000-8000-0000000000ff',rev.id)

    def test_explicit_approval_produces_a_viewable_model(self):
        rev,data = self.change(furnish)
        self.assertTrue(data['authority']['can_approve_concept'],data['review_findings'])
        execute_persisted_plan_command(self.store, PROJECT, dict(action='approve',expected_head=rev.id,
            confirmed=True,acknowledge_concept_only=True), actor_id=ACTOR, verifier=service.existing_geometry_verifier)
        self.assertNotIn('edit_preview',service.view(self.store,PROJECT,ACTOR))
        result = service.artifact(self.store,PROJECT,ACTOR,dict(action='artifact',format='gltf',revision_id=rev.id))
        self.assertTrue(result['data_base64'])
        self.assertEqual(self.base.model['floors']['ground']['rooms'][0]['objects'],[])

    def test_a_draft_is_drawn_as_its_approval_will_be(self):
        """One builder for both: approving a design changes its standing, never its picture."""
        rev, _ = self.change(furnish)
        shown = draft_model(self.store, PROJECT, ACTOR, rev.id)
        draft = shown["gltf"]
        self.assertEqual(draft["extras"], {"acs_plan_draft": {"revision_id": rev.id, "model_hash": rev.model_hash}},
                         "a draft's own marker, never an approval's")
        self.assertNotIn("receipt", shown)
        execute_persisted_plan_command(self.store, PROJECT, dict(action='approve', expected_head=rev.id,
            confirmed=True, acknowledge_concept_only=True), actor_id=ACTOR, verifier=service.existing_geometry_verifier)
        raw = service.artifact(self.store, PROJECT, ACTOR, dict(action='artifact', format='gltf', revision_id=rev.id))
        approved = json.loads(base64.b64decode(raw["data_base64"]))
        self.assertIn("acs_plan_baseline", approved.pop("extras"))
        draft.pop("extras")
        self.assertEqual(draft, approved)

    def test_a_drafts_file_holds_its_stairs_and_the_ways_the_room_beside_records(self):
        class Saved:
            id, model_hash = "r1", "h1"
            model = json.loads((Path(__file__).parent / "fixtures/viewer/office_basement.json").read_text(encoding="utf-8"))
        before = copy.deepcopy(Saved.model)
        file = draft_file(Saved)
        nodes = file["nodes"]
        self.assertEqual(Saved.model, before, "the saved plan is read, never written")
        rooms = {n["extras"]["acs_stair_room"]["room_id"] for n in nodes if "acs_stair_room" in (n.get("extras") or {})}
        self.assertEqual(rooms, {"b_stair", "g_stair"}, "its stairs, from the basement up")
        def boxes(kind, level):
            for node in nodes:
                if node["name"].startswith(f"{kind}|F{level}|"):
                    spot = file["accessors"][file["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
                    yield node["name"], spot["min"], spot["max"]
        walls = list(boxes("WALL", -1))
        height = min(low[1] for _, low, _ in walls) + 1
        def closed(x, z):
            return [name for name, low, high in walls if low[0] < x < high[0] and low[1] < height < high[1] and low[2] - .15 < z < high[2] + .15]
        # the basement stair's own list has no door: the corridor beside it holds the one between them
        self.assertEqual(closed(18.4 + 1.2, 7.8), [], "the way out of the stair is open")
        self.assertTrue(closed(18.4 + 3.4, 7.8), "beside it the wall stands")
        Saved.model = {"levels": "not a plan"}
        self.assertIsNone(draft_file(Saved), "the page then draws the plan itself")

    def test_missing_items_not_replaced_by_original(self):
        def empty(b):
            b['floors']['ground']['rooms'][0]['furniture']=[]
            return b
        rev,data=self.change(empty)
        preview=data['edit_preview']
        self.assertEqual((preview['additions'],preview['removals'],preview['total']),(0,1,0))
        # the view adds no furniture of its own in a room the edit emptied
        shown=draft_model(self.store,PROJECT,ACTOR,rev.id)['building']
        room=rev.model['floors']['ground']['rooms'][0]
        self.assertEqual(shown['meta'].pop('acs_emptied_rooms'),['0|'+room['id']])
        self.assertEqual(shown,rev.model)
        self.assertNotIn('acs_emptied_rooms',rev.model['meta'],'a note for the view, never saved')

    def test_a_renamed_room_is_not_new_seating(self):
        def rename(b):
            b['floors']['ground']['rooms'][0]['name']='قاعة الكراسي'
            return b
        _,data=self.change(rename)
        preview=data['edit_preview']
        self.assertEqual((preview['added'],preview['additions'],preview['total']),([],0,1))

    def test_the_answer_says_what_changed_in_the_rooms_and_the_site(self):
        """Live 2026-12-24: a room made an office and a window widened; the page answered only that
        no furniture was found."""
        from acs_edit_preview import changes
        door = lambda ident, edge, offset, width=1: dict(id=ident, edge=edge, offset=offset, width=width, height=2.1)
        def room(ident, name, role, rect, doors=(), windows=()):
            return dict(id=ident, name=name, role=role, rect=rect, walls=['N', 'S', 'E', 'W'], doors=list(doors), windows=list(windows))
        old = dict(wall_t=.2, wall_h=3, meta={}, levels=[dict(index=0, template='g')],
                   site=dict(w=20, d=20, features=[dict(id='c', kind='canopy', name='مظلة', rect=[0, 0, 3, 3])]),
                   floors=dict(g=dict(rooms=[
                       room('way', 'الممر', 'corridor', [4, 0, 2, 8], [door('d1', 'E', 2), door('d2', 'W', 2)]),
                       room('wash', 'غرفة الغسيل', 'laundry', [0, 0, 4, 4], [door('d1', 'E', 2)]),
                       room('bed', 'غرفة النوم', 'bedroom', [6, 0, 4, 8], [door('d1', 'W', 2)],
                            [dict(id='w1', edge='E', offset=3, width=1.4, height=1.2)]),
                       room('store', 'المخزن', 'storage', [0, 4, 4, 4]),
                       room('pool', 'المسبح', 'pool', [0, 10, 6, 3])])))
        self.assertEqual(changes(old, copy.deepcopy(old)), [])
        new = copy.deepcopy(old)
        way, wash, bed, store, pool = new['floors']['g']['rooms']
        wash.update(name='مكتب منزلي', role='office')
        bed['windows'][0]['width'] = 2.4
        # One door on both its rooms' records: told once, by the room and not by the corridor.
        way['doors'][0]['width'] = bed['doors'][0]['width'] = 1.2
        bed['rect'][3] = 7
        # The pool goes to the site's elements: neither taken out nor added.
        new['floors']['g']['rooms'] = [way, wash, bed]
        new['site']['features'] = [dict(id='p', kind='pool', name='المسبح', rect=[0, 10, 6, 3])]
        self.assertEqual(changes(old, new), [
            'باب «غرفة النوم»: العرض من 1 إلى 1.2 م', 'تغيّر اسم «غرفة الغسيل» إلى «مكتب منزلي»',
            'مقاس «غرفة النوم» من 3.8 × 7.8 إلى 3.8 × 6.8 م', 'نافذة «غرفة النوم»: العرض من 1.4 إلى 2.4 م',
            'أُزيل «المخزن»', 'أُزيل من الموقع «مظلة»'])
        # On the saved version, with the pieces' own count beside it.
        def rename(b):
            for i, r in enumerate(b['floors'][b['levels'][0]['template']]['rooms']):
                r['name'] = 'فراغ جديد %d' % i
            return b
        preview = self.change(rename)[1]['edit_preview']
        self.assertTrue(preview['changes'][0].startswith('تغيّر اسم «'))
        self.assertEqual(len(preview['changes']), 1)
        self.assertEqual(preview['more'], 0)
        self.assertEqual(preview['additions'], 0)

    def test_single_item_defaults_do_not_replace_given_values_or_invent_a_row(self):
        def arrange(b):
            objects=furnish(b)['floors']['ground']['rooms'][0]['objects']
            objects[0].update(y=.15,dir='z')
            objects[1].update(count=3)
            return b
        rev,_=self.change(arrange)
        table,row=rev.model['floors']['ground']['rooms'][0]['objects'][:2]
        self.assertEqual((table['y'],table['count'],table['pitch'],table['dir']),(.15,1,table['d'],'z'))
        self.assertEqual(row['count'],3)
        self.assertNotIn('pitch',row)
        self.assertTrue(any('الطاولات والكراسي' in a for a in rev.model['meta']['assumptions']))

    def test_new_anonymous_chairs_and_named_table_block_export(self):
        def anonymous(b):
            room=b['floors']['ground']['rooms'][0]
            room['furniture'].append(dict(id='a_objects_1',name='طاولة',mat='furn',
                                          x=8,z=5,w=1.2,d=.8,h=.75))
            room['objects']=[dict(kind='chair',name='كرسي',x=8,z=z,w=.45,d=.45,h=.9)
                             for z in (4.4,5.6)]
            return b
        rev,data=self.change(anonymous)
        room=rev.model['floors']['ground']['rooms'][0]
        self.assertEqual(room['furniture'],self.base.model['floors']['ground']['rooms'][0]['furniture'])
        self.assertEqual(len({o['id'] for o in room['objects']}),3)
        self.assertEqual([o['kind'] for o in room['objects']],['chair','chair','table'])
        self.assertEqual(room['objects'][2]['id'],'a_objects_1')
        self.assertEqual([o['z'] for o in room['objects']],[4.4,5.6,5])
        self.assertTrue(data['edit_preview']['seating_overlap'])
        self.assertEqual(data['edit_preview']['additions'],3)
        execute_persisted_plan_command(self.store, PROJECT, dict(action='approve',expected_head=rev.id,
            confirmed=True,acknowledge_concept_only=True), actor_id=ACTOR, verifier=service.existing_geometry_verifier)
        self.assertTrue(service.artifact(self.store,PROJECT,ACTOR,dict(action='artifact',
            format='gltf',revision_id=rev.id))['data_base64'])

    def test_lost_previous_identity_is_not_reassigned(self):
        from acs_plan_bridge import _state_new_seating_defaults
        after=furnish(copy.deepcopy(self.base.model))
        room=after['floors']['ground']['rooms'][0]
        del room['furniture'][0]['id']
        del room['objects'][1]['id']
        original=copy.deepcopy(after)
        _state_new_seating_defaults(self.base.model,after)
        self.assertEqual(after,original)

    def test_no_arbitrary_metadata(self):
        def change(b):
            furnish(b)
            b['floors']['ground']['rooms'][0]['furniture'][0]['comment']='private-non-visual-field'
            return b
        _,data=self.change(change)
        self.assertNotIn('private-non-visual-field',str(data['edit_preview']))


if __name__=='__main__':
    unittest.main()
