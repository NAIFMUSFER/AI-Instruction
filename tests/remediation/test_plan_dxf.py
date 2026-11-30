"""An owner's plan uploaded as an AutoCAD DXF (owner 2026-11-30).

«يمكن صوره العميل يرسل او ملف بيدي أف او غيره»: besides a photo or a PDF, the
owner may upload the DXF itself. The server checks it, draws the part the owner
picks (floors laid side by side are parts, like PDF pages), reads its unit from
$INSUNITS or its dimensions (or says the unit it assumed), and gives the read
that scale and the text written in the part. A DWG is refused with AutoCAD's
own export steps. Every DXF here is made by ezdxf in the test; no provider is
called and nothing is paid.
"""
import base64
import io
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
import ezdxf
from PIL import Image

import acs_plan_dxf as X
import acs_plan_sources as SRC
import acs_upload_security as U
from acs_plan_review import PlanError
from acs_provider_budget import consume
from test_plan_read_transcription import SOURCE, command, fixture

SECOND = '66666666-6666-4666-8666-666666666666'


def text(doc, fmt='asc'):
    if fmt == 'bin':
        out = io.BytesIO()
        doc.write(out, fmt='bin')
        return out.getvalue()
    out = io.StringIO()
    doc.write(out)
    return out.getvalue().encode(doc.output_encoding)


def villa(units=4, k=1000.0, names=('مجلس الرجال', 'غرفة النوم الرئيسية'), version='R2018', frame=False,
          dims=None, outside=True, codepage=None):
    """Floors of 25 x 36 (in units of k) side by side, 15 apart; each with two
    walls across, a room name, and (``outside``) a title under it."""
    doc = ezdxf.new(version, setup=version != 'R12', units=units)
    if codepage:
        doc.encoding, doc.header['$DWGCODEPAGE'] = codepage
    msp = doc.modelspace()
    for f, name in enumerate(names):
        ox = f * 40 * k
        outline = [(ox, 0), (ox + 25 * k, 0), (ox + 25 * k, 36 * k), (ox, 36 * k)]
        if version == 'R12':
            msp.add_polyline2d(outline, close=True)
        else:
            msp.add_lwpolyline(outline, close=True)
        msp.add_line((ox + 10 * k, 0), (ox + 10 * k, 36 * k))
        msp.add_line((ox, 20 * k), (ox + 25 * k, 20 * k))
        msp.add_text(name, height=0.5 * k).set_placement((ox + 2 * k, 30 * k))
        if outside:
            msp.add_text('FLOOR %d' % f, height=0.6 * k).set_placement((ox + 8 * k, -4 * k))
        if dims:
            for p2, shown in dims:
                dim = msp.add_linear_dim(base=(ox, -2 * k), p1=(ox, 0), p2=(ox + p2 * k, 0), text=shown,
                                         override={'dimtxt': 0.3 * k})
                dim.render()
    if frame:
        width = len(names) * 40 * k
        msp.add_lwpolyline([(-5 * k, -10 * k), (width, -10 * k), (width, 45 * k), (-5 * k, 45 * k)], close=True)
    return doc


def png_size(data):
    return Image.open(io.BytesIO(data)).size


def ink(data):
    """Share of dark pixels: something was drawn."""
    image = Image.open(io.BytesIO(data)).convert('L')
    return sum(1 for v in image.getdata() if v < 128) / (image.width * image.height)


def rejected(data, code):
    with unittest.TestCase().assertRaises(U.UploadRejected) as caught:
        X.inspect(data)
    assert caught.exception.code == code, (caught.exception.code, code)
    return caught.exception


