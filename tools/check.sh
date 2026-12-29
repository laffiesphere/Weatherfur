#!/bin/sh
# The checks that CI runs, for your own machine too:
#   tools/check.sh                      everything
#   tools/check.sh tests/test_fsi.py    only these tests (pytest's arguments)
set -eu
cd "$(dirname "$0")/.."

# A worktree has no .venv of its own: use the one in the main checkout.
main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
python=python
for dir in .venv "$main/.venv"; do
    if [ -x "$dir/bin/python" ]; then python=$dir/bin/python; break; fi
done

# One run at a time on this machine: parallel agents share its memory.
if command -v flock >/dev/null; then
    exec 9>"${TMPDIR:-/tmp}/weatherfur-check-$(id -u).lock"
    flock -n 9 || { echo "Another check is running; this one waits for it."; flock 9; }
fi

"$python" -m pytest -q -n 4 "$@"
# The bundled config.json and events.json, read the way the site reads them.
[ $# -gt 0 ] || "$python" -m app.cli check
