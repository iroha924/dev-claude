#!/usr/bin/env bash
# SKILL.md の Step 1 / Step 2 の bash ブロックを**そのまま取り出して**実行し、
# 範囲解決とシークレット走査が黙って空振りする形に当てる。
#
# ブロックの写しを持たないので、SKILL.md を書き換えれば次回は新しい版が試される。
# 使い方と判定は how-to-run.md を参照。
set -uo pipefail

SKILL="$(cd "$(dirname "$0")/.." && pwd)/SKILL.md"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
pass=0; fail=0

# SKILL.md の N 番目の ```bash ブロックを取り出す
block() { awk -v want="$1" '/^```bash$/ {n++; if (n==want) {inb=1; next}} inb && /^```$/ {exit} inb {print}' "$SKILL"; }
STEP1="$(block 1)"
STEP2="$(block 2)"
[ -n "$STEP1" ] || { echo "FATAL: SKILL.md から Step 1 の bash ブロックを取り出せない"; exit 1; }
[ -n "$STEP2" ] || { echo "FATAL: SKILL.md から Step 2 の bash ブロックを取り出せない"; exit 1; }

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
  echo base > a.txt && git add -A && git commit -qm init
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
out="$(run_steps "$d/sub")"
check "変更ファイルを範囲として出す" "cwd に関わらず同じ範囲になるべき" "$out" '2 files changed' present
check "シークレットを検出する" "ルート相対パスを cwd 相対で開くと 0 件になる" "$out" 'sub/leak\.py.*AKIA' present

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
out="$(run_steps "$d")"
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
echo "pass $pass / fail $fail"
[ "$fail" -eq 0 ]
