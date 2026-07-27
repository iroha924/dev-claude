#!/usr/bin/env bash
# Bash 実行前の安全フック (PreToolUse)。
# 1. git の --no-verify / --no-gpg-sign をブロック
#    (~/.claude/rules/git-commit.md「hook をスキップしない」を物理的に強制)
# 2. git push の force 系フラグを位置非依存で検出して確認 (ask) に落とす
#    (settings.json の ask は前方一致のため引数順で素通りする穴を塞ぐ)
# main への push ガードは各 repo 側の hook (例: monopoly-source の pre-git-safety.sh) が持つ。
#
# 入出力仕様: https://code.claude.com/docs/en/hooks
# - stdin: tool_use の JSON
# - exit 2: ブロック (stderr がユーザーに表示される)
# - exit 0 + permissionDecision JSON: 判定の上書き (ask 等)
# - exit 0: 通過
#
# 注: jq 不在などでこのスクリプト自体が失敗した場合は非ブロッキングエラー扱いで
# コマンドは通る (フェイルオープン)。安全网は settings.json の deny/ask 側にもあるため意図的。

set -euo pipefail

INPUT="$(cat)"
COMMAND="$(jq -r '.tool_input.command // ""' <<<"$INPUT")"

# git コマンドを含むか (先頭または ; & | の後に git)
is_git_command() {
  [[ "$COMMAND" =~ (^|[\;\&\|[:space:]])git[[:space:]] ]]
}

# 1. git の --no-verify / --no-gpg-sign を禁止
if is_git_command \
  && { [[ "$COMMAND" =~ (^|[[:space:]])--no-verify($|[[:space:]]) ]] \
    || [[ "$COMMAND" =~ (^|[[:space:]])--no-gpg-sign($|[[:space:]]) ]]; }; then
  cat >&2 <<EOF
ブロックしました: git の --no-verify / --no-gpg-sign は禁止です。
理由: ~/.claude/rules/git-commit.md
回避: hook が落ちる根本原因を直してから再実行してください。
EOF
  exit 2
fi

# 2. git push の force 系フラグは引数の位置に関係なく確認に落とす
if [[ "$COMMAND" =~ (^|[\;\&\|[:space:]])git[[:space:]]+push([[:space:]]|$) ]] \
  && [[ "$COMMAND" =~ (^|[[:space:]])(-f|--force|--force-with-lease(=[^[:space:]]*)?)($|[[:space:]]) ]]; then
  jq -n '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "ask",
      permissionDecisionReason: "force push を検出しました。対象ブランチと影響を確認してください。"
    }
  }'
  exit 0
fi

exit 0
