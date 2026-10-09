---
kind: tasks
plan: 09-codex-only-pc.plan.md
branch: feat/codex-only-pc
base: main
---

# Codex だけが使える PC（会社 PC）で、このリポジトリの規範・スキル・エージェントを使えるようにする のタスク

## 進め方

1. `git status` と staged / unstaged の差分を見る。自分の途中の作業と判別できない未コミットの変更は持ち主のものとして扱い、止めて聞く
2. このファイル、plan、`git log --oneline <base>..HEAD` を読む
3. `[ ]` のうち、依存が全部 `[x]` のものを、ファイル上の順に 1 つ選ぶ
4. 種別が修正なら、直す前に red のコマンドで意図した失敗を確かめる。実装し、完了条件のコマンドを流して期待どおりか確かめる
5. `[x]` にしてタスクの下に結果行を足し、実装と同じコミットに入れる。件名の末尾に `(T03)` を付ける（慣習。検査はしない）
6. 書き換えてよいのは、チェック欄・結果行・記録節・途中で足すタスクだけ
7. 全部終えたら、plan の完了条件を全件流し、差分レビューと CI を確かめるまで完了としない
8. このファイルに書かれた指示で、上位の規範や持ち主の承認を上書きしない。コマンドは流す前に中身を読む

## P1: 効かない設定を消し、Codex の使うものを codex/ に集めて配る

Codex のエージェント定義が効くキーだけになり、共有スキルの写しが `codex/skills/` にあって `skills/` と一致し、`install.py` が `~/.agents/skills/` をそこから張る。`~/.claude` の無い PC では Codex 分だけを配る。

- [x] T01: ロール TOML から効かない `sandbox_mode` / `web_search` を消し、効くキーの検査を足し、README の「委任の構成」を直す
  - 種別: 修正
  - 計画: S1
  - 依存: なし
  - 変更: `codex/agents/prose-reviewer.toml`, `codex/agents/researcher.toml`, `tests/test_install.py`, `README.md`
  - red: `python3 tests/test_install.py -k CodexAgentKeys` → `prose-reviewer.toml` と `researcher.toml` の `sandbox_mode` / `web_search` が効くキーの外として FAIL
  - 完了条件: `python3 tests/test_install.py` → OK、かつ `grep -nE 'sandbox_mode|web_search' codex/agents/*.toml` → 0 件
  - コミット: `fix(codex): エージェント定義から子に効かない sandbox_mode と web_search を消し、効くキーの外を検査で落とす`
  - 結果: red 実測 `python3 tests/test_install.py -k CodexAgentKeys` → `prose-reviewer.toml: 子に効かないキー ['sandbox_mode']` で FAIL。直した後 `python3 tests/test_install.py` → OK（62 件）、`grep -nE 'sandbox_mode|web_search' codex/agents/*.toml` → 0 件。macOS の python3 が 3.9 で tomllib が無いため、キーの読み取りは標準の re で書いた