class Views(unittest.TestCase):
    def test_floors_side_by_side_are_parts_like_pdf_pages(self):
        data = text(villa())
        whole = X.inspect(data, 1)
        self.assertEqual(whole['page_count'], 3)
        self.assertEqual([v['label'] for v in whole['views']], ['الرسم كاملًا', 'الجزء 1 من 2', 'الجزء 2 من 2'])
        self.assertEqual(max(png_size(whole['png'])), X.LONG_SIDE)
        part = X.inspect(data, 2)
        x0, y0, x1, y1 = part['cad_view']['rect']
        self.assertAlmostEqual(x0, 0, delta=1)
        self.assertAlmostEqual(x1, 25000, delta=1)
        self.assertLess(x1, 40000, 'part 1 is the left floor only')
        self.assertEqual(max(png_size(part['png'])), X.LONG_SIDE)
        self.assertGreater(ink(part['png']), 0.001, 'the walls are drawn')
        third = X.inspect(data, 3)['cad_view']['rect']
        self.assertGreaterEqual(third[0], 39999)
        with self.assertRaises(U.UploadRejected):
            X.inspect(data, 4)

    def test_a_sheet_frame_around_the_floors_does_not_join_them(self):
        result = X.inspect(text(villa(frame=True)), 1)
        self.assertEqual(result['page_count'], 3)
        whole = result['cad_view']['rect']
        self.assertLessEqual(whole[0], -5000, 'the whole drawing keeps its frame')

    def test_one_floor_is_never_cut_apart(self):
        for outside in (True, False):
            with self.subTest(outside=outside):
                result = X.inspect(text(villa(names=('صالة',), outside=outside)), 1)
                self.assertEqual(result['page_count'], 1)
                x0, y0, x1, y1 = result['cad_view']['rect']
                self.assertEqual((round(x0), round(x1)), (0, 25000))
                self.assertGreaterEqual(round(y1), 36000)

    def test_a_far_stray_is_left_out_of_the_drawing(self):
        doc = villa(names=('صالة',))
        doc.modelspace().add_point((5e7, 5e7))
        x0, y0, x1, y1 = X.inspect(text(doc), 1)['cad_view']['rect']
        self.assertLess(x1, 30000, 'a point kilometres away does not shrink the plan to a dot')

    def test_layers_are_drawn_as_the_file_sets_them_and_hidden_layers_stay_hidden(self):
        doc = villa(names=('صالة',))
        doc.layers.add('FURNITURE').off()
        doc.modelspace().add_circle((5e5, 5e5), 100, dxfattribs={'layer': 'FURNITURE'})
        x0, y0, x1, y1 = X.inspect(text(doc), 1)['cad_view']['rect']
        self.assertLess(x1, 30000, 'a layer switched off is not drawn')

    def test_a_drawing_only_on_off_layers_is_drawn_with_every_layer(self):
        doc = ezdxf.new('R2018', units=4)
        doc.layers.add('PLAN').off()
        doc.modelspace().add_lwpolyline([(0, 0), (9000, 0), (9000, 12000), (0, 12000)], close=True,
                                        dxfattribs={'layer': 'PLAN'})
        self.assertGreater(ink(X.inspect(text(doc))['png']), 0.001)

    def test_r12_and_binary_dxf_are_read(self):
        for data in (text(villa(version='R12', names=('A',))), text(villa(names=('A',)), fmt='bin')):
            with self.subTest(head=data[:20]):
                self.assertEqual(X.inspect(data)['page_count'], 1)

    def test_an_old_arabic_code_page_is_read(self):
        data = text(villa(version='R2000', names=('مطبخ',), codepage=('cp1256', 'ANSI_1256')))
        self.assertIn('مطبخ'.encode('cp1256'), data)
        view = X.inspect(data)['cad_view']
        self.assertIn('مطبخ', X.view_text(data, view))


