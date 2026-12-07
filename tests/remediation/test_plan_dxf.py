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


QA_VILLA = HERE / 'fixtures' / 'dxf' / 'qa-villa-2floors.dxf'


def qa_room(i, name, role, rect, doors=()):
    return {'id': 'r%d' % i, 'name': name, 'role': role, 'rect': rect, 'doors': list(doors), 'windows': []}


def qa_read(rooms):
    """A provider reply as the live read of 2026-11-30 gave it (sizes estimated from the PNG)."""
    return {'site': {'w': 14.26, 'd': 13.18}, 'floor_height': 3.2, 'wall_h': 3, 'wall_t': 0.2,
            'levels': [{'index': 0, 'template': 'ground'}], 'meta': {'added': []}, 'floors': {'ground': {'rooms': rooms}}}


# The live paid read (shots read-L0/read-L1): every size estimated from the drawing.
LIVE_GROUND = [qa_room(1, 'مطبخ', 'kitchen', [0.3, 0.35, 3.92, 5.2]),
               qa_room(2, 'دورة مياه', 'bathroom', [4.22, 0.35, 3.07, 5.2]),
               qa_room(3, 'مدخل ودرج', 'stair', [7.29, 0.35, 5.02, 5.2]),
               qa_room(4, 'مجلس', 'majlis', [0.3, 5.55, 5.84, 4.8], [{'edge': 'N', 'offset': 2.9, 'width': 0.9}]),
               qa_room(5, 'صالة', 'living', [6.14, 5.55, 6.16, 4.8])]
LIVE_FIRST = [qa_room(1, 'حمام', 'bathroom', [0.3, 0.35, 3.0, 4.8]),
              qa_room(2, 'غرفة نوم 3', 'bedroom', [3.3, 0.35, 3.6, 4.8]),
              qa_room(3, 'صالة علوية ودرج', 'stair', [6.9, 0.35, 5.4, 4.8]),
              qa_room(4, 'غرفة نوم رئيسية', 'bedroom', [0.3, 5.15, 6.0, 5.2]),
              qa_room(5, 'غرفة نوم 2', 'bedroom', [6.3, 5.15, 6.0, 5.2])]
# The file (the QA generator): x, y, w, d in metres from each floor's corner, y up.
FILE_GROUND = {'مجلس': (0, 0, 6, 5), 'صالة': (6, 0, 6, 5), 'مطبخ': (0, 5, 4, 5), 'دورة مياه': (4, 5, 3, 5),
               'مدخل ودرج': (7, 5, 5, 5)}
FILE_FIRST = {'غرفة نوم رئيسية': (0, 0, 6, 5), 'غرفة نوم 2': (6, 0, 6, 5), 'حمام': (0, 5, 4, 5),
              'غرفة نوم 3': (4, 5, 3, 5), 'صالة علوية ودرج': (7, 5, 5, 5)}


