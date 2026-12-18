"""Reopen a real persisted plan through two independent HTTP handlers.
No network, credentials, live services, or real billing.
"""
import asyncio
import copy
from unittest.mock import patch
import unittest

import acs_workspace_http as H
import test_workspace_job_lifecycle as harness
from test_connected_workspace import PROJECT, ACTOR, JOB, model, command
import test_chat_edit_launch as fixtures


class PendingSize(unittest.IsolatedAsyncioTestCase):
    setUp = harness.GeneratedVersionChoice.setUp
    history = harness.GeneratedVersionChoice.history
    head = harness.GeneratedVersionChoice.head
    manual_edit = harness.GeneratedVersionChoice.manual_edit
    job = harness.GeneratedVersionChoice.job
    poll = harness.GeneratedVersionChoice.poll

    async def proposal(self):
        self.generated = model()
        await self.job(dict(command(), job_id=harness.OTHER))
        self.base = self.head()
        self.second = H.WorkspaceMiddleware(None)
        self.edits = 0
        case = self

        class Resize:
            def run(self, target, kwargs, **controls):
                case.edits += 1
                building = copy.deepcopy(kwargs['building'])
                fixtures.ProposedSize().grown(building)
                return building

        with patch('acs_generation_job.default_runner', return_value=Resize()):
            self.edit_command = {'action':'chat_edit', 'job_id':JOB, 'expected_head':self.base,
                            'confirmed':True, 'max_provider_calls':3,
                            'notes':[{'text':'كبّر الغرفة A إلى 10 × 9 م صافية'}]}
            await self.job(self.edit_command)
        self.assertEqual(self.edits, 1)
        self.assertEqual(self.head(), self.base)
        job = await self.poll()
        self.assertEqual(job.get('error_code'), 'CHAT_EDIT_PROPOSED_SIZE', job)
        reopened = H._last_failed_job(self.store, PROJECT, ACTOR, self.base)
        self.assertFalse(job['can_resume'])
        self.assertEqual(job['decision'], reopened['decision'])
        d = job['decision']
        self.assertEqual((d['state'], d['additional_cost_cents']), ('WAITING_FOR_DECISION', 0))
        self.assertEqual((d['requested_area_m2'], d['proposed_area_m2'], d['shortfall_m2']), (90,81,9))
        self.assertEqual(d['revision_id'], self.base)
        self.assertNotIn('building', str(d))
        return dict(action='adopt_proposed_size', job_id=JOB, expected_head=self.base,
                    question_id=d['id'], confirmed=True)

    async def test_answer_elsewhere_then_reopen_and_retry_no_new_charge(self):
        answer = await self.proposal()
        limits = list(self.limiter.calls)
        with patch.object(H.SPEND, 'reserve', side_effect=AssertionError('no second reservation')):
            status, result = await harness.call(self.second, answer)
            self.assertEqual(status,200,result)
            saved = result['revision_id']
            self.assertNotEqual(saved, self.base)
            self.assertIsNone(H._last_failed_job(self.store,PROJECT,ACTOR,saved))
            again = await self.poll()
            self.assertEqual(again['decision']['state'], 'RESOLVED')
            self.assertEqual(again['proposal']['adopted_revision_id'],saved)
            self.assertIsNone(again['error_message'])
            status, replay = await harness.call(self.second,self.edit_command)
            self.assertEqual(status,202,replay)
            self.assertEqual(replay['job']['decision'],again['decision'])
            status,result = await harness.call(self.middleware,answer)
            self.assertEqual((status,result.get('revision_id')),(200,saved),result)
        self.assertEqual((len(self.history()),self.edits,self.limiter.calls),(2,1,limits))

    async def test_stale_answer_does_not_replace_new_edit(self):
        answer = await self.proposal()
        for wrong in [dict(answer,question_id='wrong'), dict(answer,confirmed=False)]:
            status,_ = await harness.call(self.second,wrong)
            self.assertIn(status,[400,403,409,422])
            self.assertEqual(self.head(),self.base)
        self.manual_edit([0,0,7,7])
        edited = self.head()
        status, _ = await harness.call(self.second,answer)
        self.assertEqual(status,409)
        self.assertEqual(self.head(),edited)
        self.assertEqual((await self.poll())['decision']['state'],'SUPERSEDED')
        self.assertEqual((len(self.history()),self.edits),(2,1))

    async def test_two_clicks_one_saved_result(self):
        answer = await self.proposal()
        replies = await asyncio.gather(*(harness.call(server,answer) for server in (self.middleware,self.second)))
        self.assertEqual([(s,r.get('revision_id')) for s,r in replies],[(200,self.head())]*2,replies)
        self.assertEqual((len(self.history()),self.edits),(2,1))

if __name__=='__main__':
    unittest.main()
