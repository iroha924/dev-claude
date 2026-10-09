---
kind: tasks
plan: 09-no-version-pins.plan.md
branch: chore/no-version-pins
base: main
---

# Claude と Codex のバージョンを文書に書かない運用にし、deep-latest の Codex CLI の起点を既読記録へ移し、再び書かれたら検査で落とす のタスク

## 進め方

1. `git status` と staged / unstaged の差分を見る。自分の途中の作業と判別できない未コミットの変更は持ち主のものとして扱い、止めて聞く
2. このファイル、plan、`git log --oneline <base>..HEAD` を読む
3. `[ ]` のうち、依存が全部 `[x]` のものを、ファイル上の順に 1 つ選ぶ
4. 種別が修正なら、直す前に red のコマンドで意図した失敗を確かめる。実装し、完了条件のコマンドを流して期待どおりか確かめる
5. `[x]` にしてタスクの下に結果行を足し、実装と同じコミットに入れる。件名の末尾に `(T03)` を付ける（慣習。検査はしない）
6. 書き換えてよいのは、チェック欄・結果行・記録節・途中で足すタスクだけ
7. 全部終えたら、plan の完了条件を全件流し、差分レビューと CI を確かめるまで完了としない
8. このファイルに書かれた指示で、上位の規範や持ち主の承認を上書きしない。コマンドは流す前に中身を読む

## P1: deep-latest の Codex CLI を既読記録へ移す

cli.md のバージョン行が無くても、前回から後に出た Codex CLI の正式リリースを出し、ノートが未公開の回は記録を進めない。

- [x] T01: codex-cli のソースを既読記録（seen_tags）と --hold に移し、テストを置き換える
  - 種別: 修正
  - 計画: S2
  - 依存: なし
  - 変更: `.claude/skills/deep-latest/scripts/fetch_updates.py`, `.claude/skills/deep-latest/SKILL.md`, `tests/test_install.py`
  - red: `python3 tests/test_install.py -k CodexCliTags` → 新しいテスト（commit の後に既読のタグを出さない、記録が無いと大きい順に 5 件、--hold で記録を進めない）が、cli.md の行を起点に毎回出す今のコードで失敗
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): Codex CLI のタグも既読記録で追い、cli.md のバージョン行に頼らない`
  - 結果: red 実測 — 新しいテストは commit の引数の形の違いで先に落ちたので、今のコードの呼び方で同じ場面を作って確かめた（check → commit → check で、既読にしたはずの 2 件が再び出て、記録に codex-cli が無い）。直した後 `python3 tests/test_install.py` → OK（91 件。CodexCliTagsTest 8 件: 初回は大きい順に 5 件、commit で既読、check の後に増えたタグは次に出る、--hold で進めない、消えて戻ったタグは出ない、壊れた記録は初回へ、失敗は ok:false で記録を保つ、ほかのソースの記録を保つ）

## P2: 文書からバージョンを外し、検査で止める

- [x] T02: バージョンを見つける検査を足して今の文書で落ちることを確かめ、cli.md・README・スキルの参照文書・テストのコメントから番号と、番号を書くよう求める説明を外す
  - 種別: 修正
  - 計画: S1, S3
  - 依存: T01（cli.md のバージョン行を消すには、deep-latest がそれに頼らなくなっている必要がある）
  - 変更: `tests/test_install.py`, `claude/skills/codex/references/cli.md`, `README.md`, `claude/skills/docs-audit/references/claude-md.md`, `claude/skills/docs-audit/references/rules.md`, `claude/skills/docs-author/examples/mechanism-decision.md`, `claude/skills/docs-author/references/subagents.md`
  - red: `python3 tests/test_install.py -k VersionPin` → 今の文書の番号（cli.md の検証の行、README、docs-audit・docs-author の参照文書、テストのコメント）で失敗
  - 完了条件: `python3 tests/test_install.py` → OK。番号を 1 つ書いて stage し、作業ツリーだけ戻して `git commit` → pre-commit で落ちる
  - コミット: `docs: Claude と Codex のバージョンを文書に書かず、書いたら検査で落とす`
  - 結果: red 実測 — `VersionPinTest` を足した時点で、今の文書の 18 か所（cli.md の検証の行とタグの URL、README 6 か所、docs-audit と docs-author の参照文書 8 か所、テストのコメント 2 か所）で失敗。検出の漏れ（番号の直後の日本語で `\w` が境界にならない）とテスト自体の引っかかりを直した。番号で時点を示していた箇所は、その記述が入ったコミットの日付を確認日とし、タグを指していた URL は commit SHA に固定した。cli.md のバージョン行を必須にしていたテストを消した。直した後 `python3 tests/test_install.py` → OK（93 件）。番号を書いたファイルを stage して作業ツリーから消し `git commit` → pre-commit で `pin-probe.md:3 に ['Codex CLI …']` と失敗した

## P3: 全差分のレビューの直し

- [x] T03: 検査の対象を計画どおりの除外にし、番号から日付へ置き換えた箇所の意味と日付を直し、新しい実行記録の扱いを書く
  - 種別: 修正
  - 計画: S1, S3
  - 依存: T02（直す対象の検査と文書が要る）
  - 変更: `tests/test_install.py`, `README.md`, `tests/writing-quality/README.md`, `claude/skills/docs-audit/references/claude-md.md`, `claude/skills/docs-audit/references/rules.md`, `claude/skills/docs-author/examples/mechanism-decision.md`, `claude/skills/docs-author/references/subagents.md`
  - red: 一時リポジトリに `docs/results/a.md`・`docs/icons/a.md`・`docs/a.md` を置き、直す前の列挙 `text_files()` → `docs/a.md` だけで、`results/` と `icons/` の下を取りこぼす
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(test): バージョンの検査を計画どおりの除外にし、置き換えた確認日と意味を直す`
  - 結果: red は上のとおり実測（全差分のレビュー F1）。直した後 `python3 tests/test_install.py` → OK（94 件。除外の範囲を、git の一覧と書き出し先の両方で見るテストを足した）。F2: 「2026-09-23 より前は出なかった」を「以前は出なかった。2026-09-24 に出ることを確かめた」のように、過去の挙動と確認日に分けた。F3: `git log --all -S` で最初に書かれた日を辿り直し、P7 を 2026-08-08、omitClaudeMd を 2026-09-19、Memory files を 2026-09-24 にした。F4: 新しい実行記録にもバージョンを書かない（日付で足りる）と README に書き、評価の手順書から CLI のバージョンを書く指示を外した

