#!/bin/zsh
set -eu
root="${0:A:h}/factory"
url=http://127.0.0.1:8765
label=local.portable-avf.video-factory
export PATH="/usr/bin:/bin:$PATH"
if ! curl -fsS "$url/api/jobs" >/dev/null 2>&1; then
  # launchd owns the server so closing Terminal or Codex won't end an active job.
  if launchctl list "$label" >/dev/null 2>&1; then
    launchctl remove "$label"
  fi
  launchctl submit -l "$label" -o "$root/server.log" -e "$root/server.log" -- \
    /usr/bin/env "PATH=$PATH" "${AVF_PYTHON:-${0:A:h:h}/.venv/bin/python}" -u "$root/server.py"
  for i in {1..40}; do
    curl -fsS "$url/api/jobs" >/dev/null 2>&1 && break
    sleep .25
  done
fi
curl -fsS "$url/api/jobs" >/dev/null || { cat "$root/server.log"; exit 1; }
open "$url"