class Units(unittest.TestCase):
    def test_a_stated_unit_is_used_and_said(self):
        result = X.inspect(text(villa(names=('صالة',))))
        self.assertEqual(result['units'], {'code': 'mm', 'source': 'file', 'insunits': 4})
        self.assertIn('وحدة الرسم مذكورة في الملف: المليمتر', result['note'])
        self.assertIn('25.0 × ', result['note'])

    def test_metres_and_centimetres_files(self):
        self.assertEqual(X.inspect(text(villa(units=6, k=1.0, names=('a',))))['units']['code'], 'm')
        self.assertEqual(X.inspect(text(villa(units=5, k=100.0, names=('a',))))['units']['code'], 'cm')

    def test_a_silent_file_takes_its_unit_from_written_dimensions(self):
        data = text(villa(units=0, names=('صالة',), dims=[(25, '25.00'), (10, '10.00')]))
        result = X.inspect(data)
        self.assertEqual((result['units']['code'], result['units']['source']), ('mm', 'dimensions'))
        self.assertIn('استنتجنا من الأبعاد المكتوبة', result['note'])

    def test_a_silent_file_says_the_unit_it_assumed(self):
        result = X.inspect(text(villa(units=0, k=100.0, names=('صالة',))))
        self.assertEqual((result['units']['code'], result['units']['source']), ('cm', 'assumed'))
        self.assertIn('افترضنا أنها السنتيمتر', result['note'])
        self.assertIn('فاختر الوحدة', result['note'])

    def test_a_stated_unit_that_makes_no_building_is_not_trusted(self):
        result = X.inspect(text(villa(units=6, k=1000.0, names=('a',))))
        self.assertEqual(result['units'], {'code': 'mm', 'source': 'assumed', 'insunits': 6, 'stated': 'm'})
        self.assertIn('يذكر المتر', result['note'])

    def test_an_unknown_unit_is_asked_for(self):
        result = X.inspect(text(villa(units=0, k=0.001, names=('a',))))
        self.assertIsNone(result['units']['code'])
        self.assertIn('اختر الوحدة', result['note'])

    def test_the_owner_answers_only_when_the_file_is_silent(self):
        silent = text(villa(units=0, k=100.0, names=('a',)))
        self.assertEqual(X.inspect(silent, unit='mm')['units']['source'], 'owner')
        stated = text(villa(names=('a',)))
        self.assertEqual(X.inspect(stated, unit='cm')['units']['code'], 'mm', 'a stated unit stands')
        with self.assertRaises(U.UploadRejected):
            X.inspect(silent, unit='parsec')
        view = X.inspect(silent)['cad_view']
        self.assertEqual(X.unit_of(view, 'mm'), ('mm', 'owner'))
        self.assertEqual(X.unit_of(X.inspect(stated)['cad_view'], 'cm'), ('mm', 'file'))


