import {buildStatedProgram as f} from '/home/user/wt/r1/public/app/core/brief-program.mjs';
for (const [t, w, d, l] of [['فيلا دورين على أرض عرضها 20 م وعمقها 30 م.', 20, 30, 2], ['فيلا دورين على أرض 20 × 30 م.', 20, 30, 2], ['فيلا لعائلة كبيرة.', 20, 30, 2], ['فيلا دورين وملحق علوي.', 20, 30, 2],
                            ['فيلا دورين، وبيت أخي ثلاثة أدوار.', 20, 30, 2]]) {
  const doubts = [];
  try { const out = f({brief: t, width: String(w), depth: String(d), levels: String(l)}, doubts); console.log(t, '| typed', w, d, l, '->', out.requirements.map(r => [r.metric, r.expected, r.source_id].join(' ')).join(' ; ') || 'NO ROW', '| doubts', doubts.map(x => x.slice(0, 90))); }
  catch (e) { console.log(t, 'THROWS', e.message); }
}
