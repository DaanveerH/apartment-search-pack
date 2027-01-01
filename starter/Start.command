#!/bin/sh
# Double-click on a Mac, or run ./starter/Start.command. Close the window to stop.
cd "$(dirname "$0")/.." || exit 1
for py in python3 python3.15 python3.14 python3.13 python3.12 python3.11; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    exec "$py" starter/start.py "$@"
  fi
done
echo "This needs Python 3.11 or newer, from https://www.python.org/downloads/"
echo "Nothing was installed or changed."
exit 1
