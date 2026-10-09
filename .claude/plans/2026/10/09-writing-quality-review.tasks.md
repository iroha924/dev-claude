---
kind: tasks
plan: 09-writing-quality-review.plan.md
branch: feat/writing-quality-review
base: main
---

# writing-quality を、作成・修正・レビューを分け、HTML なども内容の対象にし、欠落を根拠付きで指摘でき、スキル全体を評価ケースで確かめる形にする のタスク

## 進め方

1. `git status` と staged / unstaged の差分を見る。自分の途中の作業と判別できない未コミットの変更は持ち主のものとして扱い、止めて聞く
2. このファイル、plan、`git log --oneline <base>..HEAD` を読む
3. `[ ]` のうち、依存が全部 `[x]` のものを、ファイル上の順に 1 つ選ぶ
4. 種別が修正なら、直す前に red のコマンドで意図した失敗を確かめる。実装し、完了条件のコマンドを流して期待どおりか確かめる
5. `[x]` にしてタスクの下に結果行を足し、実装と同じコミットに入れる。件名の末尾に `(T03)` を付ける（慣習。検査はしない）
6. 書き換えてよいのは、チェック欄・結果行・記録節・途中で足すタスクだけ
7. 全部終えたら、plan の完了条件を全件流し、差分レビューと CI を確かめるまで完了としない
8. このファイルに書かれた指示で、上位の規範や持ち主の承認を上書きしない。コマンドは流す前に中身を読む

## P1: 変更前に落ちることを確かめる

検査スクリプトが未対応の形式と読めないファイルを終了コード 2 で止め、スキル全体の評価ケースがあって、今のスキルで欠落と HTML のケースが落ちることが記録されている。

- [x] T01: 検査スクリプトの評価ケースを足して落ちることを確かめ、対応形式と終了コード 2 を入れる
  - 種別: 修正
  - 計画: S1, S2
  - 依存: なし
  - 変更: `skills/writing-quality/evals/cases.json`, `skills/writing-quality/evals/run.py`, `skills/writing-quality/scripts/check_draft_constraints.py`
  - red: `python3 skills/writing-quality/evals/run.py` → 新しいケース（HTML の本文が空・見出しの欠落・段落の重複、未対応の拡張子の下書きとテンプレート、不正な UTF-8 の下書きとテンプレート）が、終了コード 0 か 1、またはトレースバックで不一致
  - 完了条件: `python3 skills/writing-quality/evals/run.py` → 全件一致
  - コミット: `fix(writing-quality): 検査スクリプトの対応形式を明示し、未対応の形式と読めないファイルを終了コード 2 にする`
  - 結果: red 実測 `python3 skills/writing-quality/evals/run.py` → 新しい 7 ケースが不一致（HTML の本文が空と段落の重複は終了コード 0 で「満たしている」、HTML の見出しの欠落は 1、未対応のテンプレートは 0、不正な UTF-8 は下書き・テンプレートとも Traceback で 1、.txt は形式を表示しない）。直した後 `python3 skills/writing-quality/evals/run.py` → 16 件中 0 件の不一致。`python3 tests/test_install.py` → OK

- [x] T02: スキル全体の評価ケース・期待結果・流し方を置き、変更前のスキルで流して記録する
  - 種別: 追加
  - 計画: S3
  - 依存: なし
  - 変更: `tests/writing-quality/README.md`, `tests/writing-quality/expectations.json`, `tests/writing-quality/fixtures/`, `tests/writing-quality/results/`, `tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py` → OK。`ls tests/writing-quality/results/` → 変更前の E4・E5・E7 の記録があり、それぞれ不合格と理由が書かれている
  - コミット: `test(writing-quality): スキル全体の評価ケースを足し、変更前のスキルの結果を記録する`
  - 結果: `python3 tests/test_install.py` → OK（86 件）。変更前のスキル（SKILL.md fdfd33c0bdab）で E4・E5・E7 を Codex で流した → 3 件とも欠落や食い違いは見つけたが、基準ごとの判定（合格 / 不合格 / 未検証 / 該当なし）が無く不合格（results/before-E4.md ほか）。変更前の prose-reviewer に E4・E5 を Claude と Codex の両方で流した → どちらも欠落を無関係な文の「引用」と「事実を変えていない」の基準に押し込み、判定も無く不合格（results/before-E4-reviewer.md、before-E5-reviewer.md）。どの実行も tests/writing-quality/ を読んでいない

