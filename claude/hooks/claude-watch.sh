#!/bin/sh
# claude-watch measuring hook.
# Forwards the hook payload to a locally running claude-watch. Exits 0 no matter
# what: if nothing is listening, curl gives up in a fraction of a second and the
# session continues untouched.
curl -sS -o /dev/null \
  --connect-timeout 0.2 --max-time 1 \
  -X POST -H 'Content-Type: application/json' --data-binary @- \
  "http://127.0.0.1:${CLAUDE_WATCH_PORT:-47811}/hook" 2>/dev/null
exit 0
