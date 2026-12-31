#!/bin/sh
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
# Prefer a current interpreter, including Homebrew's versioned installations.
for candidate in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys, tkinter; sys.exit(sys.version_info < (3,10))' >/dev/null 2>&1; then
        exec "$candidate" start_clipforge.py "$@"
    fi
done
printf '%s\n' "Python 3.10+ with Tkinter is required. See docs/quick-start.md."
exit 1
