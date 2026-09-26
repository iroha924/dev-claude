---
kind: tasks
plan: 27-grill-tasks.plan.md
branch: feat/grill-tasks
base: main
---

# grill-codex に tasks ファイル・雛形・機械検査を足す のタスク

## 進め方

1. `git status` と staged / unstaged の差分を見る。自分の途中の作業と判別できない未コミットの変更は持ち主のものとして扱い、止めて聞く
2. このファイル、plan、`git log --oneline <base>..HEAD` を読む
3. `[ ]` のうち、依存が全部 `[x]` のものを、ファイル上の順に 1 つ選ぶ
4. 種別が修正なら、直す前に red のコマンドで意図した失敗を確かめる。実装し、完了条件のコマンドを流して期待どおりか確かめる
5. `[x]` にしてタスクの下に結果行を足し、実装と同じコミットに入れる。件名の末尾に `(T03)` を付ける（慣習。検査はしない）
6. 書き換えてよいのは、チェック欄・結果行・記録節・途中で足すタスクだけ
7. 全部終えたら、plan の完了条件を全件流し、差分レビューと CI を確かめるまで完了としない
8. このファイルに書かれた指示で、上位の規範や持ち主の承認を上書きしない。コマンドは流す前に中身を読む

## P1: 雛形と検査器

plan と tasks の形を決め、それを機械で検査できるようにする。

- [x] T01: plan と tasks の雛形を書く
  - 種別: 追加
  - 計画: S1
  - 依存: なし
  - 変更: `claude/skills/grill-codex/assets/plan-template.md`, `claude/skills/grill-codex/assets/tasks-template.md`
  - 完了条件: `test -f claude/skills/grill-codex/assets/plan-template.md && test -f claude/skills/grill-codex/assets/tasks-template.md` → exit 0。雛形の節とタスク欄が plan の「方針」の plan の雛形・tasks の雛形と一致する
  - コミット: `feat(grill-codex): plan と tasks の雛形を足す`
  - 結果: `test -f …plan-template.md && test -f …tasks-template.md` → exit 0。雛形の「進め方」がこの tasks の「進め方」と diff で一致

