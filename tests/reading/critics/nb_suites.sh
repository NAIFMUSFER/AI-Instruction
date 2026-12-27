cd /home/user/wt/r1
: > /home/user/wt/fx-out/r1/critics/suites.out
while read f; do
  s=$(date +%s)
  env -u ANTHROPIC_BASE_URL ACS_ENV=test TMPDIR=/home/user/wt/tmp PYTHONPATH=.:tests/remediation PYTHONDONTWRITEBYTECODE=1 timeout 150 python3 -W ignore /home/user/wt/fx-out/r1/critics/nb_run.py $f < /dev/null > /home/user/wt/tmp/nb_last.txt 2>&1
  c=$?
  echo "$c $(( $(date +%s) - s ))s $f" >> /home/user/wt/fx-out/r1/critics/suites.out
  if [ $c -ne 0 ]; then { echo "##### $f ($c)"; grep -E "^(FAIL|ERROR|AssertionError|.*Error:|  File \"tests)|FAIL|not ok" /home/user/wt/tmp/nb_last.txt | head -40; } >> /home/user/wt/fx-out/r1/critics/suites.fail; fi
done < /home/user/wt/tmp/cand.txt
echo DONE >> /home/user/wt/fx-out/r1/critics/suites.out
