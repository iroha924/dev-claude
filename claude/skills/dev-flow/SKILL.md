---
name: dev-flow
description: OneTag の feature を、設計(/design-doc)→設計レビュー→実装→実装レビュー→PR作成(/pr-create)→テスト観点HTML(/test-case)→マージ後の staging 検証案内(/staging-test) まで一貫して進める開発フローオーケストレーター（複数エージェントで設計/実装を並列レビュー）。OneTag チーム専用。Linear issue（OT-XXXX）の実装着手・「実装して」「PR まで作って」を頼まれたとき `/dev-flow OT-XXXX` で起動。
argument-hint: [issue-id]
disable-model-invocation: true
---

# dev-flow — 設計から PR 作成までを一貫して進める

OneTag の feature 実装を、公式の開発フロー（Notion「開発の進め方について」）と既存スキルに沿って設計→実装→実装レビュー→検証→PR まで通す。**実装レビューは複数エージェントの新視点で並列に回し、漏れ・仕様不一致・テナント/セキュリティ事故を潰す。**

対象 issue: **$ARGUMENTS**（空ならブランチ名の `ot-xxxx` から推定、無ければ確認）。

**前提**: monopoly-source リポジトリ内（cwd）での実行を前提とする（本文で参照する `rules/*.md` は monopoly-source 側の project rules）。

## リポジトリ / アーキテクチャ前提

詳細は `references/architecture.md`。要点のみ:

| repo | パス | 役割 |
|------|------|------|
| monopoly-source | cwd | app / trpc / cube / db（pnpm + Turbo monorepo） |
| dbt-onetag-project | `~/Projects/dbt-onetag-project` | データ変換層（Cube が読むマート生成） |
| monopoly-manifests | （未 clone なら都度） | Terraform / K8s |
| asta / ALLADiN | `~/Projects/asta` `~/Projects/ALLADiN` | 移行元・要件の一次資料 |

**依存の流れ**: `@onetag/database`(真実の源) → `@onetag/trpc`(業務ロジック) → server / advertiser-web / publisher-web / workflow。**直接 SQL を書かず tRPC 経由**。表示値は `@onetag/cube` → dbt マート。

## 実行フロー

各 Phase は順番に。Phase 内で独立な作業（層別実装・レビュー観点）は**1メッセージでまとめて並列 spawn**する。

### Phase 0 — 着手準備 + 環境プリフライト
- `$ARGUMENTS` を issue id に。`mcp__claude_ai_Linear__get_issue` + `list_comments` で成果物・受入条件・確定事項・未解決コメントを全読。
- 成果物・受入条件が未確定なら **`/linear-issue` を先に回すよう促す**（本 skill は確定済み前提）。
- **環境プリフライト**（`references/environment.md`）: `docker info` で OrbStack 稼働確認（停止なら `! open -a OrbStack` を依頼して待つ）→ Postgres 到達確認（未起動なら `docker compose up -d db dwh`）→ `git status` で working tree の汚れ・別ブランチ滞在を確認。
- ブランチ作成（命名規則は `references/workflow.md`。Linear の `feature/` でなく team 規約の `feat/` を優先）: `git fetch origin main` → `git checkout -b {type}/ot-nnnn-{範囲}-{内容} origin/main`。

### Phase 1 — 設計
- 設計書が無い / 不十分なら **`/design-doc` を使う**（Asta/Alladin 参照・ADR・設計書・Linear 反映）。既に設計が確定していれば要点を再読。
- SEV-1/2（migration・tracker・SDK・RLS 等）は設計が Ready（未解決項目ゼロ）になるまで実装に入らない（`.claude/rules/release.md`）。

### Phase 2 — 設計レビュー（複数エージェント・並列）
**まず規模決定 + 消費者洗い出し**（`references/review-scaling.md`）: `${CLAUDE_SKILL_DIR}/scripts/review-scale.sh --files "<想定変更>"` で SEV を見積もり観点セットを決め、消費者マップを1回だけ作って各観点に配布する（勘で観点数を決めない・重複探索しない）。
その上で `references/design-review.md` の観点を **1メッセージで並列 spawn** してレビュー（SEV-1=全6 / SEV-2=1,2,5,6 / SEV-3=1,6 / SEV-4-5=スキップ）。設計段階で漏れを潰す方が実装後より安い。
- 指摘は本体で実証（`.claude/rules/subagent-verification.md`）→ HIGH/MEDIUM を設計書に反映 → 必要なら `/design-doc` / `/linear-issue` に戻る。
- 設計が trivial（表示のみ・分岐なし等）なら軽く回す。要件定義（issue）が `/linear-issue` で既にレビュー済みでも、設計書は別の HOW レベル成果物なので改めて見る。