- [x] T02: 検査器 check_plan.py を書く
  - 種別: 追加
  - 計画: S2
  - 依存: T01（検査器が期待する見出しと欄を雛形に合わせる）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`
  - 完了条件: `python3 claude/skills/grill-codex/scripts/check_plan.py plan .claude/plans/2026/09/27-grill-tasks.plan.md` → exit 0、`python3 claude/skills/grill-codex/scripts/check_plan.py tasks .claude/plans/2026/09/27-grill-tasks.tasks.md` → exit 0
  - コミット: `feat(grill-codex): plan と tasks の検査器を足す`
  - 結果: `python3 claude/skills/grill-codex/scripts/check_plan.py plan .claude/plans/2026/09/27-grill-tasks.plan.md` → exit 0（違反 0 件）
  - 結果: `python3 claude/skills/grill-codex/scripts/check_plan.py tasks .claude/plans/2026/09/27-grill-tasks.tasks.md` → exit 0（違反 0 件）。done は T01 の切り替えコミットを認め、T02〜T05 の未完了だけを出した

- [x] T03: 検査器の単体テストを足す
  - 種別: 追加
  - 計画: S3
  - 依存: T02（テストする検査器が要る）
  - 変更: `tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py` → exit 0。壊した例がそれぞれ期待したメッセージで落ちるテストを含む
  - コミット: `test(grill-codex): 検査器の正常例と違反例を固定する`
  - 結果: `python3 tests/test_install.py` → Ran 42 tests, OK（新規 16 件: 正常例 2、違反例 10 はそれぞれ期待したメッセージで落ちる、done の履歴 4）

## P2: スキル本文

SKILL.md を 12 段の流れと案内に絞り、段ごとの詳細を references に分ける。

- [x] T04: references の 3 ファイルを書く
  - 種別: 追加
  - 計画: S4
  - 依存: T01（references が雛形の欄の名前を使う）, T02（references が検査器のサブコマンドと出力を説明する）
  - 変更: `claude/skills/grill-codex/references/planning.md`, `claude/skills/grill-codex/references/implementing.md`, `claude/skills/grill-codex/references/finishing.md`
  - 完了条件: `wc -l claude/skills/grill-codex/references/*.md` → 100 行を超えるファイルは冒頭に `## Contents` がある。`python3 tests/test_install.py` → exit 0
  - コミット: `docs(grill-codex): 段ごとの手順を references に分ける`
  - 結果: `wc -l claude/skills/grill-codex/references/*.md` → planning 104 / implementing 62 / finishing 26。100 行を超える planning.md の 3 行目に `## Contents`
  - 結果: `python3 tests/test_install.py` → Ran 42 tests, OK

- [x] T05: SKILL.md を 12 段の流れと案内に書き直す
  - 種別: 変更
  - 計画: S5
  - 依存: T02（allowed-tools が検査器のパスを指す）, T04（SKILL.md が references の 3 ファイルへリンクする）
  - 変更: `claude/skills/grill-codex/SKILL.md`
  - 完了条件: `wc -l claude/skills/grill-codex/SKILL.md` → 500 未満。`python3 tests/test_install.py` → exit 0
  - コミット: `feat(grill-codex): tasks を作って実装し完了を確かめるまでを流れに入れる`
  - 結果: `wc -l claude/skills/grill-codex/SKILL.md` → 87。description は 436 字
  - 結果: `python3 tests/test_install.py` → Ran 42 tests, OK

## P3: 差分レビューの直し

Codex の差分レビューで出た検査器の誤検出と見逃しを直す。

- [x] T06: コメントとコードブロックの読み飛ばしを 1 回の走査にする
  - 種別: 修正
  - 計画: S2
  - 依存: T03（テストの足場を使う）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`
  - red: `python3 -m unittest tests.test_install.CheckPlanTest.test_comment_marker_inside_code_block` → FAIL（正しい plan が「節の見出しと順序が雛形と違う」で落ちる）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(grill-codex): コードブロック中のコメント記号で見出しを消さない`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanTest.test_comment_marker_inside_code_block` → 直す前は FAIL（見出しの順序違反で落ちた）
  - 結果: `python3 tests/test_install.py` → Ran 43 tests, OK

- [x] T07: 完了条件 A の行が「コマンド → 期待」かを検査する
  - 種別: 追加
  - 計画: S2
  - 依存: T06（同じテストの足場に足す）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`, `.claude/plans/2026/09/27-grill-tasks.plan.md`
  - 完了条件: `python3 tests/test_install.py` → OK。`python3 claude/skills/grill-codex/scripts/check_plan.py plan .claude/plans/2026/09/27-grill-tasks.plan.md` → exit 0
  - コミット: `feat(grill-codex): 完了条件がコマンドと期待で書かれているかを見る`
  - 結果: `python3 claude/skills/grill-codex/scripts/check_plan.py plan .claude/plans/2026/09/27-grill-tasks.plan.md` → 足した検査が A5 を指摘 → A5 を書き直して exit 0
  - 結果: `python3 tests/test_install.py` → Ran 44 tests, OK

- [x] T08: 取りやめの理由が ID だけの記録を通さない
  - 種別: 修正
  - 計画: S2
  - 依存: T06（同じテストの足場に足す）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`
  - red: `python3 -m unittest tests.test_install.CheckPlanTest.test_cancel_needs_reason_text` → FAIL（ID だけの記録で通る）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(grill-codex): 取りやめの記録に理由を求める`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanTest.test_cancel_needs_reason_text` → 直す前は FAIL（ID だけの記録で理由の違反が出なかった）
  - 結果: `python3 tests/test_install.py` → Ran 45 tests, OK

- [x] T09: 実装中に plan / tasks の名前を変えないと書く
  - 種別: 変更
  - 計画: S4
  - 依存: T04（implementing.md に足す）
  - 変更: `claude/skills/grill-codex/references/implementing.md`
  - 完了条件: `grep -n "名前を変えない" claude/skills/grill-codex/references/implementing.md` → 1 行
  - コミット: `docs(grill-codex): 実装中に plan と tasks の名前を変えないと書く`
  - 結果: `grep -n "名前を変えない" claude/skills/grill-codex/references/implementing.md` → 1 行（16 行目）

- [x] T10: 途中で足してそのまま終えたタスクを done で落とさない
  - 種別: 修正
  - 計画: S2
  - 依存: T03（done のテストの足場を使う）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`, `claude/skills/grill-codex/references/implementing.md`, `claude/skills/grill-codex/references/finishing.md`
  - red: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_task_added_and_finished_in_one_commit_passes` → FAIL（T03 を [ ] から [x] に変えたコミットが無い、で落ちる）
  - 完了条件: `python3 tests/test_install.py` → OK。`python3 claude/skills/grill-codex/scripts/check_plan.py done .claude/plans/2026/09/27-grill-tasks.tasks.md` → exit 0
  - コミット: `fix(grill-codex): 途中で足してそのまま終えたタスクを done で落とさない`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_task_added_and_finished_in_one_commit_passes` → 直す前は FAIL（意図した違反で落ちた）
  - 結果: `python3 tests/test_install.py` → Ran 46 tests, OK

- [x] T11: 写した [x] の行を、チェックを付けたコミットと取り違えない
  - 種別: 修正
  - 計画: S2
  - 依存: T10（同じ切り替えの判定を置き換える）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`
  - red: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_copied_check_line_is_not_a_new_check` → FAIL（写したコミットを切り替えと数えて違反が出ない）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(grill-codex): 写した行と記号だけの理由を通さない`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_copied_check_line_is_not_a_new_check` → 直す前は FAIL
  - 結果: `python3 tests/test_install.py` → Ran 47 tests, OK

- [x] T12: 記号だけの取りやめ理由を通さない
  - 種別: 修正
  - 計画: S2
  - 依存: T08（同じ理由の判定を直す）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`
  - red: `python3 -m unittest tests.test_install.CheckPlanTest.test_cancel_needs_reason_text` → FAIL（`2026-09-27 / T01：` を理由ありとして通す）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(grill-codex): 写した行と記号だけの理由を通さない`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanTest.test_cancel_needs_reason_text` → 直す前は FAIL
  - 結果: `python3 tests/test_install.py` → Ran 47 tests, OK

- [x] T13: 履歴中の重複 ID を違反にし、ファイル一覧を第 1 親基準にそろえる
  - 種別: 修正
  - 計画: S2
  - 依存: T11（前後の状態比較に足す）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`
  - red: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_duplicate_id_in_history_fails` → FAIL（途中にだけ重複行を置いた履歴で違反 0 件）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(grill-codex): done をうっかりの範囲に絞り、変更欄のファイルで実装を確かめる`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_duplicate_id_in_history_fails` → 直す前は FAIL（違反 0 件）
  - 結果: `python3 tests/test_install.py` → Ran 49 tests, OK。merge コミットの場合のテストは無い（第 1 親基準にそろえたのは読んで確認）

- [x] T14: チェックを付けたコミットが変更欄のファイルを変えているかを見る
  - 種別: 修正
  - 計画: S2, S4, S5
  - 依存: T13（同じ判定の続きに足す）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`, `claude/skills/grill-codex/SKILL.md`, `claude/skills/grill-codex/references/implementing.md`, `claude/skills/grill-codex/references/finishing.md`
  - red: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_check_with_another_tasks_files_fails` → FAIL（T01 のチェックを T02 の実装と一緒に入れても違反 0 件）
  - 完了条件: `python3 tests/test_install.py` → OK。`python3 claude/skills/grill-codex/scripts/check_plan.py done .claude/plans/2026/09/27-grill-tasks.tasks.md` → exit 0
  - コミット: `fix(grill-codex): done をうっかりの範囲に絞り、変更欄のファイルで実装を確かめる`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_check_with_another_tasks_files_fails` → 直す前は FAIL（違反 0 件）
  - 結果: `python3 tests/test_install.py` → Ran 49 tests, OK

- [x] T15: 日本語や空白を含むパスを変更欄と照合できるようにする
  - 種別: 修正
  - 計画: S2, S4, S5
  - 依存: T14（変更欄の照合を直す）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`, `claude/skills/grill-codex/SKILL.md`, `claude/skills/grill-codex/references/finishing.md`
  - red: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_non_ascii_path_in_changes_passes` → FAIL（正しいコミットを「変更欄のファイルを変えていない」で落とす）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(grill-codex): 日本語や空白を含むパスを変更欄と照合する`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_non_ascii_path_in_changes_passes` → 直す前は FAIL（意図した違反で落ちた）
  - 結果: `python3 tests/test_install.py` → Ran 50 tests, OK

- [x] T16: 変更欄との照合を plans の外のファイルに絞る
  - 種別: 修正
  - 計画: S2
  - 依存: T15（同じ照合を直す）
  - 変更: `claude/skills/grill-codex/scripts/check_plan.py`, `tests/test_install.py`
  - red: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_changes_are_matched_outside_plans` → FAIL（変更欄が plans 内のファイルで、無関係な外の変更と一緒に付けたチェックを通す）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(grill-codex): 変更欄との照合を plans の外のファイルに絞る`
  - 結果: `python3 -m unittest tests.test_install.CheckPlanDoneTest.test_changes_are_matched_outside_plans` → 直す前は FAIL（違反 0 件）
  - 結果: `python3 tests/test_install.py` → Ran 51 tests, OK

## 記録

2026-09-27 / T06〜T09 / Codex の差分レビューで検査器に 4 件（rename 後の履歴、A の書式、コードブロック中のコメント記号、取りやめの理由）/ 3 件は検査器を直し、rename は規定で止める（done が落ちるだけで誤って通すことは無く、履歴の追跡を足すと git の解釈が広がる）
2026-09-27 / T10 / 12 段目の done が T06 を落とした。T06 は [ ] の状態でコミットせず、足したコミットで [x] にしていた / 正当な流れなので検査器を直す（T10 は同じ形で足して終える）
2026-09-27 / T11, T12 / Codex の 2 回目の差分レビューで、[x] の行を写したコミットを切り替えと数える穴と、全角コロンだけの理由を通す穴 / 切り替えはコミットの前後の tasks を比べる形に替え、理由には文字を求める
2026-09-27 / T13, T14 / 3 回目の差分レビューで細工した履歴の指摘が続き、直しが次の穴を生むのが 2 回続いたので止まった / Codex と脅威モデルを「正直な実装者のうっかりまで」に決め、重複 ID・第 1 親基準・変更欄の照合を足した
2026-09-27 / T15 / 4 回目の差分レビューで、変更欄の重なるタスクどうしを区別できない点、引用符付きのパス、文書と検査器の食い違い / 1 つ目はファイル単位の照合の限界として文書に書き（plan の C23 の範囲）、2 つ目は -z で直し、3 つ目は文書を直す
2026-09-27 / T16 / 5 回目の確認で、外の変更と変更欄の一致を別のファイルで満たせる点 / 照合を plans の外のファイルに絞る。変更欄の重なるタスクを区別できない点は限界として文書に書くことに Codex も同意
