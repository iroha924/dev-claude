#!/bin/sh
# claude-watch measuring hook.
# Forwards the hook payload to a locally running claude-watch. Exits 0 no matter
# what: if nothing is listening, curl gives up in a fraction of a second and the
# session continues untouched.
#
# The token proves the post came from this script. Without it any web page the
# user opens can reach the same port, and what it posts is shown on screen and
# fed to the audit.
TOKEN=$(cat "${HOME}/.claude-watch/token" 2>/dev/null)
curl -sS -o /dev/null \
  --connect-timeout 0.2 --max-time 1 \
  -X POST -H 'Content-Type: application/json' \
  -H "X-Claude-Watch-Token: ${TOKEN}" --data-binary @- \
  "http://127.0.0.1:${CLAUDE_WATCH_PORT:-47811}/hook" 2>/dev/null
exit 0
