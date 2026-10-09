---
kind: plan
status: approved
codex_session: 01a11ff3-ec68-7b90-b49d-0a0204e7c507
codex_rounds: 4
approved_at: 2026-10-09
---

# install.py と hook が、配る先に元からあるものを消したり上書きしたりしないようにし、テストが元のリポジトリの index を触らないようにする

## 要点

- Claude 側の `CLAUDE.md` と `rules/*.md` は、manifest に記録した自分の配布物だけを上書き・削除する。記録の無い既存のもの（会社や他のツールが置いたもの、symlink）は、上書きの前に退避し、削除しない
- 退避の処理を 1 つにまとめ、退避先を `~/.hir4ta-backup/<日時>/` に移す。名前の衝突で前の退避を上書きしない。このリポジトリの外を指す既存の symlink も、消さずに退避する
- `core.hooksPath` をメインの clone の `githooks` の絶対パスにし、post-* の hook は linked worktree の中では配らない（bisect や Claude の worktree で全体の設定が切り替わるのを止める。過去のコミットの worktree でも効く）。自分のもの以外の `core.hooksPath` が既にあれば hook を入れない
- 壊れたリンクの掃除は、リンク先がこのリポジトリの中にあるかをパスの区切りで判定する
- テストは起動時に Git の参照先の環境変数を外し、pre-commit から走っても使い捨てのリポジトリだけを触る（`git commit -a` が通るようになる）
- 変えないもの: 配るものとその置き場所、`--force` の意味、manifest の形式、見送る穴（「対象外」）

## 持ち主の決定

- `install.py` が、自分で配っていない既存の `~/.claude` の `CLAUDE.md` を退避せずに上書きし、rules を消す件は、今直す
- 他にも新しい穴が無いかを探して、あれば直す（議論の対象は、どれを今直すか）

## 目的

- manifest の無い、または記録の無い既存の `~/.claude/CLAUDE.md` と、実ディレクトリの `~/.claude/rules/*.md` がある HOME で `install.py` を流しても、元の内容が `~/.hir4ta-backup/` に残り、配布元に無い rule はその場に残る
- `~/.claude/rules` 自体が外のディレクトリへの symlink なら、リンクごと `~/.hir4ta-backup/` へ移り、参照先は変わらない。その中の rule は以後読み込まれなくなる（戻し方は README）
- このリポジトリの外を指す既存の symlink は、置き換える前に `~/.hir4ta-backup/` へ移される
- `git worktree add` をしても、過去のコミット（hook に worktree の判定が無いもの）を切り出しても、`~/.claude`・`~/.codex`・`~/.agents` は変わらない
- 自分のもの以外の `core.hooksPath`（global を含む）がある PC では、`install.py` はそれを変えない
- このリポジトリで `git commit -a` が通る

## 対象外

- 見送る穴（Codex の調査の ID）。起きる条件が今の使い方ではまれで、塞ぐ費用が大きい。README に見送った理由を 1 行ずつ残す
  - F2: `~/.codex/agents` などの親ディレクトリ自体が別の clone への symlink（以前の配り方の名残。今の PC には無い）
  - F5 のうち複数の clone: 2 つの clone の両方に hook を入れると、最後に commit した方へ配布元が切り替わる
  - F9: hook を毎回生成し直すので、`githooks/` の手元の未コミットの編集を上書きする
  - F11: 途中で中止しても、それまでに配った分は戻らない
- ハードリンクの扱い（F1 の一部）と、manifest 自身が symlink のとき

## 前提

- `materialize()`（`install.py:128-173`）: `check_local_edits` は manifest に記録した名前しか見ない。manifest が無い・壊れている・記録が無いと、`CLAUDE.md` は `write_text` で上書きされ（150 行）、配布元に無い `rules/*.md` は全部消され（160-164 行）、同名の既存 rule は `copyfile` で上書きされる（168 行。symlink ならリンク先へ書く）
  - 実測 2026-10-09: 一時 HOME に会社の `CLAUDE.md` と 会社の rule（`company.md`） を置いて `--deploy-only` → `CLAUDE.md` は退避なしで上書き、`company.md` は「編集元から消えている」として削除
