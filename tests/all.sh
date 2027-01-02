#!/bin/sh
# All tests in Python, each in a process of its own and as many at a time as the computer has processors. With more, git gets so slow that the row gives up. How the row is drawn is left out: claude plugin test .
cd "$(dirname "$0")/.." || exit 1
out=$(mktemp -d)
PYTHON=${PYTHON:-python3}
export out PYTHON
for file in tests/test_*.py; do
  awk -v m="tests.$(basename "$file" .py)" '/^class /{split($2,c,"("); k=c[1]} /^    def test_/{split($2,d,"("); print m "." k "." d[1]}' "$file"
done >"$out/list"
xargs -P "$(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN)" -n 1 sh -c '"$PYTHON" -B -m unittest "$1" >"$out/$1" 2>&1 || echo "$1" >>"$out/failed"' sh <"$out/list"
if [ -e "$out/failed" ]; then
  while read -r name; do cat "$out/$name"; done <"$out/failed"
  echo "FAILED: $(wc -l <"$out/failed") of $(wc -l <"$out/list")"
  rm -r "$out"
  exit 1
fi
echo "all $(wc -l <"$out/list" | tr -d ' ') tests passed"
rm -r "$out"
