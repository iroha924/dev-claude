# 検証（Phase 3）— ローカル + staging

「動く」でなく**観測可能な条件**で確認する（`~/.claude/rules/goal-driven-execution.md`）。

## ローカル自動検証

変更範囲に対して実行（`.claude/rules/tool.md` 準拠、`cd` や env 前置きをしない）:

```bash
pnpm --filter "@onetag/trpc" test            # backend E2E（factory 使用）
pnpm --filter "@onetag/trpc" lint
pnpm --filter "@onetag/database" db:migrate   # schema 変更時（build も走り型再生成）
pnpm --filter "@onetag/database" build
pnpm playwright test                          # frontend E2E（必要時）
pnpm --filter "@onetag/sdk" test:unit:run     # SDK unit（test は Playwright なので注意）
pnpm --filter "@onetag/workflow" test
```

- BigQuery emulator 必要な統合テストは Docker 起動（`docker compose up -d bigquery-emulator`）。EXTERNAL_QUERY / 一部 BQ 関数は emulator 不可 → `--dry_run` + staging。
- 変更前後で `git diff` を確認し、要求外の変更が混入していないか。

## staging 検証（テストデータ準備）

staging 環境:
- Advertiser: `https://advertiser.onetag-staging.all-adin.jp/advertiser/`
- Publisher: `https://publisher.onetag-staging.all-adin.jp/`

### テストデータ作成の流れ（トラッキングリンクまで）

**OneTag+**（agency モデル）: MediaWorkspace 作成(Publisher)→Advertiser で承認 → MediaProperty → AdvertiserWorkspace → Program → **Contract(単価) 締結（承認は代理店管理者権限）** → TrackingLink 作成（Contract 必須）。

**Canvas**（ASP モデル）: MediaWorkspace 作成(Publisher) → プロモーション作成(Advertiser、LP URL) → 単価登録（金額のみ） → クリエイティブ（画像。大きすぎると 413）→ 契約設定（プロモ×メディア）→ 計測リンク取得(Publisher 提携プロモ一覧)。

### 成果データ（Conversion）作成

1. トラッキングリンクをブラウザで叩く → リダイレクト先 URL の `oclid` を取得。
2. Conversion API を叩く（orderid は任意）:
   - OneTag+: `https://t.onetag-staging.af-mark.jp/conversion?oclid=[値]&orderid=[任意]`
   - Canvas: `https://t.colorads-canvas.dev/conversion?oclid=[値]&orderid=[任意]`
3. 確認: 管理画面（OneTag+=`/agency-approvals` / Canvas=`/approvals`）or BigQuery 直。

### dbt 反映（レポートに出すため）

- staging は1時間ごと自動更新。即時反映は dbt Cloud → 「OneTag Share」プロジェクト → Orchestration → Jobs → 「Deploy to Staging」→ Run now（約2分）。
- **承認ステータスを変えたら再度 dbt 実行**（レポート/マートに反映するため）。dbt の数分ラグに注意。

## 検証の記録
- Phase 4 のレビューと PR 本文「テスト実施状況」に、実行コマンドと結果（pass 件数・確認した観測条件）を log として残す。チェックボックスだけにしない。

## トラブルシューティング（症状 → 原因 → 対処）

| 症状 | 原因 | 対処 |
|------|------|------|
| 統合テストが全件 `Hook timed out` | BigQuery emulator コンテナ未起動（`beforeEach` の truncate が実クエリで timeout） | `docker compose up -d bigquery-emulator`。guard は client 生成有無しか見ない |
| `column does not exist`（Prisma/tracker） | 新カラム参照コードが migration 適用前にデプロイ（include trap） | migration 先行 → コード後。tracker は 2 PR 分割 |
| EXTERNAL_QUERY を含む SQL が emulator で落ちる | emulator は EXTERNAL_QUERY / 一部関数を非対応 | Vitest 不可。`--dry_run` + staging データセットで検証 |
| staging のレポートに変更が出ない | dbt 未実行 or 数分ラグ / 承認変更後に dbt 再実行していない | dbt Cloud「Deploy to Staging」を Run now（約2分）。承認変更後は再実行 |
| CSV DL / クリエイティブ画像で 413 | 画像・payload が大きすぎ（Content Too Large） | 画像サイズを縮小。大量 CSV は分割（Cube.js は query param 10,000 上限） |
| `git commit` で hook が変更を戻す/失敗 | `git add && git commit` を繋いだ / worktree で husky 未発火 | add と commit を分ける。commit 前に `npx prettier --write` |
| lint で mid-file import エラー | E2E で import を関数途中に書いた | import は全てファイル先頭へ |

## 関連スキル
- テスト観点の作成: `/test-case`（決定表）。staging 実行の自動化: `/staging-test`（viewpoints.json）。UI 影響範囲: `/affected-screens`。
