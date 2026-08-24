#!/bin/bash
# GitHub の自分宛の通知（レビュー依頼 / メンション / 自分が関わる PR の動き）を macOS 通知で出す。
# launchd の dev.hir4ta.gh-notify が 15 分間隔で叩く。
#
# 初回セットアップ（新しい PC ではこの 2 行）:
#   ln -sfn "$PWD/scripts/gh-notify.plist" ~/Library/LaunchAgents/dev.hir4ta.gh-notify.plist
#   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/dev.hir4ta.gh-notify.plist

set -uo pipefail

GH=/opt/homebrew/bin/gh
JQ=/usr/bin/jq
STATE_DIR="$HOME/.local/state/gh-notify"
LAST_SEEN="$STATE_DIR/last-seen"
LOG="$STATE_DIR/log"
MAX_NOTIFY=${MAX_NOTIFY:-5}

# 通知したいリポジトリ。ここに無いものは無視する。
REPOS='macbee-planet/monopoly-source macbee-planet/dbt-onetag-project macbee-planet/monopoly-manifests'

mkdir -p "$STATE_DIR"
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)

# 初回は溜まっていた未読が一斉に鳴るので、基準時刻だけ置いて黙って終わる。
if [ ! -f "$LAST_SEEN" ]; then
  printf '%s\n' "$now" >"$LAST_SEEN"
  printf '%s\tinit\n' "$now" >>"$LOG"
  exit 0
fi

last=$(cat "$LAST_SEEN")

if ! json=$("$GH" api "/notifications?since=$last&per_page=50" 2>>"$LOG"); then
  printf '%s\tgh api failed\n' "$now" >>"$LOG"
  exit 0
fi

# 取得できた分の最大 updated_at まで基準を進める。フィルタで落とした通知も
# 「見た」扱いにするので、次回のレスポンスに残り続けない。
newest=$("$JQ" -r 'map(.updated_at) | max // empty' <<<"$json")
[ -n "$newest" ] && printf '%s\n' "$newest" >"$LAST_SEEN"

rows=$("$JQ" -r --arg last "$last" --arg repos "$REPOS" '
  ($repos | split(" ")) as $allow
  | ["author","mention","team_mention","review_requested","comment","assign"] as $reasons
  | [ .[]
      | select(.updated_at > $last)
      | select(.reason as $r | $reasons | index($r))
      | select(.repository.full_name as $n | $allow | index($n))
    ]
  | sort_by(.updated_at)
  | .[]
  | [ .reason,
      (.repository.full_name | split("/") | last),
      ((.subject.url // "")
        | sub("^https://api\\.github\\.com/repos/"; "https://github.com/")
        | sub("/pulls/"; "/pull/")),
      (.subject.title // "(no title)")
    ] | @tsv
' <<<"$json")

[ -z "$rows" ] && exit 0

notify() { # title subtitle body
  osascript - "$1" "$2" "$3" <<'OSA' >>"$LOG" 2>&1
on run argv
  display notification (item 3 of argv) with title (item 1 of argv) subtitle (item 2 of argv) sound name "Ping"
end run
OSA
}

i=0
total=0
while IFS=$'\t' read -r reason repo url title; do
  [ -z "$reason" ] && continue
  total=$((total + 1))
  printf '%s\t%s\t%s\t%s\t%s\n' "$now" "$reason" "$repo" "$url" "$title" >>"$LOG"

  [ "$i" -ge "$MAX_NOTIFY" ] && continue
  i=$((i + 1))

  case "$reason" in
    review_requested) label='レビュー依頼' ;;
    mention | team_mention) label='メンション' ;;
    author) label='自分の PR に動き' ;;
    comment) label='コメント' ;;
    assign) label='アサイン' ;;
    *) label="$reason" ;;
  esac

  notify "GitHub: $label" "$repo#${url##*/}" "$title"
done <<<"$rows"

# 上限を超えた分は件数だけ伝える。全件は $LOG に URL 付きで残っている。
if [ "$total" -gt "$MAX_NOTIFY" ]; then
  notify "GitHub" "他 $((total - MAX_NOTIFY)) 件" "github.com/notifications で確認"
fi