- `materialize_codex()`（`install.py:209-255`）は記録の無い既存の同名の実ファイルを `.bak-<日時>` へ退避してから置く（245-248 行）が、既存の symlink は記録の有無によらず `unlink` する（243 行）。Claude 側には退避が無い
- `link()`（`install.py:74-86`）は別の参照先の symlink を退避せず `unlink` し、実ファイル・ディレクトリは同じディレクトリの `<名前>.bak-<秒>` へ移す。退避名の衝突を確かめない（Codex の調査 F7: `shutil.move` は同じファイルシステムで既存の退避を置き換える）。スキルのディレクトリを退避すると `~/.claude/skills/<名前>.bak-<秒>/SKILL.md` が残り、ホストがスキルとして読む可能性がある（未検証）
- hook（`install.py:272-287`）は `$(git rev-parse --show-toplevel)/install.py --deploy-only` を流す。`core.hooksPath=githooks` は相対で、hook を走らせる作業ツリーのルート基準に解決される（https://git-scm.com/docs/git-config#Documentation/git-config.txt-corehooksPath ）。linked worktree では、切り出したコミットの `githooks/` が使われるので、判定を足しても過去のコミットの worktree には効かない
- `install_git_hooks()`（`install.py:303-306`）は既存の `core.hooksPath` を読まずに local へ設定する。この PC の値は local の `githooks` だけで、global には無い（2026-10-09）
  - 実測 2026-10-09: 一時 HOME で `git worktree add --detach <dir> a44bf22` → post-checkout が走り、`~/.claude/settings.json` と `~/.agents/skills/*` が worktree の中を指した
- `prune_broken_links()`（`install.py:376-396`）は `str(REPO) in os.readlink(entry)` で判定する。`hir4ta-developer-old/...` のような別の clone も巻き込む（Codex の調査 F6）
- pre-commit の中のテスト: Git は hook に `GIT_INDEX_FILE` を渡す。`git commit -a` では元のリポジトリの `.git/index.lock` の絶対パスになる。`tests/test_install.py` の使い捨てのリポジトリでの `git add`（1142 行付近、`check_plan.py` の `git -C`）がそれを引き継ぐ
  - 実測 2026-10-09: 使い捨ての clone で `git commit -a` → `error: invalid object ... for '.claude/plans/2026/09/27-example.plan.md'` で commit が失敗（元の index は壊れていない）。通常の `git commit` では `GIT_INDEX_FILE=.git/index`（相対）なので起きない
  - Git は外のリポジトリを触る前にこれらの変数を外すよう求めている（https://git-scm.com/docs/githooks ）。外す対象の一覧は `git rev-parse --local-env-vars` で取れる
- macOS の `python3` は 3.9（`tests` と `install.py` はこれで動く必要がある）

## 方針

1. 退避の処理 `backup(path)` を 1 つ置く
   - 退避先の根は module の定数 `BACKUP_ROOT = HOME / ".hir4ta-backup"`（テストで差し替える）。その下の `<YYYYmmdd-HHMMSS>[-<n>]/<HOME からの相対パス>`（HOME の外なら絶対パスの先頭の `/` を外したもの）。1 回の実行で 1 つのディレクトリを使い、作るときに既存と衝突したら `-<n>` を足す
   - `shutil.move` で移す（symlink はリンクそのものを移し、参照先は触らない）。表示は `退避 : <元> -> <退避先>`
   - 「このリポジトリのもの」の判定 `ours(link)`: symlink の参照先を、リンクのあるディレクトリ基準で絶対パスにし、`REPO` と同じか配下か（パスの区切りで比較）
2. `link()`: 既存が symlink で `ours` なら今までどおり張り直す。`ours` でない symlink と、実ファイル・ディレクトリは `backup()` してから張る（今の `.bak-<秒>` を置き換える）
3. `materialize()`（Claude）:
   - `CLAUDE.md` と `rules` ディレクトリ: 既存が `ours` でない symlink なら `backup()`（リンクごと移す）
   - `CLAUDE.md` の実ファイル: manifest に記録が無く、中身が今回書くものと違うなら `backup()` してから書く。記録があるものは今までどおり（編集があれば止まる、`--force` で捨てる）
   - `rules/*.md`: 既存が symlink なら、編集の検査にも削除にも使わない。配布元に同名があれば `backup()` してから置き、無ければ残して manifest から外す。実ファイルは、配布元に無いものを manifest に記録があるときだけ消し、配布元にあって記録が無く中身が違うものは `backup()` してから置く
4. `materialize_codex()`: 同名の既存が `ours` でない symlink なら `backup()` してから置く。`.bak-<秒>` の退避を `backup()` に置き換える。記録済みの名前が後から symlink に置き換わっていて、配布元に同名が無ければ、削除にも使わず残して manifest から外す
5. hook:
   - `install_git_hooks()` は `core.hooksPath` を `<REPO>/githooks` の絶対パスで local に設定する。設定する前に `git config --get core.hooksPath`（global を含む有効な値）を読み、未設定・`githooks`・`<REPO>/githooks` のどれでもなければ、hook を入れずに理由を表示して進む
   - post-* の 4 本の先頭で、linked worktree なら何もせず終わる（`[ "$(git rev-parse --git-dir)" = "$(git rev-parse --git-common-dir)" ] || exit 0`）。pre-commit は変えない
   - clone を別の場所へ動かすと、古い絶対パスの `core.hooksPath` が残り、post-* の配布も pre-commit の検査も走らなくなる。移した後は `git config --unset core.hooksPath` で外してから `install.py` を流し直す、と README に書く（自動の判定は足さない）
