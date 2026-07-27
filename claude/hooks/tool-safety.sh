#!/usr/bin/env bash
# ツール実行前の安全フック (PreToolUse)。Bash / Read / Edit / Write を対象にする。
#
# 1. git の --no-verify / --no-gpg-sign / commit の -n をブロック
#    (~/.claude/rules/git-commit.md「hook をスキップしない」を物理的に強制)
# 2. force push (--force / -f / +refspec / --mirror) を確認 (ask) に落とす
#    --force-with-lease は git-commit.md で許可されているため対象外。
# 3. シークレットファイルへの言及を確認 (ask) に落とす
#    Bash は引数を、Read/Edit/Write は file_path を見る。permissions の deny は
#    前方一致で網羅しきれないため、パス判定はここに一本化する。
#
# 設計方針:
# - 解析はすべて**引用符を尊重したトークン列**の上で行う。文字列への正規表現や
#   引用符を落としてからの空白分割は、引用値に空白が入るだけでトークン数がずれる。
# - シェルの制御構文 (if/then/while/do/{ 等) と入れ子シェル (bash -c '...') も追う。
#   前者は読み飛ばし、後者は中身を同じ手順で再帰的に解析する。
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
# 変更したら必ず回帰テストを実行する: python3 claude/hooks/tool-safety.test.py

set -euo pipefail

INPUT="$(cat)"
TOOL="$(jq -r '.tool_name // ""' <<<"$INPUT")"
COMMAND="$(jq -r '.tool_input.command // ""' <<<"$INPUT")"
FILE_PATH="$(jq -r '.tool_input.file_path // .tool_input.notebook_path // ""' <<<"$INPUT")"

REASONS=()

# 引用符を尊重してコマンドを区切る。区切り文字は ; | & ( ) ` と $( 。
# 引用符の内側にある区切り文字は区切りとして扱わない
# (git -C '/tmp/repo(foo)' commit のようなパスでセグメントが割れないように)。
# バックスラッシュ+改行は行継続なので空白に潰す (区切りにしない)。
split_segments() {
  # 文字単位のループは bash だと文字列連結・スライスが重く、長いコマンドで
  # フックのタイムアウト (10 秒) を超える。超えるとフェイルオープンで
  # 全チェックが素通りするため、解析は awk で線形時間で行う。
  # コマンドは ENVIRON 経由で渡す (awk -v は値内のエスケープを解釈してしまう)。
  TS_INPUT="$1" awk '
  BEGIN {
    s = ENVIRON["TS_INPUT"]; n = length(s); q = ""; ntop = 0; prev = "";
    SQ = sprintf("%c", 39); DQ = sprintf("%c", 34); BS = sprintf("%c", 92); BQ = sprintf("%c", 96);
    for (i = 1; i <= n; i++) {
      c = substr(s, i, 1); nx = substr(s, i + 1, 1);
      pv = prev; prev = c;
      # 単一引用符の内側は完全に literal
      if (q == SQ) { printf "%s", c; if (c == SQ) q = ""; continue }
      # 二重引用符の内側でもバックスラッシュエスケープは効く
      if (q == DQ && c == BS) { printf "%s%s", c, nx; i++; continue }
      # コマンド置換 $( ) と ` ` は独立したシェル文脈。外側の引用状態を退避する
      if (c == "$" && nx == "(") { ntop++; stack[ntop] = "P" q; q = ""; printf "\n"; i++; continue }
      if (c == BQ) {
        if (ntop > 0 && substr(stack[ntop], 1, 1) == "B") { q = substr(stack[ntop], 2); ntop-- }
        else { ntop++; stack[ntop] = "B" q; q = "" }
        printf "\n"; continue
      }
      if (c == ")" && ntop > 0) {
        if (substr(stack[ntop], 1, 1) == "P") { q = substr(stack[ntop], 2); ntop-- }
        printf "\n"; continue
      }
      if (q != "") { printf "%s", c; if (c == q) q = ""; continue }
      if (c == BS) { if (nx == "\n") printf " "; else printf "%s%s", c, nx; i++; continue }
      if (c == SQ || c == DQ) { q = c; printf "%s", c; continue }
      # シェルコメント。# が語頭にあるときだけ (foo#bar は語の一部)
      if (c == "#" && (i == 1 || pv == " " || pv == "\t" || pv == "\n" || pv == ";" || pv == "|" || pv == "&")) {
        while (i <= n && substr(s, i, 1) != "\n") i++;
        printf "\n"; prev = "\n"; continue
      }
      # ヒアドキュメント本体は実行されるコマンドではないので丸ごと読み飛ばす。
      # <<< (here-string) は引数なので対象外。
      if (c == "<" && nx == "<" && substr(s, i + 2, 1) != "<" && pv != "<") {
        j = i + 2;
        if (substr(s, j, 1) == "-") j++;
        while (j <= n && (substr(s, j, 1) == " " || substr(s, j, 1) == "\t")) j++;
        dq = substr(s, j, 1); delim = "";
        if (dq == SQ || dq == DQ) {
          j++;
          while (j <= n && substr(s, j, 1) != dq) { delim = delim substr(s, j, 1); j++ }
          j++;
        } else {
          while (j <= n && substr(s, j, 1) ~ /[A-Za-z0-9_]/) { delim = delim substr(s, j, 1); j++ }
        }
        if (delim != "") {
          # 区切り行の次までスキップする
          rest = substr(s, j);
          pos = index(rest, "\n" delim);
          if (pos > 0) { i = j + pos + length(delim) - 1 } else { i = n }
          printf "\n"; prev = "\n"; continue
        }
      }
      if (c == ";" || c == "|" || c == "&" || c == "(" || c == ")" || c == "\n") { printf "\n"; continue }
      printf "%s", c;
    }
    printf "\n";
  }'
}