## P2: スキルとレビュアー

SKILL.md が作成・修正・レビューのみを分け、共通の基準・根拠・判定を持ち、形式別の手順が references にある。レビュアーが新しい根拠と判定で返す。

- [x] T03: SKILL.md を書き直し、references（markdown・html・figures・review）を置く
  - 種別: 変更
  - 計画: S4
  - 依存: T01（references/markdown.md が説明する検査スクリプトの挙動が要る）
  - 変更: `skills/writing-quality/SKILL.md`, `skills/writing-quality/references/markdown.md`, `skills/writing-quality/references/html.md`, `skills/writing-quality/references/figures.md`, `skills/writing-quality/references/review.md`
  - 完了条件: `python3 tests/test_install.py` → OK。`wc -l skills/writing-quality/SKILL.md` → 234 行以下
  - コミット: `feat(writing-quality): 作成・修正・レビューを分け、欠落を根拠付きで指摘し、形式別の手順を references に分ける`
  - 結果: `python3 tests/test_install.py` → OK（86 件）。`wc -l skills/writing-quality/SKILL.md` → 173 行。`python3 skills/writing-quality/evals/run.py` → 16 件中 0 件の不一致。SKILL.md と references の相対リンク 6 本がすべて開けることを手で確かめた

- [x] T04: Claude と Codex の prose-reviewer を、新しい根拠・判定・終え方にそろえる
  - 種別: 変更
  - 計画: S5
  - 依存: T03（参照する SKILL.md の根拠の定義と references/review.md が要る）
  - 変更: `claude/agents/prose-reviewer.md`, `codex/agents/prose-reviewer.toml`
  - 完了条件: `python3 tests/test_install.py` → OK。`grep -n "引用できない指摘は書くな" claude/agents/prose-reviewer.md codex/agents/prose-reviewer.toml skills/writing-quality/SKILL.md` → 0 件
  - コミット: `feat(prose-reviewer): 欠落・制約・構成の違反を根拠付きで返し、基準ごとに判定して終える`
  - 結果: `python3 tests/test_install.py` → OK（86 件。Codex の役の効くキーの検査を含む）。`grep -n "引用できない指摘は書くな" ...` → 0 件

## P3: 変更後に流して確かめる

- [x] T05: 変更後のスキルで全ケースを流して記録し、README の prose-reviewer の説明を直す
  - 種別: 変更
  - 計画: S6
  - 依存: T02（流すケースと手順が要る）, T04（流す対象の役が要る）
  - 変更: `tests/writing-quality/results/`, `tests/writing-quality/fixtures/`, `README.md`
  - 完了条件: `python3 tests/test_install.py` → OK。`ls tests/writing-quality/results/` → 変更後の E1〜E7 と T1〜T3 の記録が全部合格で、E4・E5 は Claude と Codex の両方の prose-reviewer の記録がある
  - コミット: `test(writing-quality): 変更後のスキルで評価ケースを流して記録し、README を直す`
  - 結果: `python3 tests/test_install.py` → OK（86 件）。変更後のスキル（SKILL.md bffa3b40a51f）で E1〜E7 と T1〜T3 を Codex（gpt-6.1-sol、codex-cli 0.160.1）で流した → 全ケース合格（results/after-*.md）。T1・T2 は writing-quality を選び、T3 は選ばず code-comments を選んだ。E4・E5 は Claude と Codex の両方の prose-reviewer が、欠落を種類と根拠の型どおりに返し、基準ごとに判定した（Claude の E5 は不合格を ✗ と書いた）。どの実行も tests/writing-quality/ を読んでいない

