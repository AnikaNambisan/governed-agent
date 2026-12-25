#!/usr/bin/env bash
# Mac and Linux:  bash run_demo.sh
cd "$(dirname "$0")" || exit 1
for python in python3 python3.14 python3.13 python3.12 python3.11 python3.10 \
  /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    exec "$python" scripts/run_demo.py "$@"
  fi
done
echo "Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/"
exit 1