# 引用符を尊重してトークンに分割し、NUL 区切りで出力する。
# 引用符は取り除くが、引用された空白でトークンを割らない。
# 二重引用符の内側のエスケープと ANSI-C クォート $'...' もシェル規則どおり扱う。
tokenize() {
  TS_INPUT="$1" awk '
  BEGIN {
    s = ENVIRON["TS_INPUT"]; n = length(s); q = ""; tok = ""; started = 0;
    SQ = sprintf("%c", 39); DQ = sprintf("%c", 34); BS = sprintf("%c", 92); NUL = sprintf("%c", 0);
    for (i = 1; i <= n; i++) {
      c = substr(s, i, 1); nx = substr(s, i + 1, 1);
      if (q != "") {
        if (q == "A") {
          if (c == BS) { tok = tok nx; i++; continue }
          if (c == SQ) { q = "" } else { tok = tok c }
          continue
        }
        if (c == BS && q == DQ) { tok = tok nx; i++; continue }
        if (c == q) { q = "" } else { tok = tok c }
        continue
      }
      if (c == BS) { tok = tok nx; started = 1; i++; continue }
      if (c == "$" && nx == SQ) { q = "A"; started = 1; i++; continue }
      if (c == SQ || c == DQ) { q = c; started = 1; continue }
      if (c == " " || c == "\t" || c == "\n") {
        if (started == 1) { printf "%s%s", tok, NUL; tok = ""; started = 0 }
        continue
      }
      tok = tok c; started = 1;
    }
    if (started == 1) printf "%s%s", tok, NUL;
  }'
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
# scan では、コマンド置換を含むメッセージは残す。git commit -m "$(cat .env)" は
# シェルが先に評価するので、メッセージ本文であってもシークレットの読み取りになる。
strip_message_args() {
  local mode="$1"; shift
  local -a in=("$@") out=()
  local j=0 t keep
  while [ $j -lt "${#in[@]}" ]; do
    t="${in[$j]}"
    keep=""
    case "$t" in
      -m|--message|-[a-zA-Z]*m)
        # -anm のような束ねは -an を残す。まるごと捨てると -n (--no-verify) を見失う
        case "$t" in
          -m|--message) ;;
          *) out+=("${t%m}") ;;
        esac
        if [ "$mode" = scan ] && [[ "${in[$((j + 1))]:-}" == *'$('* || "${in[$((j + 1))]:-}" == *'`'* ]]; then
          keep="${in[$((j + 1))]}"
        fi
        [ -n "$keep" ] && out+=("$keep")
        j=$((j + 2)); continue ;;
      -m=*|--message=*|-m?*)
        if [ "$mode" = scan ] && [[ "$t" == *'$('* || "$t" == *'`'* ]]; then out+=("$t"); fi
        j=$((j + 1)); continue ;;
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
    sudo|doas) printf '%s|%s' " -u -g -p -C -D -R -T -r -t --user --group --prompt --close-from --chdir --chroot --command-timeout --role --type --other-user " 0 ;;
    env)       printf '%s|%s' " -u -C -S --unset --chdir --split-string " 0 ;;
    xargs)     printf '%s|%s' " -a -n -P -I -d -E -L -s --arg-file --max-args --max-procs --replace --delimiter --max-lines --max-chars " 0 ;;
    exec)      printf '%s|%s' " -a " 0 ;;
    command|nohup|setsid|time) printf '%s|%s' " " 0 ;;
    *) return 1 ;;
  esac
}