class FileGeometry(unittest.TestCase):
    """Live QA 2026-11-30 (N-2): «من ملف DXF نفسه» read «حمام» 3 × 4.8 m where the
    file draws 4 × 5 m. Room sizes and places now come from the DXF's own outlines."""

    @classmethod
    def setUpClass(cls):
        cls.data = QA_VILLA.read_bytes()
        cls.parts = [X.inspect(cls.data, 2), X.inspect(cls.data, 3)]

    def expected(self, part, rooms):
        """The file's rooms in the read's frame: x from the image's left, z from its top."""
        ix0, _, _, iy1 = part['cad_view']['image']
        origin = part['cad_view']['rect'][0]
        return {name: [round(origin + x - ix0, 3), round(iy1 - (y + d), 3), w, d] for name, (x, y, w, d) in rooms.items()}

    def read(self, replies, budget=4, parts=None):
        import acs_understand as UND
        case = fixture('a_cad_ground')
        requirements = [dict(r, expected=2) if r['metric'] == 'level_count' else r for r in case['requirements']]
        sent = []

        def provider(*args, **kwargs):
            consume()
            sent.append(kwargs)
            return json.dumps(replies[min(len(sent), len(replies)) - 1], ensure_ascii=False)
        source = {'mode': 'preserve', 'scale': {'kind': 'file'}, 'north': 'up', 'cad': {'s' * 64: b64(self.data)},
                  'floors': [{'image': b64(p['png']), 'media_type': 'image/png', 'level': i, 'dxf': 's' * 64,
                              'view': p['cad_view'], 'page': i + 2}
                             for i, p in enumerate(parts or self.parts[:len(replies)])]}
        with patch.object(UND, 'call_llm', side_effect=provider):
            out = SRC.candidate(case['brief'], requirements, 'A', budget, source)
        return out['building'], sent

    def test_the_files_rooms_are_its_closed_outlines_in_metres(self):
        for part, rooms in zip(self.parts, (FILE_GROUND, FILE_FIRST)):
            found = X.view_rooms(self.data, part['cad_view'])
            self.assertEqual(found['unit'], 'm')
            self.assertEqual({r['name']: r['rect'] for r in found['rooms']}, self.expected(part, rooms))
            ix0, iy0, ix1, iy1 = part['cad_view']['image']
            self.assertEqual(found['frame'], [round(ix1 - ix0, 3), round(iy1 - iy0, 3)])
        sizes = {r['name']: r['rect'][2:] for r in X.view_rooms(self.data, self.parts[1]['cad_view'])['rooms']}
        self.assertEqual(sizes['حمام'], [4.0, 5.0])
        self.assertEqual(sizes['غرفة نوم 3'], [3.0, 5.0])
        self.assertNotIn('الدور الأول', sizes, 'a title under the floor is not a room')

    def test_a_read_takes_the_files_sizes_not_its_estimate(self):
        building, sent = self.read([qa_read(LIVE_GROUND), qa_read(LIVE_FIRST)])
        self.assertEqual(len(sent), 2, 'one paid call per floor; the snapped read passes the geometry check')
        got = {t: {r['name']: r['rect'] for r in f['rooms']} for t, f in building['floors'].items()}
        self.assertEqual(got['ground'], self.expected(self.parts[0], FILE_GROUND))
        self.assertEqual(got['floor_1'], self.expected(self.parts[1], FILE_FIRST))
        self.assertEqual(got['floor_1']['حمام'][2:], [4.0, 5.0])          # read 3 × 4.8
        self.assertEqual(got['floor_1']['غرفة نوم 3'][2:], [3.0, 5.0])     # read 3.6 × 4.8
        self.assertEqual(got['ground']['مجلس'][2:], [6.0, 5.0])            # read 5.84 × 4.8
        ix0, iy0, ix1, iy1 = self.parts[0]['cad_view']['image']
        self.assertEqual(building['site'], {'w': round(ix1 - ix0, 3), 'd': round(iy1 - iy0, 3)})
        door = next(r for r in building['floors']['ground']['rooms'] if r['name'] == 'مجلس')['doors'][0]
        # A4-6: the file draws this door (a line 2.5–3.4 m along the wall), so the door is the file's.
        self.assertEqual((door['edge'], door['offset'], door['width']), ('N', 2.95, 0.9), 'the door the file draws')
        notes = building['meta']['assumptions']
        for floor in ('الدور الأرضي', 'الدور الأول'):
            self.assertIn(floor + ': أبعاد الغرف ومواضعها مأخوذة من حدودها المرسومة في ملف DXF نفسه (وحدة الرسم المتر)، '
                          'لا من تقدير الصورة (5 من 5).', notes)
        self.assertFalse([n for n in notes if 'لم نجد' in n or 'لم ترد' in n])
        # The read is given the rectangles as data, in the user turn; the rule alone is in the system prompt.
        words, system = sent[1]['content'][1]['text'], sent[1]['system_override']
        bathroom = [float(v) for v in self.expected(self.parts[1], FILE_FIRST)['حمام']]
        self.assertIn('{"name":"حمام","rect":%s}' % json.dumps(bathroom).replace(' ', ''), words)
        self.assertIn(SRC.FILE_ROOMS_RULE, system)
        self.assertNotIn('حمام', system)

    def test_doors_and_windows_are_the_files_own_symbols_on_every_floor(self):
        """Live QA 2026-11-30 (A4-6): the ground floor came back with no door and the first
        floor with four doors and four windows (6 «باب غير ظاهر في ملفك»), although the file
        draws one door line on each floor and no window. Each floor takes the doors its part of
        the file draws, on both rooms of the wall they are in, and no window the file does not draw."""
        guessed = [dict(r, doors=[{'edge': 'S', 'offset': 1.5, 'width': 0.9}],
                        windows=[{'edge': 'N', 'offset': 1.5, 'width': 1.2}]) for r in LIVE_FIRST[:4]]
        building, sent = self.read([qa_read([dict(r, doors=[]) for r in LIVE_GROUND]), qa_read(guessed + LIVE_FIRST[4:])])
        self.assertEqual(len(sent), 2)
        doors = {t: {r['name']: [(d['edge'], d['offset'], d['width']) for d in r['doors']] for r in f['rooms']}
                 for t, f in building['floors'].items()}
        self.assertEqual({k: v for k, v in doors['ground'].items() if v},
                         {'مجلس': [('N', 2.95, 0.9)], 'مطبخ': [('S', 2.95, 0.9)]}, 'the one door the ground floor draws')
        self.assertEqual({k: v for k, v in doors['floor_1'].items() if v},
                         {'غرفة نوم رئيسية': [('N', 2.95, 0.9)], 'حمام': [('S', 2.95, 0.9)]},
                         'the one door the first floor draws, not four guessed ones')
        self.assertEqual([w for f in building['floors'].values() for r in f['rooms'] for w in r['windows']], [],
                         'the file draws no window')
        notes = building['meta']['assumptions']
        for floor in ('الدور الأرضي', 'الدور الأول'):
            self.assertIn(floor + ': الأبواب مأخوذة من رموزها المرسومة في ملف DXF نفسه، لا من الصورة (1 في هذا الجزء).', notes)
            self.assertIn(floor + ': النوافذ: لا يرسم ملف DXF رموزًا لها، فلم تُؤخذ من الصورة؛ أضفها بالتعديل إن كانت '
                                  'في مخططك.', notes)
        cad = X.view_rooms(self.data, self.parts[0]['cad_view'])
        self.assertEqual((cad['drawn'], len(cad['openings']['doors']), cad['openings']['windows']),
                         ({'doors': True, 'windows': False}, 1, []))

    def test_a_file_that_draws_no_doors_keeps_the_doors_read_at_their_share_of_the_wall(self):
        cad = X.view_rooms(self.data, self.parts[0]['cad_view'])
        cad = dict(cad, drawn={'doors': False, 'windows': False}, openings={'doors': [], 'windows': []})
        building = qa_read([dict(r) for r in LIVE_GROUND])
        SRC.snap_to_file(building, cad)
        door = next(r for r in building['floors']['ground']['rooms'] if r['name'] == 'مجلس')['doors'][0]
        self.assertEqual((door['edge'], door['offset']), ('N', round(2.9 * 6 / 5.84, 3)), 'the door keeps its share of the wall')
        self.assertFalse([n for n in building['meta']['assumptions'] if 'رموزها' in n])

    def test_rooms_the_file_and_the_read_do_not_share_are_said(self):
        rooms = [r for r in LIVE_FIRST if r['name'] != 'غرفة نوم 2'] + [
            qa_room(6, 'مخزن', 'storage', [6.5, 6.0, 2.0, 2.0])]
        building, _ = self.read([qa_read(rooms)], budget=2, parts=self.parts[1:])
        got = {r['name']: r['rect'] for r in building['floors']['ground']['rooms']}
        file = self.expected(self.parts[1], FILE_FIRST)
        self.assertEqual({k: got[k] for k in got if k != 'مخزن'}, {k: file[k] for k in file if k != 'غرفة نوم 2'})
        # Its estimate, moved into the file's frame as the named rooms moved (the median shift).
        centre = lambda r: (r[0] + r[2] / 2, r[1] + r[3] / 2)
        shifts = [(centre(file[r['name']])[0] - centre(r['rect'])[0], centre(file[r['name']])[1] - centre(r['rect'])[1])
                  for r in rooms if r['name'] in file]
        dx, dz = (sorted(s[k] for s in shifts)[len(shifts) // 2] for k in (0, 1))
        self.assertEqual(got['مخزن'], [round(6.5 + dx, 3), round(6.0 + dz, 3), 2.0, 2.0])
        notes = building['meta']['assumptions']
        self.assertIn('لم نجد في ملف DXF حدودًا مغلقة تطابق: «مخزن»؛ أبعادها مقدّرة من صورة الرسم، فراجعها مقابل ملفك.', notes)
        self.assertIn('في ملف DXF غرف بحدود مغلقة لم ترد في القراءة: «غرفة نوم 2» (6 × 5 م)؛ أضفها بالتعديل إن كانت في مخططك.', notes)

    def test_a_room_read_under_another_name_takes_the_outline_at_its_place(self):
        rooms = [dict(r, name='غرفة الضيوف') if r['name'] == 'مجلس' else r for r in LIVE_GROUND]
        building, _ = self.read([qa_read(rooms)], budget=2)
        got = {r['name']: r['rect'] for r in building['floors']['ground']['rooms']}
        self.assertEqual(got['غرفة الضيوف'], self.expected(self.parts[0], FILE_GROUND)['مجلس'])

    def test_a_read_that_cannot_lie_on_the_files_rooms_keeps_its_estimate_and_says_so(self):
        cad = X.view_rooms(self.data, self.parts[0]['cad_view'])
        building = qa_read([qa_room(1, 'مجلس', 'majlis', [0.3, 5.55, 5.84, 4.8]),
                            qa_room(2, 'خزانة', 'storage', [2.0, 7.0, 1.0, 1.0])])
        SRC.snap_to_file(building, cad)
        self.assertEqual([r['rect'] for r in building['floors']['ground']['rooms']], [[0.3, 5.55, 5.84, 4.8], [2.0, 7.0, 1.0, 1.0]])
        self.assertEqual(building['site'], {'w': 14.26, 'd': 13.18})
        self.assertTrue(any(n.startswith('تعذّر أخذ أبعاد هذا الدور من ملف DXF: حدود «مجلس»') for n in building['meta']['assumptions']))

    def test_a_file_without_closed_outlines_says_the_sizes_are_estimates(self):
        doc = ezdxf.new('R2018', setup=True, units=6)       # one sloping wall: no rectangle to take
        doc.modelspace().add_lwpolyline([(0, 0), (12, 0), (12, 10), (3, 10)], close=True)
        doc.modelspace().add_text('مجلس', height=0.4).set_placement((6, 5))
        data = text(doc)
        cad = X.view_rooms(data, X.inspect(data)['cad_view'])
        self.assertEqual(cad['rooms'], [])
        building = SRC.snap_to_file(qa_read([qa_room(1, 'مجلس', 'majlis', [0.3, 5.55, 5.84, 4.8])]), cad)
        self.assertEqual(building['floors']['ground']['rooms'][0]['rect'], [0.3, 5.55, 5.84, 4.8])
        self.assertIn('لم نجد في ملف DXF حدودًا مغلقة حول أسماء الغرف؛ أبعاد الغرف مقدّرة من صورة الرسم بمقياس الملف، '
                      'فراجعها مقابل ملفك.', building['meta']['assumptions'])

    def test_walls_drawn_as_lines_with_door_openings_enclose_rooms(self):
        doc = ezdxf.new('R2018', setup=True, units=4)            # millimetres
        msp = doc.modelspace()
        doc.layers.add('WALLS')
        doc.layers.add('FURNITURE')
        for a, b in (((0, 0), (10000, 0)), ((10000, 0), (10000, 8000)), ((10000, 8000), (0, 8000)), ((0, 8000), (0, 0)),
                     ((4000, 0), (4000, 1000)), ((4000, 1900), (4000, 8000)),       # a door opening at 1.0-1.9 m
                     ((0, 5000), (2500, 5000)), ((3400, 5000), (4000, 5000))):
            msp.add_line(a, b, dxfattribs={'layer': 'WALLS'})
        msp.add_lwpolyline([(500, 500), (2500, 500), (2500, 2500), (500, 2500)], close=True,
                           dxfattribs={'layer': 'FURNITURE'})                       # a bed around the label
        for name, at in (('غرفة نوم', (600, 1500)), ('مطبخ', (1000, 6000)), ('صالة', (6000, 4000)), ('20.00 م²', (6000, 3500))):
            msp.add_text(name, height=250).set_placement(at)
        data = text(doc)
        view = X.inspect(data)['cad_view']
        found = {r['name']: r['rect'][2:] for r in X.view_rooms(data, view)['rooms']}
        self.assertEqual(found, {'غرفة نوم': [4.0, 5.0], 'مطبخ': [4.0, 3.0], 'صالة': [6.0, 8.0]})

    def test_a_floor_outline_divided_by_lines_is_not_one_room(self):
        data = text(villa(names=('مجلس الرجال',)))
        found = X.view_rooms(data, X.inspect(data)['cad_view'])['rooms']
        self.assertEqual([(r['name'], r['rect'][2:]) for r in found], [('مجلس الرجال', [10.0, 16.0])])


DESIGNER = HERE / 'fixtures' / 'designer'


def exported_set(name):
    """ACS's own DXF of every level of a fixture building (one sheet per level, side by side)."""
    from acs_plan_projection import to_dxf_set
    from acs_plan_review import Revision, canonical
    building = json.loads((DESIGNER / name).read_text(encoding='utf-8'))
    revision = Revision(id='r1', number=1, parent_id=None, model_json=canonical(building), requirements_json='[]',
                        brief='x', note='', locked_rooms=(), created_at='2026-12-02T00:00:00Z')
    return building, to_dxf_set(revision)['dxf_text'].encode('utf-8')


def walled_room(top, glazing=(), door=None, notes=()):
    """A room 5.8 x 4.8 m (inner faces) drawn as wall lines in metres; ``top`` the
    drawn stretches of its north wall (both faces), ``glazing`` a window's lines on
    A-GLAZ as ACS draws them (both wall faces and a double line on the axis), ``door``
    a leaf and swing on A-DOOR, and an area boundary on the wall's axis line."""
    doc = ezdxf.new('R2018', setup=True, units=6)
    msp = doc.modelspace()
    for layer in ('A-WALL', 'A-GLAZ', 'A-DOOR', 'A-AREA-BNDY'):
        doc.layers.add(layer)
    wall = {'layer': 'A-WALL'}
    for a, b in (((0, 0), (5.8, 0)), ((0, -0.2), (5.8, -0.2)), ((0, 0), (0, 4.8)), ((-0.2, -0.2), (-0.2, 5.0)),
                 ((5.8, 0), (5.8, 4.8)), ((6.0, -0.2), (6.0, 5.0))):
        msp.add_line(a, b, dxfattribs=wall)
    for x0, x1 in top:
        msp.add_line((x0, 4.8), (x1, 4.8), dxfattribs=wall)
        msp.add_line((x0, 5.0), (x1, 5.0), dxfattribs=wall)
    msp.add_line((-0.1, 4.9), (5.9, 4.9), dxfattribs={'layer': 'A-AREA-BNDY'})
    for x0, x1 in glazing:
        for y in (4.8, 5.0, 4.865, 4.935):
            msp.add_line((x0, y), (x1, y), dxfattribs={'layer': 'A-GLAZ'})
    if door:
        hinge, width = door
        msp.add_line((hinge, 4.8), (hinge, 4.8 - width), dxfattribs={'layer': 'A-DOOR'})
        msp.add_arc((hinge, 4.8), width, 270, 360, dxfattribs={'layer': 'A-DOOR'})
    for words, at in notes or (('الاستقبال', (2.9, 2.4)),):
        msp.add_text(words, height=0.3).set_placement(at)
    data = text(doc)
    return X.view_rooms(data, X.inspect(data)['cad_view'])


class ReimportedSheets(unittest.TestCase):
    """Review 27: ACS's own DXF of a four-level warehouse came back as one part, a
    room named by the level written in it («منسوب +1.20 م»), each window as four
    windows, and a room with a door and a window on one side grown to the axis line."""

    def test_every_level_of_an_exported_set_is_its_own_part(self):
        building, data = exported_set('villa_pilot.building')
        whole = X.inspect(data, 1)
        levels = len(building['levels'])
        self.assertEqual(whole['page_count'], 1 + levels, 'the whole drawing and one part per level')
        self.assertEqual([v['label'] for v in whole['views']][1:],
                         ['الجزء %d من %d' % (n, levels) for n in range(1, levels + 1)])
        names = {}
        for page in range(2, levels + 2):
            names[page] = {r['name'] for r in X.view_rooms(data, X.inspect(data, page)['cad_view'])['rooms']}
        self.assertIn('مجلس الرجال', names[2])
        self.assertIn('غرفة النوم الرئيسية', names[3])
        self.assertIn('غرفة متعددة الاستخدام', names[4])
        self.assertNotIn('غرفة النوم الرئيسية', names[2], 'a part holds its own level only')
        self.assertNotIn('مجلس الرجال', names[3])

    def test_a_level_written_in_a_room_is_not_its_name(self):
        for words in ('منسوب +1.20 م', 'المنسوب ±0.00', 'FFL +0.15', 'EL. 3.20', 'منسوب ١٫٢٠'):
            self.assertTrue(X.level_note(words), words)
        for words in ('منطقة الاستلام والشحن', 'مستودع تبريد', 'Level 2 Lobby', 'Elevator 1.20', 'مستوى الأرض'):
            self.assertFalse(X.level_note(words), words)
        found = walled_room([(0, 5.8)], notes=(('منطقة الاستلام والشحن', (1.0, 2.0)), ('منسوب +1.20 م', (1.0, 3.0))))
        self.assertEqual([(r['name'], r['rect'][2:]) for r in found['rooms']], [('منطقة الاستلام والشحن', [5.8, 4.8])])
        self.assertNotIn('منسوب +1.20 م', found['names'])
        alone = walled_room([(0, 5.8)], notes=(('منسوب +1.20 م', (1.0, 3.0)),))
        self.assertEqual(alone['rooms'], [], 'a room the file names only by its level is not named by it')

    def test_a_windows_parallel_lines_are_one_window(self):
        found = walled_room([(0, 0.5), (1.7, 5.8)], glazing=[(0.5, 1.7)])
        self.assertEqual([w[2:] for w in found['openings']['windows']], [[1.2, 0.2]], 'one window, the wall thick')
        self.assertEqual([r['rect'][2:] for r in found['rooms']], [[5.8, 4.8]])

    def test_a_door_and_a_window_on_one_side_keep_the_room_to_its_wall(self):
        # Drawn wall 3.4 of 5.8 m (under 60 %): the window's own lines close the side.
        found = walled_room([(0, 0.5), (1.7, 3.0), (4.2, 5.8)], glazing=[(0.5, 1.7)], door=(3.0, 1.2))
        self.assertEqual([(r['name'], r['rect'][2:]) for r in found['rooms']], [('الاستقبال', [5.8, 4.8])],
                         'not 4.9 m to the area line on the wall axis')
        self.assertEqual(len(found['openings']['doors']), 1)
        self.assertEqual(len(found['openings']['windows']), 1)


class Preview(unittest.TestCase):
    """Live QA 2026-11-30 (N-3): the preview drew «الدور الأرضي» as «يضرألا رودلا»."""

    def test_arabic_is_drawn_joined_and_right_to_left(self):
        import acs_drawing_text as T
        from ezdxf.addons.drawing.unified_text_renderer import UnifiedTextRenderer
        drawn, original = [], UnifiedTextRenderer.get_text_glyph_paths

        def spy(self, text, font_face, cap_height=1.0):
            drawn.append((text, font_face.filename))
            return original(self, text, font_face, cap_height)
        with patch.object(UnifiedTextRenderer, 'get_text_glyph_paths', spy):
            X.inspect(QA_VILLA.read_bytes(), 2)
        arabic = [(t, f) for t, f in drawn if T.has_arabic(t)]
        self.assertTrue(arabic)
        for value, font in arabic:
            self.assertEqual(T.problems(value), [], value)            # reads right when drawn left to right
            self.assertEqual(font, 'DejaVuSans.ttf')                  # a font with the joined forms
        words = {T.as_read(run) for value, _ in arabic for run in T.runs(value)}
        self.assertTrue({'الدور', 'الأرضي', 'مجلس', 'دورة', 'مياه'} <= words, words)
        self.assertIn(('12.00', drawn[[t for t, _ in drawn].index('12.00')][1]), drawn, 'other text is drawn as before')


    def test_a_preview_saved_before_the_arabic_was_shaped_is_drawn_again_when_served(self):
        """Live QA 2026-11-30 (A4-5): DXF previews saved before #270 kept «لوألا رودلا» and
        «مامح» in «الأصل من ملفك». A part saved now is stamped with its lettering; one without
        the stamp is drawn again from its stored file when served, kept for the next view, and
        nothing stored is written."""
        data = QA_VILLA.read_bytes()
        fresh = SRC.validate_upload({'action': 'upload', 'source_id': SOURCE, 'name': 'villa.dxf',
                                     'media_type': X.MEDIA, 'data_base64': b64(data), 'page': 2})
        self.assertEqual(fresh['row']['cad_view']['text'], X.PREVIEW_TEXT)
        self.assertFalse(X.stale_preview(fresh['row']), 'a preview drawn now is served as saved')
        old_view = {k: v for k, v in fresh['row']['cad_view'].items() if k != 'text'}
        old_row = dict(fresh['row'], cad_view=old_view, preview_sha256=SRC.sha(b'old preview'))
        self.assertTrue(X.stale_preview(old_row))
        self.assertFalse(X.stale_preview({'media_type': 'image/png', 'cad_view': None}), 'only DXF parts')
        reads, served = [], {'preview': b'old preview', 'original': data}

        def read_source(store, project_id, source_id, part='original'):
            reads.append(part)
            return old_row, served[part]
        SRC._REDRAWN.clear()
        with patch.object(SRC, 'read_source', read_source):
            first = SRC.preview_of(None, 'p', SOURCE)
            self.assertEqual(base64.b64decode(first['data_base64']), b'old preview', 'the saved one until drawn')
            redraw = first['redraw']
            self.assertEqual((redraw['action'], redraw['page'], base64.b64decode(redraw['data_base64'])),
                             ('redraw', 2, data), 'drawn again from the stored file, the same part')
            drawn = SRC.redraw_preview(redraw)
            self.assertEqual(drawn['media_type'], 'image/png')
            self.assertEqual(base64.b64decode(drawn['data_base64']), fresh['preview'],
                             'the same drawing as a part saved now: Arabic joined and right to left')
            SRC.remember_redrawn(redraw, drawn)
            reads.clear()
            again = SRC.preview_of(None, 'p', SOURCE)
            self.assertEqual(again, {'media_type': 'image/png', 'data_base64': drawn['data_base64']})
            self.assertEqual(reads, ['preview'], 'kept: the file is not read and drawn again')
            fresh_row = fresh['row']
            with patch.object(SRC, 'read_source', lambda *a, **k: (fresh_row, fresh['preview'])):
                self.assertNotIn('redraw', SRC.preview_of(None, 'p', SOURCE))
        self.assertIn('error', SRC.redraw_preview({'action': 'redraw', 'page': 9, 'data_base64': redraw['data_base64']}))
        self.assertIn('error', SRC.redraw_preview({'action': 'upload'}))
        for k in range(SRC.REDRAWN_KEEP + 3):
            SRC.remember_redrawn({'key': str(k)}, drawn)
        self.assertEqual(len(SRC._REDRAWN), SRC.REDRAWN_KEEP, 'a bounded keep')
        SRC._REDRAWN.clear()
        import acs_cpu_pool as CPU
        self.assertEqual(CPU.TARGETS['redraw_plan_preview'], ('acs_plan_sources', 'redraw_preview'))
        http = (ROOT / 'acs_workspace_http.py').read_text(encoding='utf-8')
        self.assertIn('await CPU.run("redraw_plan_preview", args=(redraw,))', http, 'drawn in the CPU pool, off the loop')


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
