#!/usr/bin/env bash
# Bash 実行前に --no-verify / --no-gpg-sign をブロックする PreToolUse フック。
# 既存ルール (~/.claude/rules/git-commit.md「hook をスキップしない」) を物理的に強制する。
# main/force push のガードは各 repo 側の hook (例: monopoly-source の pre-git-safety.sh) が持つ。
#
# 入出力仕様: https://code.claude.com/docs/en/hooks
# - stdin: tool_use の JSON
# - exit 2: ブロック (stderr がユーザーに表示される)
# - exit 0: 通過

set -euo pipefail

INPUT="$(cat)"
COMMAND="$(jq -r '.tool_input.command // ""' <<<"$INPUT")"

# --no-verify / --no-gpg-sign を禁止 (git-commit.md: 「--no-verify で hook をスキップしない」)
if [[ "$COMMAND" =~ (^|[[:space:]])--no-verify($|[[:space:]]) ]] \
  || [[ "$COMMAND" =~ (^|[[:space:]])--no-gpg-sign($|[[:space:]]) ]]; then
  cat >&2 <<EOF
ブロックしました: --no-verify / --no-gpg-sign は禁止です。
理由: ~/.claude/rules/git-commit.md
回避: hook が落ちる根本原因を直してから再実行してください。
EOF
  exit 2
fi

exit 0
