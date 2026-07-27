#!/usr/bin/env bash
# Bash 実行前の安全フック (PreToolUse)。
# 1. git の --no-verify / --no-gpg-sign をブロック
#    (~/.claude/rules/git-commit.md「hook をスキップしない」を物理的に強制)
# 2. force push (--force / -f / +refspec / --mirror) を確認 (ask) に落とす
#    --force-with-lease は git-commit.md で許可されているため対象外。
# 3. シークレットファイルへの言及を検出して確認 (ask) に落とす
#    (permissions の Read deny は Bash 経由を塞がないため、ここで補う)
#
# 設計方針:
# - 解析はすべて**引用符を尊重したトークン列**の上で行う。文字列に正規表現をかける方式や
#   引用符を先に落としてから空白で割る方式は、GIT_EDITOR='true foo' git commit --no-verify の
#   ように引用値に空白が入るだけでトークン数がずれ、ガードが素通りする。
# - ラッパー (timeout 5 / stdbuf -o L 等) は値を取るオプションと位置引数の数まで含めて読み飛ばす。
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
# 引用符の内側にある区切り文字は区切りとして扱わない
# (git -C '/tmp/repo(foo)' commit のようなパスでセグメントが割れないように)。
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
  # 末尾に改行を付ける。付けないと読み手の while read が最終セグメントを取りこぼす。
  printf '%s\n' "$out"
}

# 引用符を尊重してトークンに分割し、NUL 区切りで出力する。
# 引用符は取り除くが、引用された空白でトークンを割らない。
tokenize() {
  local s="$1" tok="" q="" c nxt i n started=0
  local -a out=()
  n=${#s}
  for ((i = 0; i < n; i++)); do
    c="${s:i:1}"
    if [ -n "$q" ]; then
      if [ "$c" = "$q" ]; then q=""; else tok+="$c"; fi
      continue
    fi
    case "$c" in
      \\) nxt="${s:i+1:1}"; tok+="$nxt"; started=1; i=$((i + 1)) ;;
      \'|\") q="$c"; started=1 ;;
      ' ' | $'\t' | $'\n')
        if [ "$started" = 1 ]; then out+=("$tok"); tok=""; started=0; fi ;;
      *) tok+="$c"; started=1 ;;
    esac
  done
  [ "$started" = 1 ] && out+=("$tok")
  printf '%s\0' ${out[@]+"${out[@]}"}
}

read_tokens() { # $1: 文字列 -> 配列 TOKENS
  TOKENS=()
  local t
  while IFS= read -r -d '' t; do TOKENS+=("$t"); done < <(tokenize "$1")
}

# メッセージ引数を取り除く。
# $1 = "flags" なら -m/--message と -F/--file の両方 (git のフラグ判定用)。
# $1 = "scan"  なら -m/--message のみ。-F/--file の値はパスなので残す
#                (git commit --file=.env を見逃さないため)。
strip_message_args() {
  local mode="$1"; shift
  local -a in=("$@") out=()
  local j=0 t
  while [ $j -lt "${#in[@]}" ]; do
    t="${in[$j]}"
    case "$t" in
      -m|--message) j=$((j + 2)); continue ;;
      -m=*|--message=*|-m?*) j=$((j + 1)); continue ;;
    esac
    if [ "$mode" = flags ]; then
      case "$t" in
        -F|--file) j=$((j + 2)); continue ;;
        -F=*|--file=*|-F?*) j=$((j + 1)); continue ;;
      esac
    fi
    out+=("$t"); j=$((j + 1))
  done
  printf '%s\0' ${out[@]+"${out[@]}"}
}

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

