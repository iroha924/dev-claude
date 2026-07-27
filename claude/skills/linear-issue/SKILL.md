---
name: linear-issue
description: Linear issue の「成果物」と「受入条件」を、徹底的なコード探索とクロスリポジトリ調査（monopoly-source / dbt-onetag-project / onetag-cube / asta / ALLADiN）に基づいて確定・更新し、複数観点の並列サブエージェントレビューで漏れを潰す。OneTag チーム専用。issue の要件確定・成果物と受入条件の作成/更新を頼まれたとき、`/linear-issue OT-XXXX` で起動。
argument-hint: [issue-id]
disable-model-invocation: true
---

# linear-issue — 成果物と受入条件を確定する

Linear issue の **成果物** と **受入条件** を、全レイヤ横断の調査で確定し、多観点レビューで漏れを潰して更新する個人用ワークフロー。

**設計思想**: このskillの唯一の失敗は「漏れ」。特に **app 層だけ見て dbt / Cube / legacy(asta・ALLADiN) を見落とす**こと。それを構造的に防ぐため、(1) 横断対象マップの全項目を必ず touch、(2) 探索は並列サブエージェントで層ごとに深掘り、(3) 更新後に複数観点の並列レビューを回し、HIGH/MEDIUM の指摘がゼロになるまでループする。

対象 issue: **$ARGUMENTS**（空なら現在ブランチ `git branch --show-current` の `ot-xxxx` から推定、それも無ければユーザーに確認）。

**前提**: monopoly-source リポジトリ内（cwd）での実行を前提とする（本文で参照する `rules/*.md` は monopoly-source 側の project rules）。

## 使わない場面

PR レビューやコード実装そのものには使わない（それらは `/code-review` や各 developer agent）。本 skill は Linear issue の成果物・受入条件の確定/更新に限定する。

## リポジトリ前提

| repo | パス | 役割 |
|------|------|------|
| monopoly-source | カレント（cwd） | 現行システム本体（app / trpc / cube / db） |
| dbt-onetag-project | `~/Projects/dbt-onetag-project` | データ変換層（Cube が参照するマート生成） |
| asta | `~/Projects/asta`（無ければ `gh repo clone netmarketing/asta ~/Projects/asta`） | 移行元(Java/Spring)。要件の一次資料 |
| ALLADiN | `~/Projects/ALLADiN`（無ければ `gh repo clone netmarketing/ALLADiN ~/Projects/ALLADiN`） | 最古の移行元(PHP)。**一部画面は現役** |

系譜: **ALLADiN → Asta → OneTag+**。OneTag の成果物は asta / ALLADiN の既存仕様を満たす（デグレさせない）必要がある。legacy 2repo がローカルに無ければ Phase 2 の冒頭で clone する。

## 実行フロー

各 Phase は順番に。**Phase 内のサブエージェントは1メッセージ内でまとめて spawn し並列実行**する。

### Phase 0 — 対象特定
- `$ARGUMENTS` を issue id とする。空ならブランチ名から推定、無ければ確認。
- legacy repo（asta / ALLADiN）のローカル有無を確認し、無ければ clone。

### Phase 1 — issue 確認
- `mcp__claude_ai_Linear__get_issue`（`includeRelations: true`）で本文・関連 issue・添付 PR・状態を取得。
- `mcp__claude_ai_Linear__list_comments` で**全コメントを読む**（隠れ論点・レビュー指摘・resolved 済みの決定を漏らさない）。
- 関連 issue（blocks / related / parent）も get して依存関係を把握。
- 添付 PR があれば `gh pr view <n> --json title,body,files` + `gh pr diff <n>` で実装実体を確認（「仮実装」注記の有無に注意）。

### Phase 2 — 徹底探索（並列）
`references/exploration.md` の探索プロトコルに従う。**横断対象マップ（`references/repo-map.md`）の各層に1エージェントを割り当て、1メッセージで並列 spawn** する。最低限：

1. `Explore`: monopoly-source の app/trpc/cube/db 層（schema・migration・router・画面・tracker・sdk・workflow）
2. `Explore`: dbt-onetag-project（staging/intermediate/mart・EXTERNAL_QUERY・Cube 連携）
3. `Explore`: onetag-cube（該当 view/cube・dimension・RLS）
4. `general-purpose`: asta（Java）で該当機能の実装・DB・画面・バッチを調査
5. `general-purpose`: ALLADiN（PHP）で該当機能の実装・現役画面を調査

各エージェントには「issue 本文 + 調べる観点 + 返す形式（事実は file:line 付き、推測は明記）」を渡す。`.claude/rules/subagent-verification.md` に従い、返ってきた主張は本体で file:line を再確認してから採用する。

