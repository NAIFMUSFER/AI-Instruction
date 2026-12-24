"""Synthetic café. Real SQLite revisions, review and draft/approval boundaries."""
import copy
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
from acs_edit_preview import draft_model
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