GIT_VALUE_OPTS=" -C -c --git-dir --work-tree --namespace --exec-path --config-env --super-prefix "
# シェルの制御構文キーワード。実行語の前に現れるので読み飛ばす。
CONTROL_WORDS=" if then else elif fi while until do done for in case esac select function { } ! coproc "

# git は一意に定まる長オプションの略記を受け付ける (--no-verif = --no-verify)。
# 完全形だけを見ると素通りするので、略記も含めて判定する。
# ブロック側は取りこぼしより過検出の方が安全なので、接頭辞一致で広めに取る。
is_hook_skip_flag() {
  local a="$1"
  case "$a" in
    --no-verify|--no-gpg-sign) return 0 ;;
  esac
  # "--no-verify" / "--no-gpg-sign" の接頭辞であり、他の --no-* と紛れない長さがあるもの
  case "--no-verify" in "$a"*) [ "${#a}" -ge 6 ] && return 0 ;; esac
  case "--no-gpg-sign" in "$a"*) [ "${#a}" -ge 6 ] && return 0 ;; esac
  return 1
}

# 短縮フラグの束ね (-an) に commit の -n (--no-verify) が含まれるか。
# -u / -m / -F / -c / -C は値を取り、以降の文字は値なので走査を打ち切る
# (git commit -uno の "no" は --untracked-files=no の値であって -n ではない)。
short_bundle_has_n() {
  local a="$1" k ch
  case "$a" in -[a-zA-Z]*) ;; *) return 1 ;; esac
  for ((k = 1; k < ${#a}; k++)); do
    ch="${a:k:1}"
    case "$ch" in
      n) return 0 ;;
      u|m|F|c|C) return 1 ;;
      [a-zA-Z]) ;;
      *) return 1 ;;
    esac
  done
  return 1
}

block_hooks_path() {
  cat >&2 <<EOF
ブロックしました: core.hooksPath の上書きは禁止です。
理由: ~/.claude/rules/git-commit.md (hook を無効化する経路は --no-verify と同じ)
回避: hook が落ちる根本原因を直してから再実行してください。
EOF
  exit 2
}

block_no_verify() {
  cat >&2 <<EOF
ブロックしました: git の hook スキップ (--no-verify / -n / --no-gpg-sign) は禁止です。
理由: ~/.claude/rules/git-commit.md
回避: hook が落ちる根本原因を直してから再実行してください。
EOF
  exit 2
}

# シークレットの代表パス。glob がこれらに展開され得るかの判定に使う。
SECRET_REPS=(.env .env.local .ssh/id_rsa id_rsa id_ed25519 id_ecdsa id_dsa
  server.pem client.p12 server.pfx config/server.key
  .aws/credentials .gnupg/secring.gpg)

# glob を含むトークンがシークレットのパスに展開され得るか。
# 展開はシェルが行うのでフック時点では確定できない。保守的に「一致し得る」なら確認に落とす。
# メタ文字を除いた literal が 2 文字未満のもの (ls * 等) は誤検知が多すぎるので対象外。
glob_may_hit() {
  local g="$1" re lit rep
  case "$g" in *'*'*|*'?'*|*'['*) ;; *) return 1 ;; esac
  lit="$(tr -d '*?[]' <<<"$g")"
  [ "${#lit}" -lt 2 ] && return 1
  re="$(sed -E 's/[.+(){}^$|\\]/\\&/g; s/\*/.*/g; s/\?/./g' <<<"$g")"
  for rep in "${SECRET_REPS[@]}"; do
    [[ "$rep" =~ ^${re}$ ]] && return 0
  done
  return 1
}

