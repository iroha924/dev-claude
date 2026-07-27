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
# 設計方針:
# - コマンドの分割は引用符を尊重する。引用された区切り文字 (git -C '/tmp/a(b)' 等) で
#   セグメントが割れると、git とフラグが分離してガードが素通りする。
# - git の識別はトークン単位の走査で行う。ラッパー (timeout 5 / stdbuf -o L 等) は
#   値を取るオプションと位置引数の数まで含めて読み飛ばす。
# - ask は最後にまとめて 1 回だけ返す。途中で return すると、同じコマンドに含まれる
#   別のハザード (force push の後ろのシークレット送信など) が承認者に伝わらない。
#
# 入出力仕様: https://code.claude.com/docs/en/hooks
# - stdin: tool_use の JSON
# - exit 2: ブロック (stderr がユーザーに表示される)
# - exit 0 + permissionDecision JSON: 判定の上書き (ask 等)
# - exit 0: 通過
#
# 注: jq 不在などでこのスクリプト自体が失敗した場合は非ブロッキングエラー扱いで
# コマンドは通る (フェイルオープン)。安全网は settings.json の deny/ask 側にもあるため意図的。
#
# 変更したら必ず回帰テストを実行する: python3 claude/hooks/bash-safety.test.py

set -euo pipefail

INPUT="$(cat)"
COMMAND="$(jq -r '.tool_input.command // ""' <<<"$INPUT")"

# 引用符を尊重してコマンドを区切る。区切り文字は ; | & ( ) ` と $( 。
# 引用符の内側にある区切り文字は区切りとして扱わない。
split_segments() {
  local s="$1" out="" c nxt q="" i n
  n=${#s}
  for ((i = 0; i < n; i++)); do
    c="${s:i:1}"
    if [ -n "$q" ]; then
      out+="$c"
      [ "$c" = "$q" ] && q=""
      continue
    fi
    case "$c" in
      \\) nxt="${s:i+1:1}"; out+="$c$nxt"; i=$((i + 1)) ;;
      \'|\") q="$c"; out+="$c" ;;
      ';' | '|' | '&' | '(' | ')' | '`') out+=$'\n' ;;
      '$')
        if [ "${s:i+1:1}" = "(" ]; then out+=$'\n'; i=$((i + 1)); else out+="$c"; fi ;;
      *) out+="$c" ;;
    esac
  done
  printf '%s' "$out"
}

# git のフラグ判定用の正規化。
# メッセージ引数 (-m / --message / -F / --file) の値を取り除く。
# コミットメッセージ内の --no-verify や --force を誤検知しないため。
# git は分離形 (-m "x")、密着形 (-m"x" / -mx)、= 形 (--message="x") をすべて受け付けるので
# 全形を対象にする。引用形を先に処理してから非引用形を処理する (順序が重要)。
# 最後に引用符を外す。git push "--force" のように引用された正当なフラグを拾うため。
normalize_flags() {
  sed -E "
    s/(^|[[:space:]])(-m|-F|--message|--file)([[:space:]]*=?[[:space:]]*)(\"[^\"]*\"|'[^']*')/\1/g;
    s/(^|[[:space:]])(--message|--file)=[^[:space:]]+/\1/g;
    s/(^|[[:space:]])(-m|-F)=?[^[:space:]-][^[:space:]]*/\1/g;
  " <<<"$1" | tr -d "\"'"
}

# シークレット走査用の正規化。
# メッセージ本文 (-m / --message) だけを取り除き、**ファイルパスは残す**。
# -F / --file の値はパスなので、これを消すと git commit --file=.env を見逃す
# (シークレットを git 履歴へコピーする経路になる)。
SCANTEXT="$(sed -E "
  s/(^|[[:space:]])(-m|--message)([[:space:]]*=?[[:space:]]*)(\"[^\"]*\"|'[^']*')/\1/g;
  s/(^|[[:space:]])--message=[^[:space:]]+/\1/g;
  s/(^|[[:space:]])-m=?[^[:space:]-][^[:space:]]*/\1/g;
" <<<"$COMMAND" | tr -d "\"'")"

# ラッパーごとの「値を取るオプション」と「読み飛ばす位置引数の数」。
# timeout 5 git ... のように位置引数を取るものを飛ばさないと git に到達できない。
wrapper_spec() {
  case "$1" in
    timeout)   printf '%s|%s' " -s --signal -k --kill-after " 1 ;;
    stdbuf)    printf '%s|%s' " -i -o -e --input --output --error " 0 ;;
    nice)      printf '%s|%s' " -n --adjustment " 0 ;;
    ionice)    printf '%s|%s' " -c -n -p -P -u --class --classdata --pid " 0 ;;
    sudo|doas) printf '%s|%s' " -u -g -p -C -D -R -T --user --group --prompt " 0 ;;
    env)       printf '%s|%s' " -u -C -S --unset --chdir --split-string " 0 ;;
    xargs)     printf '%s|%s' " -n -P -I -d -E -L -s --max-args --max-procs --replace --delimiter --max-lines --max-chars " 0 ;;
    command|nohup|setsid|time) printf '%s|%s' " " 0 ;;
    *) return 1 ;;
  esac
}

# git のグローバルオプションのうち、値を別トークンで取るもの。
GIT_VALUE_OPTS=" -C -c --git-dir --work-tree --namespace --exec-path --config-env --super-prefix "

REASONS=()

SEGMENTS="$(split_segments "$COMMAND")"