### Phase 3 — 実装
`references/architecture.md` の層マップと `references/implementation-review.md` の gotcha を踏まえて実装。層が分かれる場合は**専門エージェントを並列 spawn**（`backend-developer` / `frontend-developer` / `analytics-engineer`）。独立でない依存（schema → trpc → web）は順序を守る。
- **必ず守る**: 直接 SQL 禁止（tRPC 経由）/ 新テーブル tenant 列は同 migration で RLS / migration とコードのデプロイ順序（include trap）/ グロス・ネットの情報非対称（advertiser=グロス可ネット禁止・publisher=ネット可グロス禁止）。
- 既存パターンを必ず先に確認して踏襲（類似 router / 画面 / factory）。
- **サブエージェントの越権を禁止**（実装 spawn 時にプロンプトへ明記）: 指示された範囲だけ実装する。**頼んでいない「ついで修正」「latent bug 修正」「スコープ拡大」をしない**（OT-4544 で dbt エージェントが custom_only の JOIN 条件を勝手に足し、外部出力に波及するリグレッションを招いた）。無関係な改善に気づいたら実装せず報告に留める。

### Phase 4 — ローカル検証
`references/verify.md` に従う。変更範囲の `typecheck` / `lint` / `test`（`pnpm --filter ...`）を通す。E2E は factory 使用。必要なら staging でテストデータ準備（テナント別手順）まで実施。「動く」でなく**観測可能な条件**で確認（`~/.claude/rules/goal-driven-execution.md`）。

### Phase 5 — 実装レビュー（複数エージェント・並列）★本 skill の要
**まず規模決定 + 消費者洗い出し**（`references/review-scaling.md`）: `${CLAUDE_SKILL_DIR}/scripts/review-scale.sh origin/main` で SEV を確定し観点セットを決め、消費者マップを1回作って各観点に配布。
その上で `references/implementation-review.md` の観点でレビューアを **1メッセージで並列 spawn**（SEV-1=全6 / SEV-2=1,2,3,5,6 / SEV-3=1,4,5 / SEV-4-5=`/code-review` のみ）。各エージェントは変更 diff とコードを突合し、指摘を `{severity, 種別, 主張, 根拠(file:line), 修正案}` で返す。
- 集約 → 各主張を本体で file:line 実証（`.claude/rules/subagent-verification.md`・`~/.claude/rules/code-review-triage.md`）→ **HIGH/MEDIUM がゼロになるまで**修正 → 再レビュー。
- あわせて `/code-review`（bug 検出）と、影響範囲は `/affected-screens` を活用。

### Phase 6 — PR 作成
**`/pr-create` を使う**（命名規則・PR テンプレ準拠。受入条件チェックリスト + テスト実施状況 log は必須）。事前に CI 前提（typecheck/lint/test 緑）を満たす。commit は Conventional Commits（`references/workflow.md`）、`git add` と `git commit` を `&&` で繋がない。**実装レビュー（Phase 5）が HIGH/MEDIUM ゼロで完了してから PR を作る**（順序を飛ばさない）。

### Phase 7 — テスト観点（/test-case → HTML 報告）
PR 作成後、**`/test-case` を実行**（feature PR の変更からテスト観点＝決定表 + `viewpoints.json` + `gen.py` を生成）。成果物として `~/Downloads/pr-{PR}-staging-test/report-acceptance-testcase.html` が生成される。
- **決定表を PR コメントにインライン貼り付けしない**（PR #5052 の誤り）。生成された **HTML ファイルをユーザーに共有**する（パスを明示して報告）。**PR への添付・貼り付けはユーザーが行う**（正例: PR #5079 の `report-acceptance-testcase.html` 添付）。
- 検証実行まで進める場合は `/staging-test`（`viewpoints.json` を自動検出してチェーン）。

### Phase 8 — レビュー依頼（提示のみ）
`references/workflow.md` の Slack テンプレでレビュー依頼文を**下書き提示**。CI 緑・PR 説明・AI レビュー対応の3点を満たしてから。**投稿・PR 作成後の外部発信は勝手にしない**（`.claude/rules/autonomy-boundary.md`）。

### Phase 9 — マージ後の staging 検証案内（ゴール）
PR は Approve → **人間がマージ**（マージは勝手にしない）。main へマージ後は staging に自動デプロイされる（`.claude/rules/release.md`）。**マージ完了を確認できたら、main ブランチで `/staging-test` を実行するよう案内**する（Phase 7 で生成した `viewpoints.json` を自動検出し、API/Playwright/手動で検証 → 結果を HTML レポートに反映）。ここまでが dev-flow のゴール。
- まだマージされていなければ「マージ後に main で `/staging-test` を」と案内して待機。