6. `prune_broken_links()`: `ours` で判定する
7. `tests/test_install.py`: 読み込んだ直後に `git rev-parse --local-env-vars` の変数を `os.environ` から外す。`link()` や `backup()` を呼ぶテストは `BACKUP_ROOT` と `HOME` を一時ディレクトリへ差し替え、実際の HOME へ退避しようとしたら落ちる
8. テスト（それぞれ直す前に意図した理由で落ちることを確かめる）
   - 記録の無い `CLAUDE.md` と 会社の rule（`company.md`） と同名の rule がある HOME で `--deploy-only` → `CLAUDE.md` と同名の rule の元の中身が退避先にあり、`company.md` は残る
   - `rules` ディレクトリ自体・同名の rule・Codex の agent が外を指す symlink → リンクが退避先へ移り、参照先の中身は変わらない
   - 同じ秒に 2 回退避しても前の退避が残る
   - 使い捨ての clone で hook を入れ、判定の無い過去のコミットを `git worktree add` → 一時 HOME が変わらない
   - 自分のもの以外の `core.hooksPath` がある → 値が変わらず、hook の導入を見送った表示が出る
   - `hir4ta-developer-old` を指す壊れたリンクは掃除で消えない
   - `GIT_INDEX_FILE` を外の絶対パスにしてテストを流しても、そのファイルが作られない
9. README: セットアップの退避の説明を `~/.hir4ta-backup/` に直し、hook の場所（絶対パス、worktree では配らない、clone を動かしたら `core.hooksPath` を外して流し直す、既存の `core.hooksPath` があれば入れない）、外の rules ディレクトリへのリンクを退避したときの戻し方と、見送った穴を 1 行ずつ書く

## 採った案と棄却した案

- 採用: 記録の無い既存のものは退避して進む。棄却: 止めて持ち主に聞く（hook の中で止まると pull や commit のたびに失敗する）
- 採用: 退避先を `~/.hir4ta-backup/` にまとめる。棄却: 今の同じディレクトリの `.bak-<秒>`（衝突する、スキルとして読まれうる）
- 採用: hook の場所をメインの clone の絶対パスにし、linked worktree で何もしない。棄却: 相対のまま判定だけ足す（過去のコミットの worktree には古い hook が走る）、manifest に配布元を記録して乗り換えを止める（複数の clone も塞げるが、manifest の形式を変える）
- 採用: 外を指す symlink はリンクごと退避して進む。棄却: 止めて持ち主に聞く（hook の中で止まると pull や commit のたびに失敗する）
- 採用: 自分のもの以外の `core.hooksPath` があれば hook を入れない。棄却: 既存の hook とつなぐ（費用が大きい）、確かめずに上書きする（今の挙動）
- 採用: テストの起動時に Git の変数を外す。棄却: pre-commit で外す（index を書き出す `git checkout-index` には要る）

## 手順

- S1: `backup()` と、`link()`・`materialize_codex()` の置き換え、外を指す symlink の退避
- S2: `materialize()` の記録の無い `CLAUDE.md` と rules の保護
- S3: hook の場所の絶対パス化、linked worktree の判定、既存の `core.hooksPath` の尊重
- S4: `prune_broken_links()` の判定
- S5: テストの Git の環境変数
- S6: README

## 完了条件

- A1: `python3 tests/test_install.py` → OK。S1〜S5 の新しい検査は、直す前のコードで意図した理由で落ちたことを記録してある
- A2: 一時 HOME に会社の `CLAUDE.md` と 会社の rule（`company.md`） を置いて `python3 install.py --deploy-only` → `CLAUDE.md` の元の中身が `~/.hir4ta-backup/` にあり、会社の rule（`company.md`） が残る
- A3: 使い捨ての clone で、導入用の一時 HOME を渡して `python3 install.py` を流して hook を入れ、空の観測用の一時 HOME を渡して、判定の無い過去のコミットを `git worktree add --detach <dir> a44bf22` → 観測用の HOME に何も作られない
- A4: このリポジトリの変更を含む使い捨ての clone で、同じ一時 HOME を渡して `python3 install.py` を流して hook を入れ、ファイルを変えて `git commit -a` → commit が通り、実際の HOME は変わらない
- A5: この PC で `python3 install.py --deploy-only` → `~/.hir4ta-backup/` に何も作られず、配置が変わらない（既存の配布物はすべて自分のものと判定される）

## リスク

- 退避が増えて `~/.hir4ta-backup/` が溜まる → 消すのは持ち主。README に書く
- 自分の配布物を記録の無いものと誤判定して、毎回退避する → A5 で確かめる。起きたら判定を直す
- linked worktree で hook を止めるので、worktree で設定を直して commit しても配られない → main の clone で pull か checkout したときに配られる。README に書く

## 未解決

なし

## 変更履歴