while IFS= read -r RAW_SEG; do
  [ -z "${RAW_SEG// }" ] && continue
  SEG="$(normalize_flags "$RAW_SEG")"
  read -ra TOKENS <<<"$SEG" || true
  [ "${#TOKENS[@]}" -eq 0 ] && continue

  i=0
  # 環境変数代入 (GIT_EDITOR=true) とラッパー (env / sudo / timeout ...) を読み飛ばす
  while [ $i -lt "${#TOKENS[@]}" ]; do
    tok="${TOKENS[$i]}"
    if [[ "$tok" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; then
      i=$((i + 1)); continue
    fi
    spec="$(wrapper_spec "$tok")" || break
    valopts="${spec%|*}"; npos="${spec#*|}"
    i=$((i + 1))
    while [ $i -lt "${#TOKENS[@]}" ]; do
      o="${TOKENS[$i]}"
      case "$o" in
        --*=*) i=$((i + 1)) ;;
        -*) if [[ "$valopts" == *" $o "* ]]; then i=$((i + 2)); else i=$((i + 1)); fi ;;
        *) break ;;
      esac
    done
    i=$((i + npos))
  done

  # git 本体か (パス指定での起動 /usr/bin/git や ./git も認識する)
  case "${TOKENS[$i]:-}" in
    git|*/git) ;;
    *) continue ;;
  esac
  i=$((i + 1))

  # git のグローバルオプションを読み飛ばす。値を別トークンで取るものは値ごと飛ばす
  # (git --work-tree /tmp push -f のような分離形を取りこぼさないため)。
  while [ $i -lt "${#TOKENS[@]}" ]; do
    o="${TOKENS[$i]}"
    case "$o" in
      --*=*) i=$((i + 1)) ;;
      -*) if [[ "$GIT_VALUE_OPTS" == *" $o "* ]]; then i=$((i + 2)); else i=$((i + 1)); fi ;;
      *) break ;;
    esac
  done
  SUB="${TOKENS[$i]:-}"
  [ -z "$SUB" ] && continue

  # 1. git の --no-verify / --no-gpg-sign を禁止。
  # サブコマンドは限定しない: commit / push / merge / rebase / pull / cherry-pick / revert / am など
  # hook をスキップし得るものは複数あり、列挙は取りこぼしの温床になる。
  # これはブロックなので、見つけた時点で終了する (コマンド全体を実行させない)。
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
      && REASONS+=("force push を検出しました (${force_reason})。対象ブランチと影響を確認してください。--force-with-lease で足りないか検討を。")
  fi
done <<<"$SEGMENTS"

# 3. シークレットファイルへの言及を検出する。
#    読み取りコマンドを列挙する方式は原理的に漏れる (python -c open(...) / dd if=... /
#    curl --data-binary @... など、ファイルを読める経路はいくらでもある)。
#    そこでコマンド名は問わず「シークレットのパスが引数に現れたら確認する」方針にする。
#    ブロックではなく ask なので、正当な用途は都度承認すればよい。
#    公開前提のテンプレート (.env.example 等) はトークンごとに個別除外する。
secret_hits=""
for TOKEN in $SCANTEXT; do
  # テンプレートの出現をトークンから取り除いてから判定する。
  # こうしないと `sed -n 1p .env .env.example` のように 1 トークンでもテンプレートが
  # 混ざると実ファイルまで免除されてしまう。
  PROBE="$(sed -E 's/\.env\.(example|sample|template|dist)([^A-Za-z0-9]|$)/\2/g; s/\.env\.(example|sample|template|dist)$//g' <<<"$TOKEN")"

  hit=""
  if [[ "$PROBE" =~ (^|[^A-Za-z0-9])\.ssh/ ]]; then hit="~/.ssh"
  elif [[ "$PROBE" =~ (^|[^A-Za-z0-9])\.(aws|gnupg)/ ]]; then hit="認証情報ディレクトリ"
  elif [[ "$PROBE" =~ \.env($|[^A-Za-z0-9]) ]]; then hit=".env 系"
  elif [[ "$PROBE" =~ (id_rsa|id_ed25519|id_ecdsa|id_dsa) ]]; then hit="秘密鍵"
  elif [[ "$PROBE" =~ \.(pem|p12|pfx)($|[^A-Za-z0-9]) ]]; then hit="鍵ファイル"
  # .key は jq の '.key' や JS の object.key と紛らわしいので、パス区切りを含む
  # トークンに限る。カレントディレクトリ直下の server.key 等は取りこぼすが、
  # 鍵の配布形式は .pem が主流であり、誤検知を減らす方を優先する。
  elif [[ "$PROBE" =~ /[^/[:space:]]*\.key($|[^A-Za-z0-9]) ]]; then hit="鍵ファイル"
  fi

  if [ -n "$hit" ] && [[ "$secret_hits" != *"$hit"* ]]; then
    secret_hits="${secret_hits:+$secret_hits, }$hit"
  fi
done
[ -n "$secret_hits" ] \
  && REASONS+=("シークレット (${secret_hits}) がコマンドの引数に含まれています。内容を出力・送信しないか確認してください。")

# 検出したハザードをまとめて 1 回で返す。
if [ "${#REASONS[@]}" -gt 0 ]; then
  printf '%s\n' "${REASONS[@]}" \
    | jq -Rs '{
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "ask",
          permissionDecisionReason: (split("\n") | map(select(length > 0)) | join(" / "))
        }
      }'
fi

exit 0