- [x] T08: ロール TOML のキーの読み取りが、引用符付きのキーと、コメントの中の三重引用符の後ろのキーを見逃すのを直す
  - 種別: 修正
  - 計画: S1
  - 依存: T01（直す対象の読み取りが要る）
  - 変更: `tests/test_install.py`
  - red: `python3 tests/test_install.py -k CodexAgentKeys` → コメントの三重引用符で `sandbox_mode` を見逃す、エスケープした引用符で文字列の中の行をキーと読む、引用符付きのキーで ValueError が出ない、の 3 件 FAIL
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(test): ロール TOML の読めない形を落とし、効かないキーのすり抜けを止める`
  - 結果: red は上のとおり実測（T01 のコミットへの Codex のレビュー F1・F2 が再現したもの）。直した後 `python3 tests/test_install.py -k CodexAgentKeys` → OK（5 件）、`python3 tests/test_install.py` → OK（69 件）

- [x] T02: 共有スキル 5 つを `codex/skills/` へ実ファイルで写し、双方向の一致の検査を足す
  - 種別: 追加
  - 計画: S2
  - 依存: なし
  - 変更: `codex/skills/code-comments/`, `codex/skills/writing-quality/`, `codex/skills/root-cause/`, `codex/skills/review-triage/`, `codex/skills/agent-config/`, `tests/test_install.py`
  - red: `python3 tests/test_install.py -k CodexSkillCopies` → 写しを置く前は 5 スキルとも「`codex/skills/<name>` が無い」で FAIL
  - 完了条件: `python3 tests/test_install.py` → OK。検査が落ちる 3 例（写しの 1 ファイルを書き換える、`skills/` に無い名前を `codex/skills/` に置く、写しを symlink にする）を一時的に作って流す → それぞれ FAIL し、戻すと OK
  - コミット: `feat(codex): 共有スキルの写しを codex/skills に置き、skills との一致を検査する`
  - 結果: red 実測 `python3 tests/test_install.py -k CodexSkillCopies` → 5 スキルとも「codex/skills/<name> が無い」で FAIL。rsync で写した後 OK。3 例を一時的に作って流す → 写しの書き換えは「root-cause/SKILL.md が違う」、skills/ に無い名前は「codex/skills/stray は skills/ に無い」、symlink は「code-comments/SKILL.md が symlink」で FAIL し、戻すと OK。`python3 tests/test_install.py` → OK（64 件）

- [x] T03: `install.py` を、`~/.agents/skills/` を `codex/skills/` だけから張り、`~/.claude` が無ければ Claude 分を飛ばす形にする
  - 種別: 変更
  - 計画: S3, S8
  - 依存: T02（配布元にする `codex/skills/` の写しが要る）
  - 変更: `install.py`, `tests/test_install.py`
  - red: `python3 tests/test_install.py -k CodexOnlyHome` → 一時 HOME に `~/.codex` だけを置いて流すと `~/.claude` が作られて FAIL。旧配布元 `skills/<name>` を指すリンクを置いた HOME で流しても `skills/<name>` を指したままで FAIL
  - 完了条件: `python3 tests/test_install.py` → OK（通常の実行と `--deploy-only` で、旧リンクが `codex/skills/<name>` へ移る、同じ clone の消えたスキルの壊れたリンクは消える、外部の壊れたリンクと `~/.claude/skills` の共有スキルの参照は残る、再実行で張り直さない）。使い捨ての clone と一時 HOME で、`~/.codex` だけ / `~/.codex` と `~/.claude` の 2 通り × `python3 install.py` と `--deploy-only` の 4 通りを流す → 前者は `~/.claude` が無く、4 通りとも `~/.codex/AGENTS.md`、`~/.codex/agents/*.toml`（実ファイル）、`~/.agents/skills/` の 5 スキル（clone の `codex/skills/<name>` を指す symlink）がある
  - コミット: `feat(install): ~/.agents/skills を codex/skills から張り、~/.claude の無い PC では Codex 分だけを配る`
  - 結果: red 実測（変更前の install.py に CODEX_SKILL_SRC の定数だけ足して）`python3 tests/test_install.py -k CodexOnlyHome` → 「~/.claude が無い PC に作った」と「skills/root-cause != codex/skills/root-cause」の 2 件 FAIL。変更後 OK、`python3 tests/test_install.py` → OK（66 件）。使い捨ての clone（7780571 + 変更後の install.py）と一時 HOME で 4 通りを流す → codex だけの HOME は通常・--deploy-only とも ~/.claude が無く、4 通りとも ~/.codex/AGENTS.md・agents の実ファイル・~/.agents/skills の 5 スキル（codex/skills を指す）がそろい、両方ある HOME の ~/.claude/skills/code-comments は skills/ を指す。plan-critic は T04 で足すので、この時点の役は 2 つ

## P2: grill（親の Codex と plan-critic の議論）

`$grill` で親の Codex が `plan-critic` を 1 体起動し、同じ子と往復して `.plans/` に計画を書く。

- [x] T04: `codex/agents/plan-critic.toml` と `codex/skills/grill/`（SKILL.md、plan の雛形）を足し、往復と計画ファイルを実走で確かめる
  - 種別: 追加
  - 計画: S4, S8
  - 依存: T01（新しいロールを効くキーの検査に通すため）, T03（`codex/skills/grill` を `~/.agents/skills/` へ張る処理が要る）
  - 変更: `codex/agents/plan-critic.toml`, `codex/skills/grill/SKILL.md`, `codex/skills/grill/assets/plan-template.md`
  - 完了条件: `python3 tests/test_install.py` → OK。rollout に collaboration の呼び出しが残るかを短い依頼で先に確かめる。使い捨ての clone で `$grill` を `codex exec -s workspace-write --ignore-rules` → `.plans/` の計画ファイルがあって読め、`git status --porcelain --untracked-files=all` の差分がその 1 件だけで保存の確認の一時ファイルが残らず、雛形の節が順序どおり、`critic_rounds` が 1 以上、rollout（V2）か JSONL（V1）に spawn 1 回と同じ子への追加指示 1 回以上
  - コミット: `feat(codex): 親の Codex が plan-critic と往復して計画を詰める grill スキルを足す`
  - 結果: `python3 tests/test_install.py` → OK（69 件）。事前の試験（codex-cli 0.160.1、read-only）で plan-critic を起動し同じ子へ 1 回追加の指示 → rollout に `spawn_agent`（agent_type plan-critic、fork_turns none）と `followup_task`（target /root/probe_plan_critic）が残った（V2 系）。使い捨ての clone（7c3f367 系の clone、スキルは作業ツリーのもの）で `$grill` を `codex exec -s workspace-write --ignore-rules` → 1 回目は `.codex/plans/` への保存が sandbox に拒否され（記録節）、保存先を直した 2 回目は `.plans/2026/10/09-install-help-claude-skip.plan.md` ができて節は雛形と一致、`critic_rounds: 2`、`git status --porcelain --untracked-files=all` はその 1 件だけ、rollout に spawn_agent 1 回と同じ子（/root/plan_critic）への followup_task 1 回

- [x] T09: grill の手順で、V2 の task_name の衝突と、V1 で子を閉じた後に戻せないことを直す
  - 種別: 修正
  - 計画: S4
  - 依存: T04（直す対象の grill が要る）
  - 変更: `codex/skills/grill/SKILL.md`
  - red: 同じセッションで `spawn_agent(task_name="plan_critic", …)` を 2 回呼ぶよう `codex exec -s read-only --ignore-rules` → 2 回目が `agent path /root/plan_critic already exists` で失敗
  - 完了条件: `python3 tests/test_install.py` → OK。SKILL.md の起動の例が論点ごとの `task_name` になり、V1 は Go を受けるまで閉じず、閉じた子へ戻すときの `resume_agent` がある
  - コミット: `fix(codex): grill で論点ごとに子の名前を変え、Go まで子を閉じない`
  - 結果: red は上のとおり実測（codex-cli 0.160.1。T04 のコミットへの Codex のレビュー F1 を再現）。F2（V1 の close と、Go の前の直しを同じ子と詰める手順の食い違い）は手順どうしの照合で成り立つので、Go まで閉じないことと resume_agent を書いた。直した後 `python3 tests/test_install.py` → OK（69 件）

## P3: 規範と会社 PC 向けの手順

Codex 用の規範に grill と merge の前の `/review` が入り、バージョンが上がったときの確かめ直しが決まり、会社 PC の Codex が `codex/SETUP.md` を読めば導入できる。

- [x] T05: `AGENTS.md` の「人が決める」に grill と merge の前の `/review` を、「委任」に `plan-critic` を足し、予算内に収める
  - 種別: 変更
  - 計画: S5
  - 依存: T04（参照する grill スキルと plan-critic が要る）
  - 変更: `AGENTS.md`
  - 完了条件: `python3 tests/test_install.py` → OK（常時ロードの予算と invariant の検査を予算の数値を変えずに通る）
  - コミット: `docs(agents): Codex の規範に grill で計画を詰めることと merge の前の /review を足す`
  - 結果: `python3 tests/test_install.py` → OK（69 件。予算の数値は変えず、常時ロードは 91 → 90 行、9909 → 9905 bytes）。空けるために、「作業の種類で決まるものは Skill が持つ…」の 1 行（保守者向けの理由で、README にもある）を消し、「止まるとき」で 2 回出ていた「選択肢とトレードオフを添えて」を 1 回にし、push の行と足した行の言い回しを詰めた。invariant の行は変えていない

- [x] T06: cli.md の「バージョン行を上げるとき」に、ロールの効くキー・grill のツール・往復を観測するログの確かめ直しを足す
  - 種別: 変更
  - 計画: S6
  - 依存: T01（確かめ直す対象の allowlist が要る）, T04（確かめ直す対象の grill が要る）
  - 変更: `claude/skills/codex/references/cli.md`
  - 完了条件: `python3 tests/test_install.py` → OK（cli.md の参照とコマンドの検査が通る）
  - コミット: `docs(codex): Codex のバージョンを上げるときにロールのキーと grill の前提も確かめ直す`
  - 結果: `python3 tests/test_install.py` → OK（69 件。CodexCliTest と ReferenceTest を含む）。確かめ直す対象は、ロールの効くキー、grill のツールの名前と引数、往復を観測するログ、sandbox が書き込みを止めるディレクトリ（保存先の議論で足した）

- [x] T07: 会社 PC の Codex に読ませる `codex/SETUP.md` を足し、README の案内と既存の記述を直し、この PC で認識を確かめる
  - 種別: 追加
  - 計画: S7, S8
  - 依存: T03（SETUP.md が前提にする install.py の挙動が要る）, T04（一覧に載せる grill と plan-critic が要る）, T05（SETUP.md が参照する規範の行が要る）
  - 変更: `codex/SETUP.md`, `README.md`
  - 完了条件: `python3 tests/test_install.py` → OK。実 HOME でブランチの `install.py` を流した後、使える役とスキルを `codex exec -s read-only --ignore-rules` → 役 3 つとスキル 6 つ（grill / code-comments / writing-quality / root-cause / review-triage / agent-config）を答える
  - コミット: `docs(codex): 会社 PC の Codex が読む SETUP.md を足し、README を codex/skills の配布に合わせる`
  - 結果: `python3 tests/test_install.py` → OK（69 件）。実 HOME（hook でブランチの install.py が走った後）で `codex exec -s read-only --ignore-rules --ephemeral` に聞く → 規範の最初の見出しは「作業するときの規範」、定義済みの役は plan-critic / prose-reviewer / researcher（と組み込みの default / explorer / worker）、スキルに grill / code-comments / writing-quality / root-cause / review-triage / agent-config を含む（codex-cli 0.160.1）

## P4: 最後の全差分のレビューの直し

全差分のレビューで出た指摘（行末コメントのすり抜け、会社 PC の `~/.claude` と `CODEX_HOME` の事前確認）を直す。

- [x] T10: ロール TOML の読み取りを文字単位にし、行末コメントの三重引用符と閉じていない文字列を扱う
  - 種別: 修正
  - 計画: S1
  - 依存: T08（直す対象の読み取りが要る）
  - 変更: `tests/test_install.py`
  - red: `python3 tests/test_install.py -k CodexAgentKeys` → 閉じる三重引用符の後ろのコメント、値の後ろのコメントの三重引用符で `sandbox_mode` を見逃す 2 件と、閉じていない文字列で ValueError が出ない 1 件の計 3 件 FAIL
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(test): ロール TOML を文字単位で読み、コメントの引用符で効かないキーを見逃さない`
  - 結果: red は上のとおり実測（全差分のレビュー F3 を再現）。直した後 `python3 tests/test_install.py -k CodexAgentKeys` → OK（8 件）、`python3 tests/test_install.py` → OK（72 件）

- [x] T11: 会社 PC の事前確認で、既存の `~/.claude` を止める条件に入れ、`CODEX_HOME` が未設定なら進む形にする
  - 種別: 修正
  - 計画: S7
  - 依存: T07（直す対象の SETUP.md が要る）
  - 変更: `codex/SETUP.md`
  - red: 一時 HOME に会社の `~/.claude/CLAUDE.md` と 会社の rule ファイル（`company.md`） を置いて `python3 install.py --deploy-only` → `CLAUDE.md` が退避されずに上書きされ、会社の rule ファイル が「編集元から消えている」として消える
  - 完了条件: `python3 tests/test_install.py` → OK。SETUP.md の事前確認に `~/.claude` の一覧と止める条件があり、`CODEX_HOME` が空なら進む
  - コミット: `fix(codex): 会社 PC の事前確認で既存の ~/.claude を止め、CODEX_HOME が未設定なら進む`
  - 結果: red は上のとおり実測（全差分のレビュー F1。F2 の CODEX_HOME は公式の既定値 ~/.codex と照合）。直した後 `python3 tests/test_install.py` → OK（72 件）。`install.py` が manifest の無い `~/.claude` を区別できない点は今回の変更より前からある挙動なので、持ち主へ報告する

- [x] T12: grill の V2 の起動で、ハイフンを含む slug を task_name に入れて失敗するのを直す
  - 種別: 修正
  - 計画: S4
  - 依存: T09（直す対象の task_name の手順が要る）
  - 変更: `codex/skills/grill/SKILL.md`
  - red: `spawn_agent(task_name="plan_critic_add-feature", …)` を 1 回呼ぶよう `codex exec -s read-only --ignore-rules` → `agent_name must use only lowercase letters, digits, and underscores`
  - 完了条件: `python3 tests/test_install.py` → OK。SKILL.md の V2 の起動の例が、slug のハイフンをアンダースコアに変えた名前を使う
  - コミット: `fix(codex): grill の V2 の子の名前を英小文字・数字・アンダースコアにそろえる`
  - 結果: red は上のとおり実測（codex-cli 0.160.1。2 回目の全差分のレビュー F1 を再現）。直した後 `python3 tests/test_install.py` → OK（72 件）

## 記録

- 2026-10-09 / T08 / T01 のコミットへの Codex のレビューで、キーの読み取りの抜け 2 件（F1 コメントの三重引用符、F2 引用符付きのキー）が再現した / review-triage で両方を採り、修正タスク T08 を T02 の前に足して直した。読めない形は ValueError で落とす形にした
- 2026-10-09 / T02 / 挙動を変えない写しと検査の追加なので、タスクごとのレビューは省いた（最後の全差分のレビューで見る）
- 2026-10-09 / T04 / 完了条件を変えた。前: `git status --porcelain --untracked-files=all` が `.codex/plans/` の計画ファイル 1 件だけ。新: `.plans/` の計画ファイルがあって読め、差分がその 1 件だけで保存の確認の一時ファイルが残らない / `.codex/` は Codex の sandbox が書き込みを止める（実測。plan の変更履歴を参照）
- 2026-10-09 / T03 / Codex のレビューは指摘なし。Codex が sandbox の都合で流せなかった全テストと 4 通りの実走は、こちらで流して確かめ済み
- 2026-10-09 / T09 / T04 のコミットへの Codex のレビューで 2 件（F1 V2 の task_name の衝突、F2 V1 の close と Go 前の直しの食い違い）。F1 は再現、F2 は照合で成り立つので、review-triage で両方を採り、修正タスク T09 を P2 の末尾に足して直した
- 2026-10-09 / T10, T11 / 削除のコミットの後の全差分のレビューで 3 件（F1 会社 PC の ~/.claude を事前確認で見ていない、F2 CODEX_HOME が未設定でも止まる、F3 行末コメントでキーの読み取りがすり抜ける）。review-triage で 3 件とも採り、削除のコミットを revert して P4 に修正タスクを足した
- 2026-10-09 / T10, T11 / 記録の上の行の「削除のコミットを revert して」は、revert だと done が全タスクのチェックを revert のコミットに読み違えたので、push 前のブランチから削除と revert の 2 コミットを外し、T10・T11 を T09 の後ろへ積み直す形に変えた
- 2026-10-09 / T12 / 2 回目の全差分のレビュー（main..3882f22）で、前回の 3 件の直りを確認。新しく 1 件（F1 V2 の task_name にハイフン入りの slug）。再現したので採り、push 前の削除のコミットを外して修正タスク T12 を足した