GIT_SEEN=0
SECRET_HITS=""
# コマンド内で見た単純なリテラル代入 (VAR=--force)。"|VAR=値|" 形式で持つ
ASSIGNS="|"

remember_assign() { # $1: VAR=value 形式のトークン
  case "$1" in
    *=*) ASSIGNS="${ASSIGNS}${1}|" ;;
  esac
}

# $VAR / ${VAR} を、同じコマンド内で代入されたリテラルに置き換える。
# flag=--no-verify; git commit "$flag" のような形を素通りさせないため。
resolve_expansion() {
  local a="$1" name rest
  case "$a" in
    '$'{*}) name="${a#\$\{}"; name="${name%\}}" ;;
    '$'*)   name="${a#\$}" ;;
    *) printf '%s' "$a"; return 0 ;;
  esac
  case "$name" in
    *[!A-Za-z0-9_]*|"") printf '%s' "$a"; return 0 ;;
  esac
  rest="${ASSIGNS#*|${name}=}"
  if [ "$rest" = "$ASSIGNS" ]; then printf '%s' "$a"; return 0; fi
  printf '%s' "${rest%%|*}"
}
note_secret() {
  local h="$1"
  [ -z "$h" ] && return 0
  [[ "$SECRET_HITS" == *"$h"* ]] && return 0
  SECRET_HITS="${SECRET_HITS:+$SECRET_HITS, }$h"
}

# セグメントのトークンをシークレット走査する。
# $1 = git かどうか (yes/no)。git のときだけ -m の値を落とす。
# git 以外のコマンドの -m はメッセージ引数とは限らない
# (tar の -m は --touch で値を取らない)。一律に落とすと次の引数を見逃す。
scan_segment() {
  # $1 = commit なら -m の値を落とす。それ以外の git サブコマンド (git diff -m 等) や
  # git 以外のコマンドでは -m が値を取らないので、次の引数を捨ててはいけない
  local is_git="$1"; shift
  local -a toks=("$@") scan=()
  local x
  if [ "$is_git" = commit ]; then
    while IFS= read -r -d '' x; do scan+=("$x"); done \
      < <(strip_message_args scan ${toks[@]+"${toks[@]}"})
  else
    scan=(${toks[@]+"${toks[@]}"})
  fi
  for x in ${scan[@]+"${scan[@]}"}; do
    note_secret "$(classify_secret "$x")"
    if glob_may_hit "$x"; then
      note_secret "glob 展開でシークレットに一致し得るパターン (${x})"
    fi
  done
}

# コマンド文字列を解析する。入れ子シェル (bash -c '...') は再帰で追う。
# トークン列に git と hook スキップフラグが両方あればブロックする粗い判定。
# パーサが構造を理解できなかったときの最後の砦。
backstop_block() {
  local has_git=0 has_skip=0 has_push=0 force_hit="" x k after_commit=0
  read_tokens "$1"
  # git commit より後ろに短縮形の -n があれば hook スキップ。
  # ラッパー自身の -n (watch -n 1 / xargs -n 1) を拾わないよう位置で判定する
  for ((k = 0; k < ${#TOKENS[@]}; k++)); do
    if [ "$after_commit" -eq 1 ] && short_bundle_has_n "${TOKENS[$k]}"; then has_skip=1; fi
    case "${TOKENS[$k]}" in
      commit) [ "$has_git" -eq 1 ] && after_commit=1 ;;
      git|*/git) has_git=1 ;;
    esac
  done
  has_git=0
  for x in ${TOKENS[@]+"${TOKENS[@]}"}; do
    case "$x" in
      git|*/git) has_git=1 ;;
      push) has_push=1 ;;
      --force-with-lease|--force-with-lease=*|--force-if-includes) ;;
      --force|--forc) force_hit="--force" ;;
      --m|--mi|--mir|--mirr|--mirro|--mirror) force_hit="--mirror" ;;
      +*) force_hit="+refspec" ;;
      -[a-zA-Z]*) [[ "$x" == *f* ]] && force_hit="-f" ;;
    esac
    if is_hook_skip_flag "$x"; then has_skip=1; fi
  done
  if [ "$has_git" -eq 1 ] && [ "$has_skip" -eq 1 ]; then block_no_verify; fi

  # force push にもバックストップを置く。ラッパーは列挙しきれず
  # (watch / strace / script -c ...)、hook スキップと違って他の網がない。
  if [ "$has_git" -eq 1 ] && [ "$has_push" -eq 1 ] && [ -n "$force_hit" ]; then
    REASONS+=("force push の可能性を検出しました (${force_hit})。解析できない形のコマンドなので、対象ブランチと影響を必ず確認してください。")
  fi
  return 0
}