### Phase 3 — issue 更新
- 探索結果を統合し、`references/issue-format.md` の構造で **成果物** と **受入条件** を書く。
- 横断対象マップの各層について「対象/対象外」を必ず明記（考慮した証跡を残す = 漏れ検知）。
- `mcp__claude_ai_Linear__save_issue`（id 指定 update）で本文を更新。既存の①②③など背景は原則保持し、確定セクションを再構成する（ユーザーが「完全新規」と言えば置換）。
- **外部発信（コメント投稿・Slack）は勝手にしない**（`.claude/rules/autonomy-boundary.md`）。必要なら下書きを提示して確認を取る。

### Phase 4 — 多観点レビュー（並列）
`references/review-lenses.md` の観点で**複数レビューアを1メッセージで並列 spawn**。各レビューアは更新後 issue とコードを突合し、指摘を `{severity, 種別, 主張, 根拠(file:line), 修正案}` の構造で返す。ドメイン知識（テナント分離・RLS・dbt/Cube・legacy parity・デプロイ順序）を重視。

### Phase 5 — 漏れゼロゲート & 反映
- 全レビューアの指摘を集約・重複排除。各主張を本体で**実証確認**（`.claude/rules/subagent-verification.md`・`~/.claude/rules/code-review-triage.md`）。
- **HIGH/MEDIUM の未解決がゼロになるまで**: 指摘を issue に反映 → 変更箇所を再レビュー、をループ。
- LOW は issue 末尾に「既知の残論点」として明記するか、修正する。
- 完了報告: 更新内容の要約 + レビューで潰した漏れ + 残論点 + 次アクション（実装着手・要件オーナー確認・PR 分割方針など）。

## 参照ファイル

| ファイル | 内容 | 読むタイミング |
|----------|------|----------------|
| `references/repo-map.md` | 横断対象マップ（層・パス・ドメイン知識・見落としがちな点） | Phase 2 の探索設計時 |
| `references/exploration.md` | 探索プロトコル（各層の具体的な調べ方・grep 起点） | Phase 2 |
| `references/issue-format.md` | 成果物/受入条件の記述構造テンプレ | Phase 3 |
| `references/review-lenses.md` | レビュー観点（6 lens）と各レビューアへの指示 | Phase 4 |

## 使用例

- `/linear-issue OT-4544` → OT-4544 を取得 → 全層を並列探索（app/dbt/cube/asta/ALLADiN）→ 成果物・受入条件を確定して issue 更新 → 6観点で並列レビュー → 漏れを潰して完了報告。
- `/linear-issue`（引数なし・ブランチ `feature/ot-3224` 上）→ `OT-3224` と推定して同上。

## トラブルシューティング

| 症状 | 対応 |
|------|------|
| issue id が不明 / `get_issue` が失敗 | ブランチ名から推定 → それも無ければユーザーに id を確認。ID 誤り時は `list_issues` で候補提示 |
| legacy repo(asta/ALLADiN)が未 clone | `gh repo clone netmarketing/asta ~/Projects/asta`（ALLADiN も同様）。clone 失敗（権限）なら legacy 調査を「未実施」と明記して先へ進み、要件オーナーに確認 |
| サブエージェント間で見解が対立 | 本体で file:line を再確認して裁定（`.claude/rules/subagent-verification.md`）。実証できなければ issue に「要確認」として残す |
| Phase 4/5 のレビューが HIGH/MEDIUM を出し続けて収束しない | 同一指摘の再燃は cyclic false positive を疑い実証で再判定（`~/.claude/rules/code-review-triage.md`）。3周しても新規 HIGH/MEDIUM が出続ける場合は打ち切り、未解決を issue の「残論点」に列挙してユーザーに判断を仰ぐ |
| 外部発信（コメント/Slack）が必要 | 勝手に投稿しない。下書きを提示して確認を取る（`.claude/rules/autonomy-boundary.md`） |

## 原則

- **漏れは許さない**: 横断対象マップの各層を「見た/対象外」まで明示するまで完了としない。
- **ドメイン知識優先**: テナント分離・RLS・dbt/Cube のデータフロー・legacy parity は毎回確認。
- **実証主義**: サブエージェントの主張も自分の推測も、file:line / 実行結果で裏を取ってから issue に書く。未検証は「未検証」と明記。
- **既存の「事実」も鵜呑みにしない**: issue に既に書かれている「① 事実」「消費先」等も、legacy(asta/ALLADiN) の実ソースで file:line 裏取りする。実際に誤っていることがある（OT-4544 で「asta は消費しない」→実際は成果一覧+CSVで消費、「ALLADiN の action_id 生成で使用」→実際はレポート表示でラベル消費・補填は生値のみ、が判明）。legacy の未登録値フォールバック（例「その他」）等の細部も parity 対象。
- **受入条件は観測可能に**（`.claude/rules/acceptance-criteria.md`・`~/.claude/rules/goal-driven-execution.md`）: 各成果物に検証可能な AC を対応させる。
