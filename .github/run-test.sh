#!/bin/bash
# run-test.sh <name> <command...>: most tests end with 0 when a check fails, so their output is read as well.
log=/tmp/ci/$1.log; shift
mkdir -p /tmp/ci
# to a file, not through a pipe: a program that a test leaves running would hold the pipe open
"$@" >"$log" 2>&1; code=$?
cat "$log"
if [ $code != 0 ] || grep -qE '^FAIL |fail: [1-9]|pass: 0 |^Traceback' "$log"; then
  echo "::error::$(basename "$log" .log) failed (exit code $code)"; exit 1
fi
