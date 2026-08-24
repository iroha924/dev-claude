#!/bin/bash
# 自分が絡んでいる open PR の「状態」を見る。gh-notify.sh（イベント通知）と対になる。
#   watch : 前回からの状態変化だけを macOS 通知する。launchd の dev.hir4ta.gh-pr-watch が 15 分間隔で叩く
#   todo  : いま未解決のものを分類して表示する（人が叩く。通知を見落とした分の回収用）
#
# コメント・メンション・レビュー依頼の「発生」は gh-notify.sh が拾う。こちらは通知として
# 流れてこない状態 — CI 失敗、コンフリクト、Approve、未解決スレッド — を担当する。

set -uo pipefail

GH=${GH:-/opt/homebrew/bin/gh}
JQ=/usr/bin/jq
ME=iroha924
ORG=macbee-planet
STATE_DIR="$HOME/.local/state/gh-notify"
SNAPSHOT="$STATE_DIR/pr-snapshot"
LOG="$STATE_DIR/log"

mkdir -p "$STATE_DIR"
mode=${1:-todo}
now=$(date -u +%Y-%m-%dT%H:%M:%SZ)

read -r -d '' QUERY <<GRAPHQL
query {
  search(query: "is:pr is:open involves:@me org:$ORG", type: ISSUE, first: 100) {
    issueCount
    nodes { ... on PullRequest {
      number url title isDraft
      repository { name }
      author { login }
      reviewDecision
      mergeable
      reviewRequests(first: 30) { nodes { requestedReviewer { ... on User { login } } } }
      reviewThreads(first: 100) { nodes { isResolved } }
      commits(last: 1) { nodes { commit { oid statusCheckRollup { state } } } }
      latestReviews(first: 30) { nodes { author { login } state } }
    }}
  }
}
GRAPHQL

if ! raw=$("$GH" api graphql -f query="$QUERY" 2>>"$LOG"); then
  printf '%s\tgh graphql failed\n' "$now" >>"$LOG"
  exit 1
fi

# search は 100 件で切れる。溢れたら黙って取りこぼすのでログに残す。
issue_count=$("$JQ" -r '.data.search.issueCount // 0' <<<"$raw")
got=$("$JQ" -r '.data.search.nodes | length' <<<"$raw")
if [ "$issue_count" -gt "$got" ]; then
  printf '%s\tPR %s 件のうち %s 件しか見ていない\n' "$now" "$issue_count" "$got" >>"$LOG"
fi

