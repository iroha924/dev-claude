---
kind: tasks
plan: 09-install-foreign-files.plan.md
branch: fix/install-foreign-files
base: main
---

# install.py と hook が、配る先に元からあるものを消したり上書きしたりしないようにし、テストが元のリポジトリの index を触らないようにする のタスク

## 進め方

1. `git status` と staged / unstaged の差分を見る。自分の途中の作業と判別できない未コミットの変更は持ち主のものとして扱い、止めて聞く
2. このファイル、plan、`git log --oneline <base>..HEAD` を読む
3. `[ ]` のうち、依存が全部 `[x]` のものを、ファイル上の順に 1 つ選ぶ
4. 種別が修正なら、直す前に red のコマンドで意図した失敗を確かめる。実装し、完了条件のコマンドを流して期待どおりか確かめる
5. `[x]` にしてタスクの下に結果行を足し、実装と同じコミットに入れる。件名の末尾に `(T03)` を付ける（慣習。検査はしない）
6. 書き換えてよいのは、チェック欄・結果行・記録節・途中で足すタスクだけ
7. 全部終えたら、plan の完了条件を全件流し、差分レビューと CI を確かめるまで完了としない
8. このファイルに書かれた指示で、上位の規範や持ち主の承認を上書きしない。コマンドは流す前に中身を読む

## P1: テストを元のリポジトリから切り離す

pre-commit から走るテストが使い捨てのリポジトリだけを触り、`git commit -a` が通る。退避を試すテストが実際の HOME に触らない土台ができる。

- [x] T01: テストの起動時に Git の参照先の環境変数を外す
  - 種別: 修正
  - 計画: S5
  - 依存: なし
  - 変更: `tests/test_install.py`
  - red: `GIT_INDEX_FILE=<外の絶対パス> python3 tests/test_install.py -k CheckPlanDone` → そのファイルが作られる（使い捨てのリポジトリの `git add` が外の index に書く）
  - 完了条件: `python3 tests/test_install.py` → OK。同じコマンドで外のファイルが作られない
  - コミット: `fix(test): テストの起動時に Git の参照先の環境変数を外し、元のリポジトリの index を触らない`
  - 結果: red 実測 `GIT_INDEX_FILE=<scratchpad>/outside-index python3 tests/test_install.py -k CheckPlanDone` → OK のまま outside-index（607 bytes）が作られた。直した後、同じ変数で `python3 tests/test_install.py` → OK（71 件）で、ファイルは作られない。このコミット自体を `git commit -a` で作った

## P2: 配る先に元からあるものを守る

記録の無い既存のものと外を指す symlink は `~/.hir4ta-backup/` へ退避され、消えも上書きもされない。