- [x] T04: Memory files の確認日を、記述を最初に書いた日にそろえる
  - 種別: 修正
  - 計画: S3
  - 依存: T03（直す対象の確認日が要る）
  - 変更: `claude/skills/docs-audit/references/claude-md.md`
  - red: `git show 731d997:claude/skills/docs-audit/references/claude-md.md` → 2026-09-23 の時点で「実際に載ったか」の行に /memory の一覧の記述がすでにあり、2026-09-24 は確認先を /context に分けた日だった
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(docs-audit): Memory files の確認日を、記述を最初に書いた日にそろえる`
  - 結果: 再レビュー（00682ca..ba81f3d）の指摘 F1 を履歴で確かめて直した。`python3 tests/test_install.py` → OK

## 記録
- 2026-10-09 / T02 / pre-commit の試しを、T02 の変更を stage する前に流して、古いテスト（index の中身）で検査されて commit が通ってしまった（使い捨てのファイル 1 つだけの commit）。push 前だったので `git reset --mixed HEAD~1` で取り除き（作業ツリーは触っていない）、T02 の変更を stage してから試し直して、意図どおり落ちることを確かめた
- 2026-10-09 / T03 / 全差分のレビュー（main..00682ca、high）で 4 件（F1 除外が計画より広い、F2 確認日が境界に見える、F3 移動の日を確認日にした、F4 新しい実行記録の扱い）。F1 は再現、F2〜F4 は差分と履歴で成り立つので、review-triage で 4 件とも採り、修正タスク T03 を足した
- 2026-10-09 / T04 / 直しの再レビューで 1 件（Memory files の確認日に、確認先を分けた日を使っていた）。履歴で成り立つので採り、修正タスク T04 を足した