analyze() {
  local cmd="$1" depth="${2:-0}"
  # 深すぎる入れ子は精密解析を諦めるが、ブロック条件だけは粗い判定で守る
  # (打ち切りが hook スキップ禁止の抜け穴になってはいけない)。
  if [ "$depth" -gt 3 ]; then backstop_block "$cmd"; return 0; fi

  local RAW_SEG t i k m idx tok spec valopts npos o SUB a av rest env_alias force_reason
  while IFS= read -r RAW_SEG; do
    [ -z "${RAW_SEG// }" ] && continue
    read_tokens "$RAW_SEG"
    [ "${#TOKENS[@]}" -eq 0 ] && continue
    local -a ARGS=()
    while IFS= read -r -d '' t; do ARGS+=("$(resolve_expansion "$t")"); done \
      < <(strip_message_args flags ${TOKENS[@]+"${TOKENS[@]}"})
    [ "${#ARGS[@]}" -eq 0 ] && continue

    i=0
    # 制御構文キーワード・関数宣言・リダイレクト・環境変数代入・ラッパーを読み飛ばす
    while [ $i -lt "${#ARGS[@]}" ]; do
      tok="${ARGS[$i]}"
      # 先頭のリダイレクト (2>/dev/null, > out, >> log) は実行語ではない。
      # 対象が別トークンなら一緒に飛ばす
      if [[ "$tok" =~ ^[0-9]*(\&?)(\>\>?|\<)[^[:space:]]*$ ]]; then
        [[ "$tok" =~ (\>\>?|\<)$ ]] && i=$((i + 1))
        i=$((i + 1)); continue
      fi
      # function NAME { ... } / NAME() { ... } の宣言部を飛ばし、本体を解析対象にする
      if [ "$tok" = function ]; then
        i=$((i + 2)); continue
      fi
      if [[ "$tok" =~ ^[A-Za-z_][A-Za-z0-9_]*\(\)$ ]]; then
        i=$((i + 1)); continue
      fi
      if [[ "$tok" =~ ^[A-Za-z_][A-Za-z0-9_]*(\[[^]]*\])?\+?= ]]; then
        remember_assign "$tok"; i=$((i + 1)); continue
      fi
      if [[ "$CONTROL_WORDS" == *" $tok "* ]]; then
        i=$((i + 1)); continue
      fi
      # /usr/bin/env のようなパス指定でも認識できるよう basename で引く
    spec="$(wrapper_spec "${tok##*/}")" || break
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

    # コマンド文字列として渡されるペイロードを再帰的に解析する。
    # 「git を含むトークンを全部解析する」だと散文まで拾って誤ブロックするため、
    # ペイロードを受け取る文脈 (env -S / here-string / git のインライン alias) に限る。
    # 文脈の列挙から漏れた構文は、末尾のバックストップが受け止める。
    for ((k = 0; k < ${#ARGS[@]}; k++)); do
      case "${ARGS[$k]}" in
        -S|--split-string) analyze "${ARGS[$((k + 1))]:-}" $((depth + 1)) ;;
        --split-string=*) analyze "${ARGS[$k]#*=}" $((depth + 1)) ;;
      esac
    done
    # 入れ子シェルへ here-string で渡されたスクリプト (sh <<< '...')
    case "${ARGS[$i]:-}" in
      bash|sh|zsh|dash|ksh|script|*/bash|*/sh|*/zsh|*/dash|*/ksh|*/script)
        for ((k = i + 1; k < ${#ARGS[@]}; k++)); do
          [ "${ARGS[$k]}" = "<<<" ] && analyze "${ARGS[$((k + 1))]:-}" $((depth + 1))
        done ;;
    esac

    # 入れ子シェル: bash -c '...' / sh -c '...' / eval '...' の中身を再帰的に解析する
    case "${ARGS[$i]:-}" in
      bash|sh|zsh|dash|ksh|script|*/bash|*/sh|*/zsh|*/dash|*/ksh|*/script)
        local j=$((i + 1))
        while [ $j -lt "${#ARGS[@]}" ]; do
          # -c 単体だけでなく -lc / -ic のような短縮バンドルも受ける
          if [[ "${ARGS[$j]}" =~ ^-[a-zA-Z]*c$ ]]; then
            analyze "${ARGS[$((j + 1))]:-}" $((depth + 1)); break
          fi
          j=$((j + 1))
        done
        scan_segment no ${TOKENS[@]+"${TOKENS[@]}"}
        continue ;;
      eval)
        analyze "${ARGS[*]:$((i + 1))}" $((depth + 1))
        scan_segment no ${TOKENS[@]+"${TOKENS[@]}"}
        continue ;;
    esac

    # git 本体か (パス指定での起動 /usr/bin/git や ./git も認識する)
    case "${ARGS[$i]:-}" in
      git|*/git) GIT_SEEN=1 ;;
      *)
        scan_segment other ${TOKENS[@]+"${TOKENS[@]}"}
        # このセグメントは git の起動として解釈できなかった。
        # 未知のラッパー (watch / strace ...) の可能性があるので粗い判定を当てる。
        # コマンド全体で 1 回にすると、先行セグメントが git だった時点で
        # 後続の未解析セグメントが素通りする (git status; watch -n 1 git commit --no-verify)
        backstop_block "$RAW_SEG"
        continue ;;
    esac
    i=$((i + 1))

    # git のグローバルオプションを読み飛ばす。値を別トークンで取るものは値ごと飛ばす
    while [ $i -lt "${#ARGS[@]}" ]; do
      o="${ARGS[$i]}"
      case "$o" in
        --*=*) i=$((i + 1)) ;;
        -*) if [[ "$GIT_VALUE_OPTS" == *" $o "* ]]; then i=$((i + 2)); else i=$((i + 1)); fi ;;
        *) break ;;
      esac
    done
    SUB="${ARGS[$i]:-}"
    if [ -z "$SUB" ]; then scan_segment other ${TOKENS[@]+"${TOKENS[@]}"}; continue; fi
    scan_segment "$SUB" ${TOKENS[@]+"${TOKENS[@]}"}

    # 設定済み alias (git config alias.X) の展開。
    # 危険なフラグが alias の定義側に隠れていると ARGS には現れないため、
    # git の設定を引いて中身を解析する。読み取りのみ・失敗は無視。
    # (cwd の設定を見るので git -C で別リポジトリを指した場合は取りこぼす)
    # 環境変数で注入された alias 定義 (GIT_CONFIG_KEY_n / GIT_CONFIG_VALUE_n)。
    # フック自身の環境には無いので git config では引けない。トークンから組み立てる
    if [ -z "${av:-}" ]; then
      for ((k = 0; k < ${#TOKENS[@]}; k++)); do
        case "${TOKENS[$k]}" in
          GIT_CONFIG_KEY_*=alias."$SUB")
            idx="${TOKENS[$k]#GIT_CONFIG_KEY_}"; idx="${idx%%=*}"
            for ((m = 0; m < ${#TOKENS[@]}; m++)); do
              case "${TOKENS[$m]}" in
                "GIT_CONFIG_VALUE_${idx}="*) env_alias="${TOKENS[$m]#*=}" ;;
              esac
            done ;;
        esac
      done
    fi
    if [ -n "${env_alias:-}" ]; then
      rest=""
      for ((m = i + 1; m < ${#ARGS[@]}; m++)); do rest="$rest ${ARGS[$m]}"; done
      if [ "${env_alias:0:1}" = "!" ]; then
        analyze "${env_alias:1}$rest" $((depth + 1))
      else
        analyze "git $env_alias$rest" $((depth + 1))
      fi
      env_alias=""
    fi

    if [ "$depth" -lt 3 ]; then
      av="$(git config --get "alias.$SUB" 2>/dev/null || true)"
      if [ -n "$av" ]; then
        rest=""
        for ((m = i + 1; m < ${#ARGS[@]}; m++)); do rest="$rest ${ARGS[$m]}"; done
        if [ "${av:0:1}" = "!" ]; then
          analyze "${av:1}$rest" $((depth + 1))
        else
          analyze "git $av$rest" $((depth + 1))
        fi
      fi
    fi

    # インライン alias の展開。呼び出し時の追加引数も一緒に解析する
    # (git -c alias.yolo=push yolo --force origin main の --force を見逃さないため)
    for ((k = 0; k < ${#ARGS[@]}; k++)); do
      case "${ARGS[$k]}" in
        "alias.$SUB="*)
          av="${ARGS[$k]#*=}"
          rest=""
          for ((m = i + 1; m < ${#ARGS[@]}; m++)); do rest="$rest ${ARGS[$m]}"; done
          if [ "${av:0:1}" = "!" ]; then
            analyze "${av:1}$rest" $((depth + 1))
          else
            analyze "git $av$rest" $((depth + 1))
          fi ;;
      esac
    done

    # 1. hook スキップの禁止。長形式はサブコマンドを問わず、
    #    短縮形 -n は「commit でのみ --no-verify を意味する」ため commit 限定で見る
    #    (git log -n 5 の -n は max-count、git push -n は dry-run で無関係)。
    # core.hooksPath の上書きは hook を丸ごと無効化する。--no-verify と同じ扱いにする。
    # (-c は値ごと読み飛ばしているので、サブコマンド判定とは別に全 ARGS を見る)
    for a in ${TOKENS[@]+"${TOKENS[@]}"}; do
      case "$(printf '%s' "$a" | tr 'A-Z' 'a-z')" in
        core.hookspath=*|*=core.hookspath=*) block_hooks_path ;;
        # git は GIT_CONFIG_KEY_n / GIT_CONFIG_VALUE_n 経由の設定も受け付ける
        git_config_key_*=core.hookspath) block_hooks_path ;;
      esac
    done

    for ((k = i; k < ${#ARGS[@]}; k++)); do
      a="${ARGS[$k]}"
      # -- 以降は pathspec なのでフラグとして解釈しない (git commit -- -n は正当)。
      # 走査は git のサブコマンド位置から始める。先頭から見ると
      # env -- git commit --no-verify のようにラッパーの -- で止まってしまう
      [ "$a" = "--" ] && break
      if is_hook_skip_flag "$a"; then block_no_verify; fi
      # -n は commit のオプションとして現れたときだけ --no-verify を意味する。
      # サブコマンドより前 (nice -n 10 / xargs -n 1 のようなラッパーの引数) は対象外
      if [ "$SUB" = commit ] && [ "$k" -gt "$i" ] && short_bundle_has_n "$a"; then
        block_no_verify
      fi
    done

    # 2. git push の force を確認に落とす。
    #    対象: --force / その略記 / 短縮フラグ束ね (-fu) / +refspec / --mirror
    #    対象外: --force-with-lease (git-commit.md で許可)
    if [ "$SUB" = push ]; then
      force_reason=""
      # push では -- の後ろも repository / refspec なので、走査を打ち切らない
      # (git push origin -- +main は実際に force update する)
      for ((k = i; k < ${#ARGS[@]}; k++)); do
        a="${ARGS[$k]}"
        [ "$a" = "--" ] && continue
        case "$a" in
          --force-with-lease|--force-with-lease=*|--force-if-includes) ;;
          --force|--forc) force_reason="--force" ;;
          # git は一意に定まる略記を受け付ける (--mi 以降は --mirror に確定)
          --m|--mi|--mir|--mirr|--mirro|--mirror) force_reason="--mirror (リモート ref の強制更新と削除)" ;;
          +*) force_reason="+refspec" ;;
          -[a-zA-Z]*) [[ "$a" == *f* ]] && force_reason="-f (短縮フラグ)" ;;
        esac
        [ -n "$force_reason" ] && break
      done
      [ -n "$force_reason" ] \
        && REASONS+=("force push を検出しました (${force_reason})。対象ブランチと影響を確認してください。--force-with-lease で足りないか検討を。")
    fi
  done < <(split_segments "$cmd")
  # while ループの終了ステータスは本体で最後に実行したコマンドのものになる。
  # 判定が偽で終わると analyze が非ゼロを返し、set -e でフックが落ちるため明示的に成功で返す。
  return 0
}

# パスがシークレットかどうかを判定して種別を返す (空なら非該当)。
# 公開前提のテンプレート (.env.example 等) はそのトークンに限って除外する。
classify_secret() {
  local probe
  probe="$(sed -E 's/\.env\.(example|sample|template|dist)([^A-Za-z0-9]|$)/\2/g; s/\.env\.(example|sample|template|dist)$//g' <<<"$1")"
  if [[ "$probe" =~ (^|[^A-Za-z0-9])\.ssh($|[^A-Za-z0-9]) ]]; then printf '~/.ssh'
  elif [[ "$probe" =~ (^|[^A-Za-z0-9])\.(aws|gnupg)($|[^A-Za-z0-9]) ]]; then printf '認証情報ディレクトリ'
  elif [[ "$probe" =~ \.env($|[^A-Za-z0-9]) ]]; then printf '.env 系'
  elif [[ "$probe" =~ (id_rsa|id_ed25519|id_ecdsa|id_dsa) ]]; then printf '秘密鍵'
  elif [[ "$probe" =~ \.(pem|p12|pfx)($|[^A-Za-z0-9]) ]]; then printf '鍵ファイル'
  # .key は jq の '.key' や JS の object.key と紛らわしいので、パス区切りを含む
  # トークンに限る。鍵の配布形式は .pem が主流であり、誤検知を減らす方を優先する。
  # .key は jq の '.key' や正規表現の '\.key' と紛らわしい。
  # 「英数字で終わる basename + .key」の形だけをファイル名とみなす
  elif [[ "$probe" =~ (^|/)[A-Za-z0-9_-]+\.key($|[^A-Za-z0-9]) ]]; then printf '鍵ファイル'
  fi
}

case "$TOOL" in
  Read|Edit|Write|NotebookEdit|MultiEdit)
    # ファイル操作系はパスだけを見る。permissions の deny は前方一致で
    # .env.preview のような命名を網羅できないため、ここで拾う。
    hit="$(classify_secret "$FILE_PATH")"
    if [ -n "$hit" ]; then
      REASONS+=("シークレット (${hit}) をファイル操作の対象にしています。内容を出力・送信しないか確認してください。")
    fi
    ;;
  *)
    # git の判定とシークレット走査は analyze の中でセグメント単位に行う
    # (入れ子シェルの中身も同じ経路で走査される)。
    analyze "$COMMAND" 0

    # バックストップ: パーサが git の起動を 1 つも認識できなかったのに、
    # トークンとして git と hook スキップフラグが両方現れている場合はブロックする。
    # シェルの構文は無限にあり、構造ごとの対応は必ず取りこぼす。パーサが理解できた
    # 場合はその判断を信じ、理解できなかった場合だけ保守的に倒す
    # (git status && npm test -- --no-verify のような正当な組合せは、パーサが
    #  git を認識するのでここに来ない)。
    # セグメント単位の判定は analyze の中で済んでいる。
    # ここはセグメントに分解できなかった場合の保険。
    # 生のコマンドではなく分割後のテキストを見る (コメントやヒアドキュメント本体は
    # 実行されないので、そこに書かれた文字列でブロックしてはいけない)
    if [ "$GIT_SEEN" -eq 0 ]; then backstop_block "$(split_segments "$COMMAND")"; fi

    if [ -n "$SECRET_HITS" ]; then
      REASONS+=("シークレット (${SECRET_HITS}) がコマンドの引数に含まれています。内容を出力・送信しないか確認してください。")
    fi
    ;;
esac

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