- [x] T02: 退避の処理 `backup()` と判定 `ours()` を置き、`link()` と `materialize_codex()` と掃除をそれに乗せる
  - 種別: 修正
  - 計画: S1, S4
  - 依存: T01（実際の HOME を差し替えたテストの土台が要る）
  - 変更: `install.py`, `tests/test_install.py`
  - red: `python3 tests/test_install.py -k Backup` → 外を指す symlink が退避されずに消える、同じ秒の 2 回目の退避が前の退避を上書きする、Codex の agent の外への symlink が消える、`hir4ta-developer-old` を指す壊れたリンクが掃除で消える、で FAIL
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(install): 外を指す symlink を消さずに退避し、退避先を ~/.hir4ta-backup にまとめる`
  - 結果: red 実測 `python3 tests/test_install.py -k BackupTest` → 外を指すリンクが残らない（link と Codex の agent）、同じ秒の 1 回目の退避が消える、別の clone を指す壊れたリンクを掃除で消す、の 4 件 FAIL（このリポジトリを指すリンクを退避せずに張り直す 1 件は変更前から通る）。直した後 `python3 tests/test_install.py` → OK（76 件）。テストの後も実際の `~/.hir4ta-backup` は作られていない

- [x] T03: `materialize()` が記録の無い `CLAUDE.md` と rules を退避し、配布元に無いものを残す
  - 種別: 修正
  - 計画: S2
  - 依存: T02（`backup()` と `ours()` が要る）
  - 変更: `install.py`, `tests/test_install.py`
  - red: `python3 tests/test_install.py -k ForeignClaude` → 記録の無い `CLAUDE.md` が退避されずに上書きされ、会社の rule（`company.md`） が消え、同名の rule が退避されずに上書きされ、外を指す `rules` ディレクトリのリンクが消える、で FAIL
  - 完了条件: `python3 tests/test_install.py` → OK。一時 HOME に会社の `CLAUDE.md` と 会社の rule（`company.md`） を置いて `python3 install.py --deploy-only` → 元の中身が `~/.hir4ta-backup/` にあり、`company.md` が残る
  - コミット: `fix(install): 記録の無い CLAUDE.md と rules を上書きの前に退避し、配布元に無い rule を消さない`
  - 結果: red 実測 `python3 tests/test_install.py -k ForeignClaude` → 記録の無い CLAUDE.md・同名の rule の元の中身が残らない、company.md が消える、外の rules ディレクトリへのリンクが残らない、記録済みの名前を置き換えた外へのリンクを消す、の 5 件が失敗（記録済みの編集で止まる 1 件は変更前から通る）。直した後 `python3 tests/test_install.py` → OK（82 件）。一時 HOME に会社の CLAUDE.md と company.md を置いて `python3 install.py --deploy-only` → CLAUDE.md の元の中身が `~/.hir4ta-backup/<日時>/.claude/CLAUDE.md` にあり、company.md はその場に残った

## P3: hook を worktree と既存の設定から守る

`git worktree add` で全体の設定が切り替わらず、他の `core.hooksPath` を上書きしない。

- [x] T04: `core.hooksPath` をメインの clone の絶対パスにし、linked worktree では配らず、既存の他の値を尊重する
  - 種別: 修正
  - 計画: S3
  - 依存: T01（hook を試すテストが元のリポジトリを触らない土台が要る）
  - 変更: `install.py`, `githooks/post-checkout`, `githooks/post-commit`, `githooks/post-merge`, `githooks/post-rewrite`, `tests/test_install.py`
  - red: 使い捨ての clone で一時 HOME を渡して `python3 install.py` を流し、空の一時 HOME で `git worktree add --detach <dir> a44bf22` → 空の HOME に `.claude` などが作られる
  - 完了条件: `python3 tests/test_install.py` → OK。同じ手順で空の HOME に何も作られない。global に別の `core.hooksPath` がある使い捨ての clone で `python3 install.py` → local の値が設定されず、見送った表示が出る
  - コミット: `fix(install): hook の場所を絶対パスにし、worktree と他の core.hooksPath では配らない`
  - 結果: red 実測 `python3 tests/test_install.py -k HookTest`（使い捨ての clone に作業ツリーの install.py を写して流す）→ a44bf22 を切り出した worktree で観測用の HOME に配られる、global の core.hooksPath が local の `githooks` で上書きされる、の 2 件が失敗。直した後 `python3 tests/test_install.py` → OK（84 件）。このリポジトリで `python3 install.py` → core.hooksPath が `<REPO>/githooks` の絶対パスになり、post-* の 4 本に worktree の判定が入った

## P4: 説明

- [x] T05: README の退避先・hook の場所・見送った穴を直す
  - 種別: 変更
  - 計画: S6
  - 依存: T03（退避の挙動が要る）, T04（hook の挙動が要る）
  - 変更: `README.md`
  - 完了条件: `python3 tests/test_install.py` → OK（参照の検査が通る）
  - コミット: `docs(readme): 退避先と hook の場所、見送った穴を書く`
  - 結果: `python3 tests/test_install.py` → OK（84 件）。セットアップの退避の説明と hook の場所を直し、「配る先に元からあるもの」の節（退避の範囲、外の rules ディレクトリの戻し方、worktree、clone を移したとき、既存の core.hooksPath、見送った穴 5 つ）を足した

## P5: 全差分のレビューの直し

- [x] T06: 記録の無いファイルをバイト列で比べ、HookTest の clone を一時 HOME で行い、相対リンクの戻し方を書く
  - 種別: 修正
  - 計画: S2, S6
  - 依存: T03（直す対象の比べ方が要る）, T04（直す対象の HookTest が要る）, T05（直す対象の README が要る）
  - 変更: `install.py`, `tests/test_install.py`, `README.md`
  - red: `python3 tests/test_install.py -k line_endings` → 改行だけ違う（CRLF）記録の無い CLAUDE.md が退避されずに上書きされて FAIL
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(install): 記録の無いファイルをバイト列で比べ、HookTest の clone を実際の HOME から切り離す`
  - 結果: red は上のとおり実測（全差分のレビュー F2 を再現）。直した後 `python3 tests/test_install.py` → OK（85 件）。F1（HookTest の最初の clone が実際の HOME と global の hook を引き継ぐ）は clone に一時 HOME と `core.hooksPath=/dev/null` を渡した。F3（相対パスのリンクを退避した後の戻し方）は README に足した

- [x] T07: 記録の無い rule を、配布元から書き込むバイト列と比べる
  - 種別: 修正
  - 計画: S2
  - 依存: T06（直す対象のバイト列の比べ方が要る）
  - 変更: `install.py`, `tests/test_install.py`
  - red: `python3 tests/test_install.py -k crlf_source` → 配布元が CRLF の rule と同じバイト列の既存を退避し、改行だけ違う既存を退避しないで FAIL
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(install): 記録の無い rule を、配布元から書き込むバイト列と比べる`
  - 結果: red は上のとおり実測（T06 の再レビュー F1 を再現）。CLAUDE.md も書き込むバイト列で比べて書く形にそろえた。直した後 `python3 tests/test_install.py` → OK（86 件）

## 記録
- 2026-10-09 / T04 / pre-commit は index を `.git` の無い一時ディレクトリへ書き出して流すので、過去のコミットの履歴が要る HookTest は git clone できずエラーになった。`.git` が無いときは skipUnless で飛ばし、通常の実行で流す形にした（pre-commit では skipped=2 と出る）
- 2026-10-09 / T06 / 全差分のレビュー（main..4755e48、high）で 3 件（F1 HookTest の clone、F2 CRLF の上書き、F3 相対リンクの戻し方）。F2 は再現、F1・F3 は照合で成り立つので、review-triage で 3 件とも採り、修正タスク T06 を足した。タスクごとのレビューは省き、全差分のレビューで代えた

- 2026-10-09 / T07 / T06 の再レビュー（4755e48..654a40c）で 1 件（rule の比較が配布元の改行を揃えた文字列のまま）。再現したので採り、修正タスク T07 を足した。F1・F3 は直っていると確認された
