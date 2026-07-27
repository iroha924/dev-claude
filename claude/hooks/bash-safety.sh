#!/usr/bin/env bash
# Bash 実行前の安全フック (PreToolUse)。
# 1. git の --no-verify / --no-gpg-sign をブロック
#    (~/.claude/rules/git-commit.md「hook をスキップしない」を物理的に強制)
# 2. force push を位置非依存で検出して確認 (ask) に落とす
#    (settings.json の ask は前方一致のため引数順で素通りする穴を塞ぐ)
#    --force-with-lease は git-commit.md で許可されているため対象外。
# 3. シークレットファイルへの言及を検出して確認 (ask) に落とす
#    (permissions の Read deny は Bash 経由を塞がないため、ここで補う)
#
# 設計方針: git の識別はトークン単位の走査で行う。正規表現でシェルを解析すると
# 環境変数代入・ラッパーのオプション・グローバルオプションの値といった形の違いを
# 取りこぼすため。シークレット検出はコマンド名を限定しない (後述)。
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

# シークレット走査用の別の正規化。
# メッセージ本文 (-m / --message) だけを取り除き、**ファイルパスは残す**。
# -F / --file の値はパスなので、これを消すと git commit --file=.env を見逃す
# (シークレットを git 履歴へコピーする経路になる)。
SCANTEXT="$(sed -E "
  s/(^|[[:space:]])(-m|--message)([[:space:]]*=?[[:space:]]*)(\"[^\"]*\"|'[^']*')/\1/g;
  s/(^|[[:space:]])--message=[^[:space:]]+/\1/g;
  s/(^|[[:space:]])-m=?[^[:space:]-][^[:space:]]*/\1/g;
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

while IFS= read -r SEG; do
  [ -z "${SEG// }" ] && continue
  read -ra TOKENS <<<"$SEG" || true
  [ "${#TOKENS[@]}" -eq 0 ] && continue

  i=0
  # 環境変数代入 (GIT_EDITOR=true) とラッパー (env / sudo / nohup ...) を読み飛ばす。
  # ラッパーの値を取るオプション (env -u NAME / sudo -u USER) は値ごと飛ばす。
  while [ $i -lt "${#TOKENS[@]}" ]; do
    tok="${TOKENS[$i]}"
    if [[ "$tok" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; then
      i=$((i + 1)); continue
    fi
    case "$tok" in
      env|command|nohup|time|stdbuf|sudo|doas|nice|setsid|ionice|xargs|timeout)
        i=$((i + 1))
        while [ $i -lt "${#TOKENS[@]}" ]; do
          case "${TOKENS[$i]}" in
            -u|-C|-D|-g|-p|-U|-n|--unset|--chdir|--user|--group|--prompt)
              i=$((i + 2)) ;;
            --*=*) i=$((i + 1)) ;;
            -*)    i=$((i + 1)) ;;
            *)     break ;;
          esac
        done
        continue ;;
      *) break ;;
    esac
  done

  # git 本体か (パス指定での起動 /usr/bin/git や ./git も認識する)
  case "${TOKENS[$i]:-}" in
    git|*/git) ;;
    *) continue ;;
  esac
  i=$((i + 1))

  # git のグローバルオプションを読み飛ばす。値を取るものは値ごと飛ばす
  # (git --work-tree /tmp push -f のような分離形を取りこぼさないため)。
  while [ $i -lt "${#TOKENS[@]}" ]; do
    case "${TOKENS[$i]}" in
      --*=*) i=$((i + 1)) ;;
      -C|-c|--git-dir|--work-tree|--namespace|--exec-path|--config-env|--super-prefix)
        i=$((i + 2)) ;;
      -*) i=$((i + 1)) ;;
      *)  break ;;
    esac
  done
  SUB="${TOKENS[$i]:-}"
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

# 3. シークレットファイルへの言及を検出する。
#    読み取りコマンドを列挙する方式は原理的に漏れる (python -c open(...) / dd if=... /
#    curl --data-binary @... など、ファイルを読める経路はいくらでもある)。
#    そこでコマンド名は問わず「シークレットのパスが引数に現れたら確認する」方針にする。
#    ブロックではなく ask なので、正当な用途は都度承認すればよい。
#    公開前提のテンプレート (.env.example 等) はトークンごとに個別除外する。
for TOKEN in $SCANTEXT; do
  # テンプレートの出現をトークンから取り除いてから判定する。
  # こうしないと `sed -n 1p .env .env.example` のように 1 トークンでもテンプレートが
  # 混ざると実ファイルまで免除されてしまう。
  PROBE="$(sed -E 's/\.env\.(example|sample|template|dist)([^A-Za-z0-9]|$)/\2/g; s/\.env\.(example|sample|template|dist)$//g' <<<"$TOKEN")"

  secret_hit=""
  if [[ "$PROBE" =~ (^|[^A-Za-z0-9])\.ssh/ ]]; then secret_hit="~/.ssh"
  elif [[ "$PROBE" =~ (^|[^A-Za-z0-9])\.(aws|gnupg)/ ]]; then secret_hit="認証情報ディレクトリ"
  elif [[ "$PROBE" =~ \.env($|[^A-Za-z0-9]) ]]; then secret_hit=".env 系"
  elif [[ "$PROBE" =~ (id_rsa|id_ed25519|id_ecdsa|id_dsa) ]]; then secret_hit="秘密鍵"
  elif [[ "$PROBE" =~ \.(pem|p12|pfx)($|[^A-Za-z0-9]) ]]; then secret_hit="鍵ファイル"
  # .key は jq の '.key' や JS の object.key と紛らわしいので、パス区切りを含む
  # トークンに限る。カレントディレクトリ直下の server.key 等は取りこぼすが、
  # 鍵の配布形式は .pem が主流であり、誤検知を減らす方を優先する。
  elif [[ "$PROBE" =~ /[^/[:space:]]*\.key($|[^A-Za-z0-9]) ]]; then secret_hit="鍵ファイル"
  fi

  [ -n "$secret_hit" ] \
    && ask "シークレット (${secret_hit}) がコマンドの引数に含まれています。内容を出力・送信しないか確認してください。"
done

exit 0
