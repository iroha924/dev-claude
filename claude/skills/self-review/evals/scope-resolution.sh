#!/usr/bin/env bash
# SKILL.md の `# eval: scope` / `# eval: secrets` の bash ブロックを**そのまま取り出して**実行し、
# 範囲解決とシークレット走査が黙って空振りする形に当てる。
#
# ブロックの写しを持たないので、SKILL.md を書き換えれば次回は新しい版が試される。
# 使い方と判定は how-to-run.md を参照。
set -uo pipefail

SKILL="$(cd "$(dirname "$0")/.." && pwd)/SKILL.md"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
pass=0; fail=0

# SKILL.md の bash ブロックを、先頭行のマーカーコメントで指名して取り出す。
# 順番ではなく名前で引くので、SKILL.md に別の ```bash ブロックを足しても・並べ替えても
# 抜き出すものが変わらない。マーカーを消せば FATAL で止まる。
block() { awk -v want="# eval: $1" '
  /^```bash$/ {inb=1; buf=""; first=1; match_=0; next}
  inb && /^```$/ {if (match_) {printf "%s", buf; exit} inb=0; next}
  inb {if (first) {first=0; if ($0 == want) {match_=1; next}} if (match_) buf = buf $0 "\n"}
' "$SKILL"; }
STEP1="$(block scope)"
STEP2="$(block secrets)"
STEP3="$(block rules)"
[ -n "$STEP1" ] || { echo "FATAL: SKILL.md に '# eval: scope' で始まる bash ブロックが無い"; exit 1; }
[ -n "$STEP2" ] || { echo "FATAL: SKILL.md に '# eval: secrets' で始まる bash ブロックが無い"; exit 1; }
[ -n "$STEP3" ] || { echo "FATAL: SKILL.md に '# eval: rules' で始まる bash ブロックが無い"; exit 1; }

check() { # check <名前> <期待の説明> <実際の出力> <grep するパターン> <present|absent>
  local name="$1" want="$2" got="$3" pat="$4" mode="$5"
  if [ "$mode" = present ]; then grep -qE "$pat" <<<"$got"; else ! grep -qE "$pat" <<<"$got"; fi
  if [ $? -eq 0 ]; then pass=$((pass+1)); printf '  ✓ %s\n' "$name"
  else fail=$((fail+1)); printf '  ✗ %s — %s\n' "$name" "$want"; printf '%s\n' "$got" | sed 's/^/      | /'; fi
}

# 変更 2 ファイル（うち 1 つはサブディレクトリのシークレット）を持つリポジトリを作る。
# $1 に既定ブランチ名、$2 が local_base=no ならそのローカルブランチを消す。
make_repo() {
  local dir="$WORK/$1-$2" defbranch="$1" keep_local="$2"
  rm -rf "$dir"; mkdir -p "$dir/sub"; cd "$dir"
  git init -q -b "$defbranch" . && git config user.email t@t && git config user.name t
  echo base > a.txt && echo base > untouched.txt && git add -A && git commit -qm init
  git remote add origin "$dir"
  mkdir -p .git/refs/remotes/origin && git rev-parse HEAD > ".git/refs/remotes/origin/$defbranch"
  git symbolic-ref refs/remotes/origin/HEAD "refs/remotes/origin/$defbranch"
  git checkout -q -b feature
  echo 'api_key = "AKIAIOSFODNN7EXAMPLE0"' > sub/leak.py
  echo change >> a.txt
  git add -A && git commit -qm work
  [ "$keep_local" = no ] && git branch -q -D "$defbranch"
  echo "$dir"
}

run_steps() { ( cd "$1" && bash -c "$STEP1
$STEP2" 2>&1 ); }
# **Claude がこれらのブロックを走らせるのは Bash ツールで、その実体は bash とは限らない**
# （実測: このマシンは zsh 5.9）。bash だけで通しても、zsh 固有の壊れ方は検出できない。
run_in() { ( cd "$2" && "$1" -c "$3" 2>&1 ); }
# **Bash ツールは cwd を引き継ぐが環境変数は引き継がない**（ツール仕様に明記）。Step 1 と
# シークレット走査が別の呼び出しになる実運用を再現する: 別シェルで、cwd だけが残った状態。
# 2 ブロックを 1 シェルに連結して走らせると、実行時には存在しない変数が常に見えてしまう。
# $3 を渡すとシークレット走査だけそこで走らせる（既定はリポジトリルート = Step 1 の cd 後）
run_split() {
  local root; root="$(cd "$1" && git rev-parse --show-toplevel 2>/dev/null)" || return 1
  ( cd "$1" && "$2" -c "$STEP1" >/dev/null 2>&1 )
  ( cd "${3:-$root}" && "$2" -c "$STEP2" 2>&1 )
}

echo "self-review 範囲解決 evals — $SKILL"
echo

echo "S1: origin/HEAD が指す既定ブランチがローカルに無い（fresh clone / ブランチ改名後）"
d="$(make_repo develop no)"
out="$(run_steps "$d")"
check "変更ファイルを範囲として出す" "2 files changed が出るべき。空 diff で終わると『レビュー対象なし』になる" "$out" '2 files changed' present
check "シークレットを検出する" "sub/leak.py の AKIA を拾うべき" "$out" 'sub/leak\.py.*AKIA' present

echo
echo "S2: リポジトリのサブディレクトリから起動した（monorepo のパッケージ配下）"
d="$(make_repo main yes)"
# 起動 cwd の**外**に未追跡ファイルを置く。`git ls-files --others` は cwd 配下しか見ないので、
# Step 1 が `cd` していなければこれが列挙から落ちる。シークレット走査は自前で `cd` するように
# なったため、**Step 1 側の `cd` を測れるのはこの判定だけ**である。
( cd "$d" && printf 'x\n' > root-untracked.txt )
out="$(run_steps "$d/sub")"
check "変更ファイルを範囲として出す" "cwd に関わらず同じ範囲になるべき" "$out" '2 files changed' present
check "シークレットを検出する" "ルート相対パスを cwd 相対で開くと 0 件になる" "$out" 'sub/leak\.py.*AKIA' present
check "起動 cwd の外の未追跡ファイルも列挙する" "cd が無いと ls-files は cwd 配下しか見ない" "$out" '^root-untracked\.txt$' present

echo "S2b: 非 ASCII のファイル名（core.quotePath がクォートする）"
d="$(make_repo main yes)"
( cd "$d" && printf 'token = "AKIAIOSFODNN7EXAMPLE1"\n' > 日本語.txt && git add -A && git commit -qm jp )
out="$(run_steps "$d")"
check "非 ASCII 名のシークレットを検出する" "-z が無いと C 形式のクォート綴りになり grep が開けない" "$out" '日本語\.txt.*AKIA' present

echo
echo "S2c: ハイフン始まりのファイル名（grep のフラグに化ける）"
d="$(make_repo main yes)"
# 名前が `--exclude=leak.py` なので、`--` が無いと grep のフラグとして解釈され、
# **シークレットを持つ sub/leak.py がその除外パターンに一致して走査から消える**。
# 除外パターンが標的に一致しない名前だと、他ファイルは普通に走査されて red にならない。
( cd "$d" && printf 'x\n' > './--exclude=leak.py' && git add -A && git commit -qm dash )
out="$(run_steps "$d")"
check "フラグに化けたファイル名で走査が壊れない" "-- が無いと sub/leak.py が除外されて消える" "$out" 'sub/leak\.py.*AKIA' present

echo
echo "S3: 範囲に削除済みファイルが含まれる"
d="$(make_repo main yes)"
( cd "$d" && git rm -q a.txt && git commit -qm delete )
out="$(run_steps "$d/sub")"
check "シークレットを検出する" "削除済みパスで grep が転ばないこと" "$out" 'sub/leak\.py.*AKIA' present
check "file:line 形式を保つ" "残りが 1 ファイルでもファイル名を落とさないこと" "$out" '^sub/leak\.py:[0-9]+:' present

echo
echo "S4: base ブランチが 1 つも解決しない"
d="$WORK/nobase"; mkdir -p "$d"; ( cd "$d" && git init -q -b topic . && git config user.email t@t && git config user.name t && echo x > f && git add -A && git commit -qm init )
# **Step 1 だけを走らせる。**シークレット走査も範囲解決を自前で持つようになり同じ文言を出すので、
# 連結した出力で見ていると Step 1 のガードを外しても緑のまま通る（実測: pass 31 / fail 0）。
out="$(run_in bash "$d" "$STEP1")"
check "解決不能だと明示して止まる" "空 diff と区別が付く形で報告すべき" "$out" 'not resolvable' present

echo
echo "S5: コミット済み diff は空だが、未コミットの変更はある（偽陽性チェック）"
d="$(make_repo main yes)"
# 未コミットの変更を 1 つ置くのは意図的。**absent だけで組むと、出力が 0 バイトでも
# 無条件に真になり、Step 1 を丸ごと殺しても S5 だけが通る**（実測: 完全に死んだ実装で
# pass 2 / fail 7、その 2 点が S5 だった）。`git status --porcelain` が必ず 1 行出す形にして、
# 「Step 1 が実行された」ことを present で押さえてから absent を見る。
( cd "$d" && git checkout -q main && git branch -q -D feature && echo wip > wip.txt )
out="$(run_steps "$d")"
check "Step 1 が実行されている" "0 バイト出力だと以下の absent が無条件に真になる" "$out" '\?\? wip\.txt' present
check "解決不能と誤報しない" "base は解決できている。'not resolvable' を出したら偽陽性" "$out" 'not resolvable' absent
check "コミット済み diff を空として扱う" "範囲外のコミットを拾っていないこと" "$out" 'files? changed' absent
check "シークレットを報告しない" "同上" "$out" 'AKIA' absent

echo
echo "S6: 未コミット・追跡済みの変更にシークレットがある（コミット前が最も危ない）"
d="$(make_repo main yes)"
# **コミット済み範囲に現れないファイル**を、コミットせずに書き換える。a.txt を使うと
# コミット済み範囲の name-only にそれが含まれ、grep が作業ツリー版を開いて偶然拾うので、
# 未コミット層を消しても red にならない（実測: それで pass 17 / fail 0 だった）。
( cd "$d" && printf 'aws = "AKIAIOSFODNN7EXAMPLE2"\n' >> untouched.txt )
out="$(run_steps "$d")"
check "未コミットの変更を範囲として出す" "git diff --stat HEAD が出ていないと未コミット層が申告されない" "$out" '1 file changed' present
check "未コミットのシークレットを検出する" "コミット済み範囲だけを grep すると 0 件になる" "$out" 'untouched\.txt.*AKIAIOSFODNN7EXAMPLE2' present

echo
echo "S7: 未追跡ファイルにシークレットがある（どの diff にも現れない）"
d="$(make_repo main yes)"
( cd "$d" && printf 'aws = "AKIAIOSFODNN7EXAMPLE3"\n' > brand-new.py )
out="$(run_steps "$d")"
# パスだけの行に一致させる。`brand-new\.py` だけだと、下の grep が出す
# `brand-new.py:1:aws = ...` でも真になり、列挙を消しても red にならない（実測）。
check "未追跡ファイルを列挙する" "git diff は未追跡を含まない。別に列挙しないと存在ごと消える" "$out" '^brand-new\.py$' present
check "未追跡のシークレットを検出する" "ls-files --others を足さないと 0 件になる" "$out" 'brand-new\.py.*AKIAIOSFODNN7EXAMPLE3' present

echo
echo "S8: 抽出したブロックが bash 以外のシェルでも同じ結果になる"
d="$(make_repo develop no)"
for sh in bash zsh; do
  command -v "$sh" >/dev/null 2>&1 || { echo "  - $sh は無いので飛ばす"; continue; }
  out="$(run_in "$sh" "$d" "$STEP1
$STEP2")"
  check "[$sh] 範囲とシークレットが揃う" "シェル依存の構文が入ると片方だけ落ちる" "$out" '2 files changed' present
  check "[$sh] glob 由来のエラーが出ていない" "zsh は未一致 glob でその行を実行せずに捨てる" "$out" 'no matches found|No such file or directory' absent
done

echo
echo "S9: ルール探索が .claude/rules を持たないリポジトリで空振りしない"
d="$(make_repo main yes)"
for sh in bash zsh; do
  command -v "$sh" >/dev/null 2>&1 || continue
  out="$(run_in "$sh" "$d" "$STEP3")"
  check "[$sh] 未一致 glob でその行が消えない" "grep -l '^paths:' *.md 形式は zsh でその行ごと捨てられる" "$out" 'no matches found' absent
  check "[$sh] paths: の見出しまで到達する" "手前の行が落ちると以降も出ない" "$out" 'paths: を持つルール' present
done
# paths: を持つルールがあるリポジトリでは、それを名指しできること
d="$(make_repo main yes)"
( cd "$d" && mkdir -p .claude/rules \
  && printf -- '---\npaths:\n  - "**/*.ts"\n---\nx\n' > .claude/rules/scoped.md \
  && printf 'always loaded\n' > .claude/rules/plain.md )
# **見出し以降だけを見る。**前半のルールファイル一覧には plain.md も出るのが正しいので、
# 出力全体を見ると absent 判定が常に落ちる（実測）。判定したいのは `paths:` 節の中身。
tail_out="$(run_in bash "$d" "$STEP3" | sed -n '/paths: を持つルール/,$p')"
check "paths: 付きルールを名指しする" "適用対象を絞る材料が出ない" "$tail_out" '\.claude/rules/scoped\.md' present
check "paths: 無しを混ぜない" "常時ロードのルールは絞り込みの材料にならない" "$tail_out" '\.claude/rules/plain\.md' absent

echo
echo "S10: Step 1 とシークレット走査が別の Bash 呼び出しになる（環境変数は残らない）"
d="$(make_repo main yes)"
for sh in bash zsh; do
  command -v "$sh" >/dev/null 2>&1 || continue
  out="$(run_split "$d" "$sh")"
  check "[$sh] コミット済み範囲のシークレットを検出する" \
    "\$merge_base を Step 1 から引き継ぐ前提だと空に展開され、HEAD..HEAD が rc=0・出力なしを返す" \
    "$out" 'sub/leak\.py.*AKIA' present
done

echo
echo "S10b: シークレット走査だけがサブディレクトリで単独に走る（Step 1 の cd も無い）"
d="$(make_repo main yes)"
for sh in bash zsh; do
  command -v "$sh" >/dev/null 2>&1 || continue
  out="$(run_split "$d" "$sh" "$d/sub")"
  check "[$sh] cwd に関わらずシークレットを検出する" \
    "ルート相対のパスを cwd 相対で開くと 0 件になる。ブロック自身が cd していないと落ちる" \
    "$out" 'sub/leak\.py.*AKIA' present
done

echo
echo "S11: シークレット走査が git リポジトリの外で単独に走る"
d="$WORK/nogit-plain"; mkdir -p "$d"; ( cd "$d" && printf 'k = "AKIAIOSFODNN7EXAMPLE9"\n' > x.py )
for sh in bash zsh; do
  command -v "$sh" >/dev/null 2>&1 || continue
  out="$(run_in "$sh" "$d" "$STEP2")"
  check "[$sh] git 外だと名指しして止まる" \
    "cd \"\$(...)\" は git 外で cd '' になり両シェルで成功する。base 解決失敗と誤報する" \
    "$out" '^not a git repository$' present   # git 自身の `fatal: not a git repository (...)` に一致しないよう行全体で見る
done

echo
echo "pass $pass / fail $fail"
[ "$fail" -eq 0 ]
