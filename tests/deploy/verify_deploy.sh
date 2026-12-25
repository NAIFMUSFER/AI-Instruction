#!/usr/bin/env sh
# ==============================================================================
# verify_deploy.sh — تحقّق النشر الحتمي.
#
#   sh tests/deploy/verify_deploy.sh
#
# لا يفترض أن ملفّاً منشور لمجرّد وجوده في المستودع. يحسب إغلاق استيراد الخادوم
# من مدخله الحقيقي ويقارنه بما ينسخه Dockerfile، ويتحقّق أن كل كتلة متصفّح
# مولَّدة داخل ما ينشره Netlify (القشرة + وحدات public/app/ بعد F-09)، ويمنع
# تسرّب مسار الصندوق الرملي أو أي سرّ. الخروج غير الصفري يعني أن النشر سيسقط
# شيئاً لازماً.
#
# لا `set -e`: سقوط مولّد لا يُخفي نتائج التحقّق، ويكون الخروج غير صفريّ إن سقط
# أيّ من الاثنين. tools/regenerate_blocks.py يشغّل كل مولّد ويقارن ملفّه.
# ==============================================================================
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$ROOT" || exit 2

RC=0

printf '\n=== 0 · every generated browser block is what its script writes ===\n'
python3 tools/regenerate_blocks.py || RC=1

printf '\n=== 1 · deployment content verification ===\n'
python3 "$HERE/verify_deploy.py" || RC=1

exit "$RC"