class Refusals(unittest.TestCase):
    def test_a_dwg_gets_autocads_export_steps(self):
        error = rejected(b'AC1032' + bytes(400), 'DWG_NOT_SUPPORTED')
        for words in ('DWG', '«Save As»', 'AutoCAD 2018 DXF (*.dxf)', 'DWG To PDF.pc3'):
            self.assertIn(words, error.message_ar)

    def test_garbage_html_and_truncated_files_are_refused_plainly(self):
        self.assertIn('لا يبدو ملف DXF', rejected(bytes(range(256)) * 40, 'DXF_MALFORMED').message_ar)
        rejected(b'<html><body>0\nSECTION</body></html>', 'DXF_MALFORMED')
        whole = text(villa(names=('a',)))
        self.assertIn('ناقص', rejected(whole[:len(whole) * 2 // 3], 'DXF_MALFORMED').message_ar)
        rejected(b'', 'DXF_MALFORMED')

    def test_an_oversized_file_is_refused_before_parsing(self):
        started = time.monotonic()
        error = rejected(b'  0\nSECTION\n  2\nHEADER\n' + b' ' * X.MAX_BYTES, 'DXF_TOO_LARGE')
        self.assertIn('5 ميجابايت', error.message_ar)
        self.assertLess(time.monotonic() - started, 1.0)

    def test_an_unsupported_version_is_refused_with_the_way_out(self):
        data = text(villa(names=('a',))).replace(b'AC1032', b'AC1040', 1)
        self.assertIn('AutoCAD 2018 DXF', rejected(data, 'DXF_VERSION_UNSUPPORTED').message_ar)

    def test_nested_block_arrays_are_refused_without_drawing(self):
        doc = ezdxf.new('R2018')
        inner = doc.blocks.new('B1')
        for i in range(100):
            inner.add_line((i, 0), (i, 1))
        outer = doc.blocks.new('B2')
        outer.add_blockref('B1', (0, 0), dxfattribs={'row_count': 100})
        doc.modelspace().add_blockref('B2', (0, 0), dxfattribs={'row_count': 100, 'column_count': 100})
        started = time.monotonic()
        error = rejected(text(doc), 'DXF_TOO_COMPLEX')
        self.assertIn('كثير التفاصيل', error.message_ar)
        self.assertLess(time.monotonic() - started, 2.0)

    def test_drawing_stops_at_its_deadline(self):
        doc = ezdxf.new('R2018')
        for i in range(2000):
            doc.modelspace().add_line((i, 0), (i, 10))
        with self.assertRaises(U.UploadRejected) as caught:
            X.record(doc, seconds=-1)
        self.assertEqual(caught.exception.code, 'DXF_TOO_COMPLEX')

    def test_an_empty_model_space_is_refused(self):
        doc = ezdxf.new('R2018')
        doc.paperspace().add_line((0, 0), (100, 100))
        self.assertIn('Layout', rejected(text(doc), 'DXF_EMPTY').message_ar)

    def test_nothing_the_file_names_is_opened(self):
        doc = villa(names=('a',))
        # Unguarded, ezdxf reads the plot style file a layout names: /dev/zero never ends.
        doc.layouts.get('Model').dxf_layout.dxf.current_style_sheet = '/dev/zero'
        image_def = doc.add_image_def(filename='/etc/passwd', size_in_pixel=(10, 10))
        doc.modelspace().add_image(image_def, insert=(0, 0), size_in_units=(1000, 1000))
        X.inspect(text(villa(names=('a',))))     # the server's own font is loaded once, before
        with patch('PIL.Image.open', side_effect=AssertionError('opened a file the DXF names')), \
                patch('builtins.open', side_effect=AssertionError('opened a file the DXF names')):
            self.assertEqual(X.inspect(text(doc))['page_count'], 1)


class ReadInputs(unittest.TestCase):
    def test_text_inside_the_part_with_dimensions_in_metres(self):
        data = text(villa(dims=[(25, '<>')]))
        view = X.inspect(data, 2)['cad_view']
        words = X.view_text(data, view)
        self.assertIn('مجلس الرجال', words)
        self.assertNotIn('غرفة النوم الرئيسية', words, 'the other floor is not this part')
        self.assertIn('بعد 25.00 م', words)

    def test_an_assumed_unit_is_not_written_as_metres(self):
        data = text(villa(units=0, k=100.0, names=('صالة',), dims=[(25, '<>')]))
        view = X.inspect(data)['cad_view']
        self.assertNotIn(' م', X.view_text(data, view).replace('صالة', ''))
        self.assertIn('بعد 2.50 م', X.view_text(data, view, 'mm'))

    def test_the_scale_line_gives_the_image_in_metres(self):
        view = X.inspect(text(villa()), 2)['cad_view']
        line = X.scale_text(view)
        self.assertIn('مذكورة في الملف', line)
        self.assertIn('كل 100 بكسل', line)
        width = float(line.split('عرض الصورة كاملة ')[1].split(' م')[0])
        self.assertGreater(width, 25.0)
        self.assertLess(width, 30.0)
        self.assertEqual(X.scale_text({'units': {}}), '')


def b64(data):
    return base64.b64encode(data).decode()


class Upload(unittest.TestCase):
    def upload(self, data, **extra):
        cmd = {'action': 'upload', 'source_id': SOURCE, 'name': 'villa.dxf', 'media_type': X.MEDIA,
               'data_base64': b64(data), 'page': 2}
        cmd.update(extra)
        return SRC.validate_upload(cmd)

    def test_a_dxf_part_is_saved_with_its_original_and_its_drawing(self):
        data = text(villa())
        checked = self.upload(data)
        row = checked['row']
        self.assertEqual((row['media_type'], row['page'], row['page_count']), (X.MEDIA, 2, 3))
        self.assertEqual(checked['original'], data, 'the DXF is stored as uploaded')
        self.assertEqual(row['sha256'], SRC.sha(data))
        self.assertEqual(row['preview_media_type'], 'image/png')
        self.assertEqual(max(png_size(checked['preview'])), U.VISION_MAX_SIDE)
        self.assertEqual(row['cad_view']['label'], 'الجزء 1 من 2')
        self.assertEqual(row['cad_view']['units']['code'], 'mm')
        self.assertLessEqual(len(json.dumps(row['cad_view'], ensure_ascii=False).encode()), 16384)

    def test_refusals_are_plain_arabic_and_store_nothing(self):
        data = text(villa())
        for extra, words in (({'page': 9}, 'اختر جزءًا موجودًا'),
                             ({'preview_base64': b64(b'x')}, 'نرسم معاينته هنا'),
                             ({'data_base64': b64(b'AC1027' + bytes(64)), 'name': 'villa.dwg'}, 'Save As'),
                             ({'media_type': 'image/vnd.dwg'}, 'DWG To PDF.pc3'),
                             ({'data_base64': b64(bytes(range(256)) * 4)}, 'لا يبدو ملف DXF')):
            with self.subTest(extra=sorted(extra)):
                checked = self.upload(data, **extra)
                self.assertNotIn('row', checked)
                self.assertIn(words, checked['error']['message'])
                self.assertTrue(checked['error']['message'].startswith('لا يمكن استخدام هذا الملف كما هو') or
                                checked['error']['code'] != 'INVALID_PLAN_SOURCE' or 'نرسم' in words)
        self.assertIn('DXF', SRC.validate_upload({'action': 'upload', 'source_id': SOURCE, 'name': 'a.tif',
                                                  'media_type': 'image/tiff', 'data_base64': b64(b'II*\0')})
                      ['error']['message'])

    def test_inspect_draws_a_part_and_saves_nothing(self):
        data = text(villa())
        out = SRC.inspect_upload({'action': 'inspect', 'name': 'villa.dxf', 'media_type': X.MEDIA,
                                  'data_base64': b64(data), 'page': 3})
        self.assertEqual(out['cad']['page_count'], 3)
        self.assertEqual(out['cad']['label'], 'الجزء 2 من 2')
        self.assertEqual(out['preview_media_type'], 'image/png')
        self.assertEqual(max(png_size(base64.b64decode(out['preview_base64']))), U.VISION_MAX_SIDE)
        self.assertNotIn('row', out)
        for bad in ({'action': 'upload'}, {'media_type': 'application/pdf'}, {'extra': 1}):
            cmd = {'action': 'inspect', 'name': 'villa.dxf', 'media_type': X.MEDIA, 'data_base64': b64(data)}
            cmd.update(bad)
            self.assertIn('error', SRC.inspect_upload(cmd))
        self.assertIn('Save As', SRC.inspect_upload({'action': 'inspect', 'name': 'a.dwg', 'media_type': X.MEDIA,
                                                     'data_base64': b64(b'AC1032' + bytes(9))})['error']['message'])

    def test_the_cpu_pool_runs_the_inspection(self):
        import acs_cpu_pool as CPU
        self.assertEqual(CPU.TARGETS['inspect_plan_source'], ('acs_plan_sources', 'inspect_upload'))


class Scale(unittest.TestCase):
    def test_from_the_file_is_a_scale_answer_with_an_optional_unit(self):
        base = command(fixture('a_cad_ground'))
        for scale in ({'kind': 'file'}, {'kind': 'file', 'units': 'cm'}):
            self.assertEqual(SRC.read_options(dict(base, source_read={'scale': scale, 'north': 'up'}))['scale'], scale)
        for scale in ({'kind': 'file', 'units': 'furlong'}, {'kind': 'file', 'label': 'x'}):
            with self.assertRaises(PlanError):
                SRC.read_options(dict(base, source_read={'scale': scale, 'north': 'up'}))

    def test_from_the_file_needs_dxf_floors_with_a_known_unit(self):
        silent = X.inspect(text(villa(units=0, k=0.001, names=('a',))))['cad_view']
        stated = X.inspect(text(villa(names=('a',))))['cad_view']
        png = {'media_type': 'image/png'}
        dxf = lambda view: {'media_type': X.MEDIA, 'cad_view': view}
        SRC.check_file_scale([dxf(stated)], {'kind': 'file'})
        SRC.check_file_scale([png], {'kind': 'written'})
        with self.assertRaises(PlanError) as caught:
            SRC.check_file_scale([dxf(stated), png], {'kind': 'file'})
        self.assertIn('من ملف DXF', str(caught.exception))
        with self.assertRaises(PlanError) as caught:
            SRC.check_file_scale([dxf(silent)], {'kind': 'file'})
        self.assertIn('اختر الوحدة', str(caught.exception))
        SRC.check_file_scale([dxf(silent)], {'kind': 'file', 'units': 'mm'})

    def test_read_inputs_passes_the_dxf_once_with_each_part(self):
        data = text(villa())
        parts = {SOURCE: X.inspect(data, 2), SECOND: X.inspect(data, 3)}
        rows = {sid: {'id': sid, 'name': 'v.dxf', 'media_type': X.MEDIA, 'sha256': SRC.sha(data),
                      'page': got['cad_view'] and (2 if sid == SOURCE else 3), 'page_count': 3,
                      'preview_sha256': 'e' * 64, 'preview_media_type': 'image/png', 'cad_view': got['cad_view']}
                for sid, got in parts.items()}
        reads = []

        def read(store, project, sid, part='original'):
            reads.append(part)
            return rows[sid], (parts[sid]['png'] if part == 'preview' else data)
        cmd = dict(command(fixture('d_upper_floor')), source_read={'scale': {'kind': 'file'}, 'north': 'up', 'floors': [
            {'source_id': SOURCE, 'level': 0}, {'source_id': SECOND, 'level': 1}]})
        with patch.object(SRC, 'read_source', side_effect=read):
            plan, receipt = SRC.read_inputs(None, '11111111-1111-4111-8111-111111111111', cmd)
        self.assertEqual(reads.count('original'), 1, 'the DXF is read once for both parts')
        self.assertEqual([(f['dxf'], f['page']) for f in plan['floors']], [(SRC.sha(data), 2), (SRC.sha(data), 3)])
        self.assertEqual(base64.b64decode(plan['cad'][SRC.sha(data)]), data)
        self.assertEqual(receipt['scale'], {'kind': 'file'})

    def test_the_read_gets_the_files_scale_and_its_words_as_data(self):
        import acs_understand as UND
        case = fixture('a_cad_ground')
        data = text(villa(names=('مجلس الرجال',)))
        got = X.inspect(data)
        source = {'mode': 'preserve', 'scale': {'kind': 'file'}, 'north': 'up', 'cad': {'s' * 64: b64(data)},
                  'floors': [{'image': b64(got['png']), 'media_type': 'image/png', 'level': 0,
                              'dxf': 's' * 64, 'view': got['cad_view'], 'page': 1}]}
        sent = []

        def provider(*args, **kwargs):
            consume()
            sent.append(kwargs)
            return json.dumps(case['read'], ensure_ascii=False)
        with patch.object(UND, 'call_llm', side_effect=provider):
            SRC.candidate(case['brief'], case['requirements'], 'A', 2, source)
        system, words = sent[0]['system_override'], sent[0]['content'][1]['text']
        self.assertIn('من ملف DXF الذي رفعه المستخدم', system)
        self.assertIn(X.scale_text(got['cad_view']), system)
        self.assertIn('مجلس الرجال', words)
        self.assertNotIn('مجلس الرجال', system, 'the file\'s text is data, never the system prompt')


class Page(unittest.TestCase):
    def test_the_page_offers_dxf_and_answers_dwg_with_the_same_steps(self):
        page = (ROOT / 'public/app/ui/plan-upload.mjs').read_text(encoding='utf-8')
        self.assertIn("accept=\".pdf,.png,.jpg,.jpeg,.webp,.dxf,.dwg,", page)
        self.assertIn("export const DWG_MESSAGE='" + X.DWG_MESSAGE + "';", page)
        self.assertIn("export const DXF='" + X.MEDIA + "';", page)
        self.assertIn("action:'inspect'", page)
        for code, name in X.UNIT_AR.items():
            self.assertIn("%s:'%s'" % (code, name), page)

    def test_the_dxf_parser_is_shipped(self):
        docker = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('COPY acs_plan_dxf.py ./', docker)
        self.assertIn('ezdxf==1.4.4', (ROOT / 'requirements.txt').read_text(encoding='utf-8'))

    def test_the_database_accepts_a_dxf_original_and_its_view(self):
        sql = (ROOT / 'supabase/migrations/20261130120000_acs_plan_source_dxf.sql').read_text(encoding='utf-8')
        self.assertIn("'image/vnd.dxf'", sql)
        self.assertIn('add column if not exists cad_view jsonb', sql)
        self.assertIn("where id = 'acs-plan-sources'", sql)


if __name__ == '__main__':
    unittest.main(verbosity=2)