while IFS= read -r RAW_SEG; do
  [ -z "${RAW_SEG// }" ] && continue
  read_tokens "$RAW_SEG"
  [ "${#TOKENS[@]}" -eq 0 ] && continue
  ARGS=()
  while IFS= read -r -d '' t; do ARGS+=("$t"); done \
    < <(strip_message_args flags ${TOKENS[@]+"${TOKENS[@]}"})
  [ "${#ARGS[@]}" -eq 0 ] && continue

  i=0
  # 環境変数代入 (GIT_EDITOR=true) とラッパー (env / sudo / timeout ...) を読み飛ばす
  while [ $i -lt "${#ARGS[@]}" ]; do
    tok="${ARGS[$i]}"
    if [[ "$tok" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; then
      i=$((i + 1)); continue
    fi
    spec="$(wrapper_spec "$tok")" || break
    valopts="${spec%|*}"; npos="${spec#*|}"
    i=$((i + 1))
    while [ $i -lt "${#ARGS[@]}" ]; do
      o="${ARGS[$i]}"
      case "$o" in
        --*=*) i=$((i + 1)) ;;
        -*) if [[ "$valopts" == *" $o "* ]]; then i=$((i + 2)); else i=$((i + 1)); fi ;;
        *) break ;;
      esac
    done
    i=$((i + npos))
  done

  # git 本体か (パス指定での起動 /usr/bin/git や ./git も認識する)
  case "${ARGS[$i]:-}" in
    git|*/git) ;;
    *) continue ;;
  esac
  i=$((i + 1))

  # git のグローバルオプションを読み飛ばす。値を別トークンで取るものは値ごと飛ばす
  # (git --work-tree /tmp push -f のような分離形を取りこぼさないため)。
  while [ $i -lt "${#ARGS[@]}" ]; do
    o="${ARGS[$i]}"
    case "$o" in
      --*=*) i=$((i + 1)) ;;
      -*) if [[ "$GIT_VALUE_OPTS" == *" $o "* ]]; then i=$((i + 2)); else i=$((i + 1)); fi ;;
      *) break ;;
    esac
  done
  SUB="${ARGS[$i]:-}"
  [ -z "$SUB" ] && continue

  # 1. git の --no-verify / --no-gpg-sign を禁止。
  # サブコマンドは限定しない: commit / push / merge / rebase / pull / cherry-pick / revert / am など
  # hook をスキップし得るものは複数あり、列挙は取りこぼしの温床になる。
  # これはブロックなので、見つけた時点で終了する (コマンド全体を実行させない)。
  for a in ${ARGS[@]+"${ARGS[@]}"}; do
    case "$a" in
      --no-verify|--no-gpg-sign)
        cat >&2 <<EOF
ブロックしました: git の --no-verify / --no-gpg-sign は禁止です。
理由: ~/.claude/rules/git-commit.md
回避: hook が落ちる根本原因を直してから再実行してください。
EOF
        exit 2 ;;
    esac
  done

  # 2. git push の force を確認に落とす。
  #    対象: --force / その略記 / 短縮フラグ束ね (-fu) / +refspec / --mirror
  #    --mirror はローカルに無いリモート ref を削除し、変更 ref を強制更新する
  #    対象外: --force-with-lease (git-commit.md で許可)
  if [ "$SUB" = push ]; then
    force_reason=""
    for a in ${ARGS[@]+"${ARGS[@]}"}; do
      case "$a" in
        --force-with-lease|--force-with-lease=*|--force-if-includes) ;;
        --force|--forc) force_reason="--force" ;;
        --mirror) force_reason="--mirror (リモート ref の強制更新と削除)" ;;
        +*) force_reason="+refspec" ;;
        -[a-zA-Z]*) [[ "$a" == *f* ]] && force_reason="-f (短縮フラグ)" ;;
      esac
      [ -n "$force_reason" ] && break
    done
    [ -n "$force_reason" ] \
      && REASONS+=("force push を検出しました (${force_reason})。対象ブランチと影響を確認してください。--force-with-lease で足りないか検討を。")
  fi
done < <(split_segments "$COMMAND")

# 3. シークレットファイルへの言及を検出する。
#    読み取りコマンドを列挙する方式は原理的に漏れる (python -c open(...) / dd if=... /
#    curl --data-binary @... など、ファイルを読める経路はいくらでもある)。
#    そこでコマンド名は問わず「シークレットのパスが引数に現れたら確認する」方針にする。
#    ブロックではなく ask なので、正当な用途は都度承認すればよい。
#    公開前提のテンプレート (.env.example 等) はトークンごとに個別除外する。
read_tokens "$COMMAND"
SCAN=()
while IFS= read -r -d '' t; do SCAN+=("$t"); done \
  < <(strip_message_args scan ${TOKENS[@]+"${TOKENS[@]}"})

secret_hits=""
for TOKEN in ${SCAN[@]+"${SCAN[@]}"}; do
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