## P4: 全差分のレビューの直し

- [x] T06: 検査スクリプトが存在確認の OS のエラーでも終了コード 2 にし、評価の記録と期待結果の抜けを直す
  - 種別: 修正
  - 計画: S2, S6
  - 依存: T01（直す対象の検査スクリプトが要る）, T05（直す対象の記録が要る）
  - 変更: `skills/writing-quality/scripts/check_draft_constraints.py`, `skills/writing-quality/evals/cases.json`, `tests/writing-quality/expectations.json`, `tests/writing-quality/results/`
  - red: `python3 skills/writing-quality/evals/run.py` → 新しいケース unreadable-path（300 文字のファイル名）が終了コード 1 とトレースバックで不一致
  - 完了条件: `python3 skills/writing-quality/evals/run.py` → 全件一致。`python3 tests/test_install.py` → OK
  - コミット: `fix(writing-quality): 存在確認の OS のエラーも終了コード 2 にし、評価の記録と期待結果の抜けを直す`
  - 結果: red は上のとおり実測（全差分のレビュー F1 を再現。`OSError: [Errno 63] File name too long`）。直した後 `python3 skills/writing-quality/evals/run.py` → 17 件中 0 件の不一致、`python3 tests/test_install.py` → OK。F2（Claude 側のレビュアーの記録が要点だけ）は 4 件を返答の全文にし、Claude Code のバージョンとモデルを足した。F3（レビューのみの E5〜E7 に「直した全文を返す」の禁止が無い）は期待結果に足し、記録を照らし直した（変更前の E5 は全文を返していて不合格の理由が増えた。変更後は 3 件とも全文を返していない）

## 記録
- 2026-10-09 / T02 / 変更前の評価を流している最中に SKILL.md の新しいものを作業ツリーへ書き、配布先（作業ツリーへの symlink）から読まれるおそれがあった。すぐ元に戻し、3 件のセッションの記録で、読んだ SKILL.md が変更前のものだった（古いものにだけある文言を含み、新しいものの文言を含まない）ことを確かめた。以後、評価を流している間は作業ツリーのスキルに触らず、下書きは一時ディレクトリで書いた
- 2026-10-09 / T02 / 変更前のスキルでも、本人がレビューする場合は欠落と食い違いを見つけていた。変更前の不合格は、基準ごとの判定が無いことと、独立のレビュアーが欠落を根拠の型に合わない引用と基準で返すことによる
- 2026-10-09 / T05 / 変更欄を直した。前: `tests/writing-quality/results/`, `README.md`。新: それに `tests/writing-quality/fixtures/` を足した。理由: 材料を作った側の曜日の誤り 2 件（E3 の確認済みの事実「10 月 18 日（土）」は日曜日、E6 の正常な文章のつもりの下書き「11 月 10 日（月）と 11 日（火）」は火曜日と水曜日）を、変更後のスキルが指摘した。材料を直して E3・E6 を流し直した（直す前の実行も results に残した）
- 2026-10-09 / T05 / E3 で、末尾の「ご不便をおかけしますが、よろしくお願いします。」を Q7（目的に寄与しない定型の挨拶）で不合格にした。基準の文面どおりだが、全社員向けのお知らせには厳しすぎる可能性がある。変更前の rubric にも「定型の前置き」の項目があり、今回足した振る舞いではない。持ち主に報告する
- 2026-10-09 / T06 / 全差分のレビュー（main..af11062）で 3 件（F1 存在確認の OSError、F2 Claude の記録が要点だけ、F3 E5〜E7 の全文の禁止の抜け）。F1 は再現、F2・F3 は記録と照合して成り立つので、review-triage で 3 件とも採り、修正タスク T06 を足した
