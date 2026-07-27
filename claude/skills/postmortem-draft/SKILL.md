---
name: postmortem-draft
description: OneTag のインシデントから blameless な postmortem 草案を、実ログ・デプロイ・Sentry・Linear を根拠に生成し（各主張に出典を必須付与）、過去 postmortem と照合して再発パターンを検知する。障害の事後分析ドラフト作成・再発調査を頼まれたとき、`/postmortem-draft [OT-XXXX または障害の説明]` で起動。OneTag チーム専用。
argument-hint: [OT-XXXX or incident description]
disable-model-invocation: true
---

<!-- alert 調査そのもの（発生中の一次対応）は /alert-response / /inquiry-response / sre-engineer。本 skill は「収束後の事後分析ドラフト化 + 再発照合」に限定。新規発信（Slack/Linear 投稿）は勝手にしない。 -->

# postmortem-draft — 事後分析ドラフトと再発照合

インシデントの事実を各レイヤから復元し、**過去の postmortem 様式に合わせた blameless 草案**を作る。設計思想は 2 つ：(1) すべての事実主張に出典（log の insertId/timestamp・PR#・commit SHA・Sentry イベント ID）を付ける = citation trail、(2) `.claude/reports/postmortems/` の既存 26 件と照合し「これは○○の再発」を検知する。手動なら 60-90 分の作業を、根拠付きで短縮する。

対象: **$ARGUMENTS**（OT-XXXX か障害の説明。空なら現在ブランチや直近の会話文脈から推定、無ければ確認）。

**前提**: monopoly-source リポジトリ内での実行を前提とする（参照する `.claude/reports/postmortems/` や `.claude/rules/prisma-schema.md` はそちらにある）。

## 原則（先に読む）

- **出典なき主張は書かない**: 「ログが示す」「調査の結果」だけの断定は禁止。`.claude/rules/subagent-verification.md` に従い、observed（出典付き事実）と hypothesized（仮説）を明確に分ける。出典を取れないものは草案に「未確認」と明記する。
- **blameless**: 個人の非でなくシステム・プロセスの欠陥として書く。「誰が」でなく「何が・なぜ」。
- **既存様式が SSOT**: 新しいテンプレートを発明しない。着手時に `.claude/reports/postmortems/TEMPLATE.md`（様式の SSOT）と直近の実ファイルを 1-2 本読み、その構成（見出し・粒度・action item の書き方）に合わせる。
- **人間が最終判断**: 草案はファイルに書き出すまで。Slack / Linear への投稿・issue 作成は勝手にしない（`.claude/rules/autonomy-boundary.md`）。必要なら下書きを提示して確認を取る。
- **捏造禁止**: 数値・時刻・原因は必ず一次ソースで裏取り。取れなければ空欄にして「要確認」と残す。

## 実行フロー

### Phase 0 — 対象特定と様式確認
- `$ARGUMENTS` から対象インシデントを確定（OT-XXXX / 期間 / 影響サービス）。空なら文脈推定 → 無ければ確認。
- `.claude/reports/postmortems/TEMPLATE.md` と直近の実ファイルを 1-2 本読み、**この repo の様式**（章立て・timeline 形式・action item 粒度）を把握する。過去分は `.claude/reports/postmortems/`（26 件）が正。一部 `docs/postmortem-*.md` にもある。
- 関連 runbook（`.claude/docs/runbook/`）と SLI/SLO（`.claude/docs/observability/sli-slo.md`）の該当 CUJ を確認。

### Phase 1 — 事実の復元（各主張に出典必須・並列可）
影響レイヤごとに調査し、timeline を組み立てる。各エントリに出典を付ける：

| レイヤ | 手段 | 出典として残すもの |
|--------|------|--------------------|
| Cloud Logging | observability MCP / `gcloud logging read`（該当サービス・期間） | log の insertId / timestamp / severity |
| Sentry | error_type タグで該当エラーを特定 | Sentry イベント ID / 件数 / 初出時刻 |
| デプロイ・変更 | `gh pr list --search`・release-please タグ・`git log`（障害時刻直前の merge/deploy） | PR# / commit SHA / merge 時刻 |
| Linear | 関連 issue・release ラベル | issue ID |
| メトリクス | observability MCP（latency / error rate / request count の spike） | metric type / timestamp / 値 |

サブエージェントに調査を委譲した場合、返ってきた主張は本体で出典を再確認してから採用する（`.claude/rules/subagent-verification.md`）。

### Phase 2 — 根本原因
- observability の spike（時刻・値）× 変更イベント（deploy/PR/config）の**相関**で仮説を立てる。
- 「観測された事実」と「推論した原因」を分けて書く。confirmed / hypothesis を明示。
- 5 Whys か contributing factors か、既存様式に合わせて掘る。

### Phase 3 — 再発照合
- `.claude/reports/postmortems/` の全ファイルを走査し、症状・根本原因・影響サービスが類似する過去事例を探す。見つかれば「類似: `<file>`（OT-XXXX, 日付）」を出典付きで記す。
- ルール群にも埋め込み教訓がある（例: `.claude/rules/prisma-schema.md` の OT-3524 revert chain、tracker downtime #3607 等）。grep して該当すれば引用。
- 「同じ失敗が N 回目」なら、それ自体を最重要の finding として上げる。

### Phase 4 — 草案生成と action item
- Phase 0 で把握した既存様式で草案を書く。timeline・影響・根本原因・contributing factors・再発照合・action items。
- **action item は測定可能・オーナー付き**。可能なら「教訓 → rule / hook への昇格」を提案する（この repo のハーネスエンジニアリング思想: 2 回以上違反したルールは確率論的 doc から決定論的 hook へ）。
- 草案は `.claude/reports/postmortems/`（または迷えば scratchpad）にファイルとして書き出す。

### Phase 5 — 完了報告
- 草案の場所、confirmed な事実と仮説の区別、再発照合の結果（類似事例 or 新規）、未確認で人手が要る点、推奨 action item（特に rule/hook 昇格候補）を要約。
- 外部発信が要るなら下書きを提示して確認を仰ぐ（勝手に投稿しない）。

## トラブルシューティング

| 症状 | 対応 |
|------|------|
| 対象インシデントが特定できない | 期間・影響サービス・alert 名を確認。Sentry error_type / Linear release ラベルから逆引き |
| ログが該当期間に無い（sampling / 保持期間切れ） | 「データギャップ」として明記。推測で timeline を埋めない |
| 根本原因が相関止まりで断定できない | hypothesis として残し、確定に必要な追加調査を action item 化 |
| 既存 postmortem 様式が複数あって揺れている | 直近のものに合わせる。様式差異自体を軽く指摘 |
| 過去事例と酷似（再発） | 前回の action item が実施/形骸化したかを確認し、なぜ再発したかを最上位に書く |

## 出典（設計の根拠・2026）

- incident.io「What is AI SRE」(2026-02) https://incident.io/blog/what-is-ai-sre-complete-guide-2026 — suggest tier と autonomous-action tier の分離、citation trail 必須、postmortem ドラフト自動化で作業時間を大幅削減。
- この repo 内の一次資料: `.claude/reports/postmortems/`（`TEMPLATE.md` + 過去事例 26 件＝様式と再発照合の SSOT）、`.claude/docs/runbook/`、`.claude/docs/observability/sli-slo.md`、`.claude/rules/subagent-verification.md`、`.claude/rules/autonomy-boundary.md`。