## 参照ファイル

| ファイル | 内容 | 読むタイミング |
|----------|------|----------------|
| `references/environment.md` | 環境プリフライト + このリポジトリの環境癖（docker/DB drift/prettier/dbt venv/CI 順序） | Phase 0, 4 |
| `references/architecture.md` | システム/コードベース/DB/インフラ + 実装 gotcha（ドメイン知識） | Phase 1-3 |
| `references/review-scaling.md` + `scripts/review-scale.sh` | SEV でレビュー規模を機構決定 + 消費者洗い出しの共通化 | Phase 2, 5 の前処理 |
| `references/design-review.md` | 設計レビュー6観点（並列エージェント指示） | Phase 2 |
| `references/implementation-review.md` | 実装レビュー6観点（並列エージェント指示） | Phase 5 |
| `references/verify.md` | ローカル/staging 検証・テナント別テストデータ準備・トラブルシューティング | Phase 4 |
| `references/workflow.md` | 命名規則・コミット・PR フロー・レビュー依頼テンプレ・稼働報告 | Phase 0, 6, 8 |

## 関連スキルとの違い（使い分け）

| スキル | 役割 | 本 skill との関係 |
|--------|------|-------------------|
| `/linear-issue` | 成果物・受入条件の確定 | **前段**（未確定なら先に回す） |
| `/design-doc` | 設計書・ADR 作成 | Phase 1 で使う |
| `/affected-screens` | UI 影響画面の洗い出し | Phase 5 で使う |
| `/test-case` | テスト観点(HTML)作成 | Phase 7（PR 後）で使う |
| `/pr-create` | PR 作成 | Phase 6 で使う |
| `/code-review` | bug 検出レビュー | Phase 5 で補完 |
| `/staging-test` | staging 検証実行 | Phase 9（マージ後・main）で案内 |

本 skill はこれらを束ねる「設計→実装→実装レビュー→PR」の実装フェーズオーケストレーター。単発のコードレビューやリリース準備には使わない。

## 使用例

- `/dev-flow OT-4544` → issue 取得・確定確認 → ブランチ `feat/ot-4544-...` 作成 → 設計(`/design-doc`) → **設計レビュー(6観点並列)** → 実装(層別に並列) → ローカル検証 → **実装レビュー(6観点並列)** → HIGH/MEDIUM ゼロまで修正 → `/pr-create` → **`/test-case` で HTML 報告を生成しユーザーに共有**（PR 貼付はユーザー）→ レビュー依頼文を下書き提示 → （Approve・人間がマージ後）**main で `/staging-test` を案内**（ゴール）。
- `/dev-flow`（引数なし・ブランチ `feat/ot-3224-...` 上）→ `OT-3224` と推定して同上。
- 成果物/受入条件が未確定なら Phase 0 で停止し、「先に `/linear-issue OT-XXXX` を」と促す。

## 原則

- **公式フロー準拠**: Notion「開発の進め方」＋既存スキル（design-doc / affected-screens / test-case / staging-test / pr-create）を再利用し、本 skill はそれらを束ねる。車輪の再発明をしない。
- **実装レビューは新視点で徹底**: spec レビュー（/linear-issue）と別に、実装の適合・事故・リグレッションを複数観点で。HIGH/MEDIUM ゼロまで完了としない。
- **レビューは SEV で機構的にスケール**: 勘で観点数を決めず、`${CLAUDE_SKILL_DIR}/scripts/review-scale.sh` の出力に従う（SEV-4/5 は fleet を起動せず `/code-review` のみ、SEV-1/2 は全観点）。消費者洗い出しは1回だけ行い全観点に配布（`references/review-scaling.md`）。
- **サブエージェントに越権させない**: 実装は指示範囲のみ。ついで修正・スコープ拡大は禁止（気づきは報告に留める）。
- **実証主義**: サブエージェントの主張も推測も file:line / 実行結果で裏取り。未検証は明記。
- **テナント/金額の事故を最優先で防ぐ**: RLS・グロス/ネット漏洩・CUJ-1(tracker) への波及は毎回チェック。
- **外部発信は確認してから**: PR 作成・Slack 投稿・レビュー依頼は下書き提示 → 承認 → 実行。
- **産物は「検証済み feature」でなく「レビュー済み PR」**: 本 skill が保証するのはローカル検証 + 多観点レビュー + CI 緑まで。BigQuery/staging での実挙動・ブラウザ目視・外部連携は**必ず人間 / 次工程（Phase 9・staging）で検証**する。「完了」を feature 完成と誤認しない。
