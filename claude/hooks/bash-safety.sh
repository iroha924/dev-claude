#!/usr/bin/env bash
# Bash 実行前の安全フック (PreToolUse)。
# 1. git の --no-verify / --no-gpg-sign をブロック
#    (~/.claude/rules/git-commit.md「hook をスキップしない」を物理的に強制)
# 2. main/master への force push を位置非依存で検出して確認 (ask) に落とす
#    (settings.json の ask は前方一致のため引数順で素通りする穴を塞ぐ)
#    --force-with-lease は git-commit.md で許可されているため対象外。
# 3. シークレットファイルのシェル経由の読み取りを確認 (ask) に落とす
#    (permissions の Read deny は Bash 経由を塞がないため、ここで位置非依存に拾う)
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

# フラグ判定用の正規化。
# 1) メッセージ引数 (-m / --message / -F / --file) の値だけを取り除く。
#    コミットメッセージ内の --no-verify や --force を誤検知しないため。
#    git は値の分離形 (-m "x")、密着形 (-m"x" / -mx)、= 形 (--message="x") をすべて受け付けるので
#    全形を対象にする。引用形を先に処理してから非引用形を処理する (順序が重要)。
# 2) 残った引用符は外す。git push "--force" のように引用された正当なフラグを拾うため。
NORMALIZED="$(sed -E "
  s/(^|[[:space:]])(-m|-F|--message|--file)([[:space:]]*=?[[:space:]]*)(\"[^\"]*\"|'[^']*')/\1/g;
  s/(^|[[:space:]])(--message|--file)=[^[:space:]]+/\1/g;
  s/(^|[[:space:]])(-m|-F)=?[^[:space:]-][^[:space:]]*/\1/g;
" <<<"$COMMAND" | tr -d "\"'")"

ask() {
  jq -n --arg r "$1" '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "ask",
      permissionDecisionReason: $r
    }
  }'
  exit 0
}

# コマンドを区切り (; && || | サブシェル・コマンド置換の開始) でセグメントに分割する。
# フラグはそれを受け取るコマンドのセグメント内で判定する。
# こうしないと "git status && npm test -- --no-verify" で npm 側のフラグを git のものと誤認する。
SEGMENTS="$(sed -E 's/(\|\||&&|[;|&]|\$\(|`|\(|\))/\n/g' <<<"$NORMALIZED")"

# git の前に置かれる環境変数代入とラッパー (GIT_EDITOR=true git ... / env git ... / sudo git ...)。
# これを読み飛ばさないと GIT_TRACE=0 git push -f のような形で全ガードを迂回できる。
PREFIX='([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+|(env|command|nohup|time|stdbuf|sudo|xargs)[[:space:]]+(-[^[:space:]]+[[:space:]]+)*)*'
# git サブコマンドの前に置かれるグローバルオプション (-C path / -c k=v / --git-dir=... 等)。
# (git -C /repo commit --no-verify のような形を取りこぼさないため)
GLOBAL_OPT='(-[cC][[:space:]]+[^[:space:]]+|--(git-dir|work-tree|namespace|exec-path|config-env|super-prefix)(=[^[:space:]]+)?|--(no-pager|paginate|bare|literal-pathspecs|no-replace-objects|glob-pathspecs|noglob-pathspecs|icase-pathspecs))'

while IFS= read -r SEG; do
  [ -z "${SEG// }" ] && continue

  # このセグメントが git コマンドか。そうならサブコマンドを取り出す
  SUB="$(grep -oE "^[[:space:]]*${PREFIX}git([[:space:]]+${GLOBAL_OPT})*[[:space:]]+[a-z][a-z-]*" <<<"$SEG" \
    | grep -oE '[a-z][a-z-]*$' || true)"
  [ -z "$SUB" ] && continue

  # 1. git の --no-verify / --no-gpg-sign を禁止。
  # サブコマンドは限定しない: commit / push / merge / rebase / pull / cherry-pick / revert / am など
  # hook をスキップし得るものは複数あり、列挙は取りこぼしの温床になる。
  if [[ "$SEG" =~ (^|[[:space:]])--no-(verify|gpg-sign)($|[^a-zA-Z0-9=-]) ]]; then
    cat >&2 <<EOF
ブロックしました: git の --no-verify / --no-gpg-sign は禁止です。
理由: ~/.claude/rules/git-commit.md
回避: hook が落ちる根本原因を直してから再実行してください。
EOF
    exit 2
  fi

  # 2. git push の force は引数の位置・表記に関係なく確認に落とす。
  #    対象: --force / --forc 等の一意な略記 / 短縮フラグ束ね (-fu) / +refspec
  #    対象外: --force-with-lease (git-commit.md で許可)
  if [ "$SUB" = push ]; then
    force_reason=""
    if [[ "$SEG" =~ (^|[[:space:]])--forc[e]?($|[^a-zA-Z0-9=-]) ]]; then
      force_reason="--force"
    elif [[ "$SEG" =~ (^|[[:space:]])-[a-zA-Z]*f[a-zA-Z]*($|[^a-zA-Z0-9=-]) ]]; then
      force_reason="-f (短縮フラグ)"
    elif [[ "$SEG" =~ [[:space:]]\+[A-Za-z0-9_/.-]+:? ]]; then
      force_reason="+refspec"
    fi
    [ -n "$force_reason" ] \
      && ask "force push を検出しました (${force_reason})。対象ブランチと影響を確認してください。--force-with-lease で足りないか検討を。"
  fi
done <<<"$SEGMENTS"

# 3. シークレットファイルをシェル経由で読もうとしていないか。
#    permissions の Read deny は Bash を塞がないため、読み取り系コマンド全般をここで拾う。
#    判定は引数 1 個ずつ独立に行う。コマンド全体で見ると
#    `sed -n 1p .env .env.example` のようにテンプレートが実ファイルを免除してしまう。
READER_RE='(^|[^a-zA-Z0-9_./-])(cat|head|tail|less|more|bat|strings|xxd|od|base64|cp|scp|rsync|grep|rg|awk|sed)([[:space:]]|$)'
if [[ "$NORMALIZED" =~ $READER_RE ]]; then
  secret_hit=""
  for TOKEN in $NORMALIZED; do
    # フラグは対象外 (-n / --color 等)
    [[ "$TOKEN" == -* ]] && continue
    case "$TOKEN" in
      # 公開前提のテンプレートはこのトークンに限って除外する
      *.env.example|*.env.sample|*.env.template|*.env.dist|*.env.*.example) continue ;;
    esac
    if [[ "$TOKEN" =~ (^|/)\.ssh/ ]]; then secret_hit="~/.ssh"
    elif [[ "$TOKEN" =~ (^|/)\.(aws|gnupg)/ ]]; then secret_hit="認証情報ディレクトリ"
    elif [[ "$TOKEN" =~ (^|/)\.env($|\.) ]]; then secret_hit=".env 系"
    elif [[ "$TOKEN" =~ (id_rsa|id_ed25519|id_ecdsa|id_dsa) ]]; then secret_hit="秘密鍵"
    elif [[ "$TOKEN" =~ \.(pem|p12|pfx|key)$ ]]; then secret_hit="鍵ファイル"
    fi
    [ -n "$secret_hit" ] && break
  done
  [ -n "$secret_hit" ] \
    && ask "シークレット (${secret_hit}) をシェル経由で読もうとしています。内容を出力・送信しないか確認してください。"
fi

exit 0
