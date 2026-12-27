// the quick path's confirmed table: he types 4 bedrooms in the table where the words say 3; what source does the row carry?
import * as BP from '/home/user/wt/r1/public/app/core/brief-program.mjs';
const brief = 'فيلا دورين على أرض 20 × 30 م، فيها 3 غرف نوم وصالة.';
const a = BP.analyzeBrief(brief);
console.log(a.candidates.map(c => [c.metric, c.expected, c.source, c.source_id].join(' ')));