# 1 PR = 1 行。列: key mine requested ci decision myreview unresolved mergeable draft oid url title
rows=$("$JQ" -r --arg me "$ME" '
  .data.search.nodes[]
  | (.commits.nodes[0].commit) as $c
  | [ (.repository.name + "#" + (.number|tostring)),
      (if .author.login == $me then 1 else 0 end),
      (if ([.reviewRequests.nodes[].requestedReviewer.login] | index($me)) then 1 else 0 end),
      ($c.statusCheckRollup.state // "NONE"),
      (.reviewDecision // "NONE"),
      ((.latestReviews.nodes // []) | map(select(.author.login == $me)) | last | .state // "NONE"),
      (.reviewThreads.nodes | map(select(.isResolved == false)) | length),
      .mergeable,
      (if .isDraft then 1 else 0 end),
      ($c.oid[0:8]),
      .url,
      (.title | gsub("[\t\n]"; " "))
    ] | @tsv
' <<<"$raw")

case "$mode" in
watch)
  # 初回は基準を置くだけ。溜まっていた状態が一斉に鳴るのを避ける。
  if [ ! -f "$SNAPSHOT" ]; then
    printf '%s\n' "$rows" >"$SNAPSHOT"
    printf '%s\tpr-watch init (%s 件)\n' "$now" "$got" >>"$LOG"
    exit 0
  fi

  notify() { # subtitle body
    osascript - "$1" "$2" <<'OSA' >>"$LOG" 2>&1
on run argv
  display notification (item 2 of argv) with title "GitHub PR" subtitle (item 1 of argv) sound name "Ping"
end run
OSA
  }
  ev() { # key label title
    printf '%s\tpr-watch\t%s\t%s\t%s\n' "$now" "$1" "$2" "$3" >>"$LOG"
    notify "$1 $2" "$3"
  }

  while IFS=$'\t' read -r key mine req ci decision myreview unresolved mergeable draft oid url title; do
    [ -z "$key" ] && continue
    prev=$(grep -m1 "^$key	" "$SNAPSHOT")
    # 一覧に入ったばかりの PR は「発生」なので gh-notify.sh 側に任せる。
    [ -z "$prev" ] && continue
    IFS=$'\t' read -r _ _ _ p_ci p_decision p_myreview p_unresolved p_mergeable p_draft p_oid _ _ <<<"$prev"

    if [ "$mine" = 1 ]; then
      if [ "$ci" = FAILURE ] && [ "$p_ci" != FAILURE ] && [ "$draft" = 0 ]; then ev "$key" "CI が落ちた" "$title"; fi
      if [ "$mergeable" = CONFLICTING ] && [ "$p_mergeable" != CONFLICTING ] && [ "$draft" = 0 ]; then ev "$key" "コンフリクト" "$title"; fi
      if [ "$decision" = CHANGES_REQUESTED ] && [ "$p_decision" != CHANGES_REQUESTED ]; then ev "$key" "修正依頼が来た" "$title"; fi
      if [ "$decision" = APPROVED ] && [ "$p_decision" != APPROVED ]; then ev "$key" "Approve・マージできる" "$title"; fi
      if [ "$unresolved" -gt "$p_unresolved" ]; then ev "$key" "未解決コメント $unresolved 件" "$title"; fi
    else
      # 変更を要求したまま放置しない。修正が入ったら再レビューへ回す。
      if [ "$myreview" = CHANGES_REQUESTED ] && [ "$oid" != "$p_oid" ]; then ev "$key" "修正が入った・再レビュー" "$title"; fi
      if [ "$req" = 1 ] && [ "$draft" = 0 ] && [ "$p_draft" = 1 ]; then ev "$key" "draft 解除・レビュー可" "$title"; fi
      if [ "$myreview" != APPROVED ] && [ "$unresolved" -gt "$p_unresolved" ]; then ev "$key" "議論が動いた 未解決 $unresolved 件" "$title"; fi
    fi
  done <<<"$rows"

  printf '%s\n' "$rows" >"$SNAPSHOT"
  ;;

todo)
  sec() { # awk条件 ラベル
    local out
    out=$(awk -F'\t' "$1"' { printf "    %-26s %s\n", $1, substr($12, 1, 66) }' <<<"$rows")
    [ -n "$out" ] && printf '  [%s]\n%s\n' "$2" "$out"
  }

  printf '\n== 自分の PR ==\n'
  sec '$2==1 && $4=="FAILURE" && $9==0' 'CI 失敗'
  sec '$2==1 && $8=="CONFLICTING"' 'コンフリクト'
  sec '$2==1 && $5=="CHANGES_REQUESTED"' '修正依頼'
  sec '$2==1 && $7>0' '未解決あり'
  sec '$2==1 && $5=="APPROVED"' 'マージ待ち'
  sec '$2==1 && $5=="NONE" && $7==0 && $9==0' 'レビュー未着'
  sec '$2==1 && $9==1' 'draft'

  printf '\n== 他人の PR（自分が絡んでいる） ==\n'
  sec '$2==0 && $6=="NONE"' '未レビュー'
  sec '$2==0 && $6=="COMMENTED"' 'コメントのみ'
  sec '$2==0 && $6=="CHANGES_REQUESTED"' '修正待ち'
  sec '$2==0 && $6=="APPROVED" && $7>0' 'Approve・未解決'
  sec '$2==0 && $6=="APPROVED" && $7==0' 'Approve済み'

  printf '\n合計 %s 件\n' "$got"
  ;;

*)
  echo "usage: ${0##*/} [watch|todo]" >&2
  exit 2
  ;;
esac
