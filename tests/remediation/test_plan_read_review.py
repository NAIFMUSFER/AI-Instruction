"""A read is reviewed as a read: its name, its original beside it, its suggestions (U13).

Before: a read was saved as «البديل A», the review never showed the uploaded
original next to the draft, and the changes a «revise» read suggested
(meta.added) were not shown anywhere. No provider is called.
"""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_plan_sources as SRC
import acs_workspace_service as S
from test_connected_workspace import ACTOR, PROJECT, Runner
from test_plan_read_transcription import SOURCE, Store, command, fixture, picture, read, row


class ReadReview(Store):
    def test_a_read_is_named_for_the_owner_and_shows_its_original_and_suggestions(self):
        case = fixture('a_cad_ground')
        building = copy.deepcopy(case['read'])
        building['meta'] = {'added': ['دمج المطبخ مع غرفة الطعام لتوسيع المطبخ.']}
        result, _ = read(case, 'revise', building)
        cmd = dict(command(case, 'revise'), source_read={'scale': {'kind': 'extent'}, 'north': 'arrow'})
        with patch.object(SRC, 'read_source', return_value=(row(), picture())):
            S.generate_and_save(self.store, PROJECT, ACTOR, cmd, runner=Runner(result['building']))
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertTrue(view['history'][-1]['note'].startswith('مقروء من ملفك · task:'))
        info = view['plan_source']
        self.assertEqual(info['floors'], [{'source_id': SOURCE, 'page': 1, 'level': 0}])
        self.assertEqual((info['mode'], info['scale'], info['north']), ('revise', {'kind': 'extent'}, 'arrow'))
        self.assertEqual(info['suggested_changes'], ['دمج المطبخ مع غرفة الطعام لتوسيع المطبخ.'])

    def test_a_described_plan_has_no_read_review(self):
        from test_connected_workspace import command as described, model
        S.generate_and_save(self.store, PROJECT, ACTOR, described(), runner=Runner(model()))
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertNotIn('plan_source', view)
        self.assertTrue(view['history'][-1]['note'].startswith('البديل A'))

    def test_the_preview_of_a_saved_source_is_served(self):
        class Rows:
            def _request(self, *args, **kwargs):
                return [dict(row(), preview_sha256=SRC.sha(picture()), preview_media_type='image/png')]
        with patch.object(SRC, 'object_request', return_value=picture()):
            out = SRC.preview_of(Rows(), PROJECT, SOURCE)
        self.assertEqual(out['media_type'], 'image/png')
        http = (ROOT / 'acs_workspace_http.py').read_text(encoding='utf-8')
        self.assertIn('elif action == "preview":', http)


# The shipped progressPhase run in Node for each kind of job: the words its phase
# line shows. Review 2026-11-30 (#25): this test matched the source text
# "LAYOUT:progressState.read?'قراءة المخطط'", which the designer's branch split
# while a read still showed «قراءة المخطط»; what the owner sees is checked instead.
PHASE_LINE = r"""
const fs=require('fs'),vm=require('vm');
const src=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8');
const start=src.indexOf('function progressPhase('),end=src.indexOf('function beginJob(',start);
if(start<0||end<0)throw new Error('progressPhase is not found before beginJob');
const out=[];
for(const [job,phase] of JSON.parse(process.argv[1])){
  const shown={};
  const $=id=>shown[id]||(shown[id]={textContent:'',dataset:{},hidden:false});
  const page=vm.createContext({$,progressState:job,progressTick(){},Date});
  vm.runInContext(src.slice(start,end),page);
  page.progressPhase(phase);
  out.push(shown.cwJobPhase.textContent);
}
console.log(JSON.stringify(out));
"""


def phase_lines(cases):
    """[(progressState, phase)] -> the text #cwJobPhase shows for each."""
    run = subprocess.run(['node', '-e', PHASE_LINE, json.dumps(cases)], cwd=ROOT,
                         capture_output=True, text=True, timeout=60)
    if run.returncode:
        raise AssertionError(run.stderr[-1500:])
    return json.loads(run.stdout)


class PageWording(unittest.TestCase):
    def test_the_phase_line_says_reading_for_a_read_and_only_for_a_read(self):
        read, design, described = {'read': True}, {'design': True}, {}
        self.assertEqual(phase_lines([[read, 'LAYOUT'], [design, 'LAYOUT'], [described, 'LAYOUT'],
                                      [read, 'REVIEW'], [design, 'REVIEW']]),
                         ['قراءة المخطط', 'تصميمك يتشكّل الآن… نوزّع الغرف ونحدّد مواقع الأبواب والنوافذ.', 'توزيع الغرف على الأدوار',
                          'مراجعة المخطط', 'مقيّم مستقل يراجع التصميم وقد يعيده للتحسين'])

    def test_design_progress_is_about_the_building_on_both_routes(self):
        for provider in ('openai', 'anthropic'):
            lines = phase_lines([[{'design': True, 'provider': provider}, phase]
                                 for phase in ('LAYOUT', 'REVIEW', 'SAVING', 'RECONNECTING')])
            self.assertEqual(lines[0], 'تصميمك يتشكّل الآن… نوزّع الغرف ونحدّد مواقع الأبواب والنوافذ.')
            self.assertNotRegex(' '.join(lines).lower(), r'openai|anthropic|claude|fal\.ai')

    def test_step_two_dialog_progress_and_errors_speak_of_reading(self):
        page = (ROOT / 'public/app/ui/plan-upload.mjs').read_text(encoding='utf-8')
        cw = (ROOT / 'public/app/ui/connected-workspace.mjs').read_text(encoding='utf-8')
        self.assertIn("title:'قراءة مخططك'", page)
        self.assertIn('قراءة واحدة لكل دور', page)
        # The time measured on live reads, not the 20 to 30 s once promised (live QA
        # 2026-11-30: a coloured villa plan read in 208 and 232 s).
        self.assertNotIn('من 20 إلى 30 ثانية', page)
        self.assertIn('من نصف دقيقة إلى دقيقتين', page)
        self.assertIn('نحو خمس دقائق', page)
        self.assertIn('سنتات', page)
        self.assertIn("onOk:()=>{if($('cwStatus').classList.contains('bad'))status('');}", cw)
        self.assertIn('planUpload?.review(data);', cw)
        self.assertIn("'التعديلات المقترحة على مخططك'", page)
        self.assertIn("'الأصل من ملفك'", page)


if __name__ == '__main__':
    unittest.main()
