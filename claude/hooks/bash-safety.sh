#!/usr/bin/env bash
# Bash 実行前の安全フック (PreToolUse)。
# 1. git の --no-verify / --no-gpg-sign をブロック
#    (~/.claude/rules/git-commit.md「hook をスキップしない」を物理的に強制)
# 2. main/master への force push を位置非依存で検出して確認 (ask) に落とす
#    (settings.json の ask は前方一致のため引数順で素通りする穴を塞ぐ)
#    --force-with-lease は git-commit.md で許可されているため対象外。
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

# git サブコマンドを抽出する。パイプ・サブシェル・コマンド置換の中の git も拾う。
# 例: "foo && (git commit -m x)" -> "commit"
git_subcommands() {
  grep -oE '(^|[;&|(`]|\$\()[[:space:]]*git[[:space:]]+([a-z-]+)' <<<"$COMMAND" \
    | grep -oE '[a-z-]+$' || true
}

SUBCOMMANDS="$(git_subcommands)"

# フラグ判定用に、引用符で囲まれた文字列を取り除いたコマンドを用意する。
# コミットメッセージ内の --no-verify や --force を誤検知しないため。
# 例: git commit -m "docs: explain --no-verify" -> git commit -m
UNQUOTED="$(sed -E "s/\"[^\"]*\"//g; s/'[^']*'//g" <<<"$COMMAND")"

# 1. git の --no-verify / --no-gpg-sign を禁止
# コミット・push 系でのみ意味を持つフラグなので、その場合だけブロックする
# (無関係なコマンドの引数に文字列として現れるケースを誤ブロックしない)
if grep -qE '^(commit|push|merge|rebase|cherry-pick|revert|am)$' <<<"$SUBCOMMANDS" \
  && [[ "$UNQUOTED" =~ (^|[[:space:]])--no-(verify|gpg-sign)($|[^a-zA-Z0-9=-]) ]]; then
  cat >&2 <<EOF
ブロックしました: git の --no-verify / --no-gpg-sign は禁止です。
理由: ~/.claude/rules/git-commit.md
回避: hook が落ちる根本原因を直してから再実行してください。
EOF
  exit 2
fi

# 2. git push の force は引数の位置・表記に関係なく確認に落とす
#    対象: --force / --forc 等の一意な略記 / 短縮フラグ束ね (-fu) / +refspec
#    対象外: --force-with-lease (git-commit.md で許可)
if grep -qE '^push$' <<<"$SUBCOMMANDS"; then
  force_reason=""
  if [[ "$UNQUOTED" =~ (^|[[:space:]])--forc[e]?($|[^a-zA-Z0-9=-]) ]]; then
    force_reason="--force"
  elif [[ "$UNQUOTED" =~ (^|[[:space:]])-[a-zA-Z]*f[a-zA-Z]*($|[^a-zA-Z0-9=-]) ]]; then
    force_reason="-f (短縮フラグ)"
  elif [[ "$UNQUOTED" =~ [[:space:]]\+[A-Za-z0-9_/.-]+:? ]]; then
    force_reason="+refspec"
  fi

  if [ -n "$force_reason" ]; then
    jq -n --arg r "$force_reason" '{
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        permissionDecision: "ask",
        permissionDecisionReason: ("force push を検出しました (" + $r + ")。対象ブランチと影響を確認してください。--force-with-lease で足りないか検討を。")
      }
    }'
    exit 0
  fi
fi

exit 0
