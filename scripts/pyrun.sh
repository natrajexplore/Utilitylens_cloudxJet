#!/bin/sh
# Portable Python launcher for hooks: project venv first, then python, then python3.
# Avoids the Windows "python3" Store stub, which exits non-zero WITHOUT running the
# script and would make a guard hook fail open.
DIR=$(cd "$(dirname "$0")/.." && pwd)
for PY in "$DIR/.venv/Scripts/python.exe" "$DIR/.venv/bin/python"; do
  [ -x "$PY" ] && exec "$PY" "$@"
done
if command -v python >/dev/null 2>&1 && python -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then
  exec python "$@"
fi
if command -v python3 >/dev/null 2>&1 && python3 -c "import sys" 2>/dev/null; then
  exec python3 "$@"
fi
echo "pyrun.sh: no working Python found; blocking to stay safe." >&2
exit 2
