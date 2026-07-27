# OneTag アーキテクチャ + 実装 gotcha

出典: Notion オンボーディング「OneTag システム構成 概要/インフラ/DB/コードベース篇」＋ `.claude/rules`。実装時に必ず踏まえる。

## 何のシステムか

アフィリエイト広告のトラッキング・管理プラットフォーム。本質は**「請求・支払いの根拠データを生成すること」**。クリック→CV の因果を証明し、媒体への正当な報酬支払いを成立させる。3機能: ①コンバージョン計測（最重要 CUJ-1、止めると売上直結）②計測設定の管理画面 ③レポーティング（役割別に見える範囲が違う）。

## マルチテナント（必須の分離）

| テナント | 用途 | モデル |
|----------|------|--------|
| Canvas | メイン | ASP 事業 |
| Onetag+ | 代理店向け | 広告代理店（AllAds + Mavel） |
| SBI | OEM | SBI 証券向け独立システム |

分離は**2層**: ①物理 = PostgreSQL の **RLS** で DB レベル強制 ②論理 = Membership による Workspace 権限。データ漏洩＝法的リスク、ASP と代理店の同一事業者発覚＝業界タブー。

## コードベース（monopoly-source, pnpm + Turbo）

**apps/**（デプロイ単位）
- `@onetag/advertiser-web`: 広告主・代理店ダッシュボード（Next.js）。**グロス(売上)可・ネット(原価)禁止**
- `@onetag/publisher-web`: メディアダッシュボード（Next.js）。**ネット可・グロス禁止**
- `@onetag/server`: メイン API（Express + tRPC）。`rlsuser` 接続で **RLS 有効**
- `@onetag/tracker`: 計測サーバー（Hono、高トラフィック、CUJ-1、独立稼働）
- `@onetag/workflow`: 非同期ジョブ（Hono + Upstash/QStash）。ASP 反映・支払い計算・レポート生成

**packages/**（共有）
- `@onetag/database`: **真実の源**。Prisma schema + migration、Kysely、factory
- `@onetag/trpc`: **tRPC ルーター本体**。`tenantProcedure`/`authProcedure` + 業務ロジック
- `@onetag/cube`: Cube.js セマンティックレイヤー（集計・dimension・テナントフィルタ）
- `@onetag/sdk`: 埋め込み計測タグ / `@onetag/asp-client` `@onetag/freee` `@onetag/auth` `@onetag/mail` / `@onetag/ui`(shadcn) / `schema`(Zod) / `@onetag/cli` / `@onetag/load-test`

**依存の流れ**: database(型) → trpc(業務) → server / web / workflow。**各 app は tRPC 経由でのみ DB アクセス。直接 SQL を書かない。**

## データストア（3種）

| ストア | 技術 | 持つもの |
|--------|------|----------|
| トランザクション | PostgreSQL 15 (Cloud SQL, Private IP) | マスタ・設定・契約単価・承認確定・支払い。少量・整合性重視 |
| 分析・計測 | BigQuery | クリック/CV/imp の大量時系列、承認ステータス、レポート集計元 |
| キャッシュ | Redis 7 | セッション・一時情報（server=OAuth / tracker=OCLID） |

- **PostgreSQL に click/conversion テーブルは無い**（計測イベントは BigQuery）。PG は「計測を成立させる設定」と「成果を確定して支払うまで」。
- **全 PG テーブルが `tenant` 列を持ち、Int autoincrement ID**。ロール: `postgres`(migration/superuser) / `rlsuser`(server, RLS 有効) / `proxyuser`(tracker・workflow, RLS バイパス)。
- BigQuery データセット: `onetag_api`(生イベント) / `airbyte_source`(ASP) / `dbt_onetag`(マート)。
- データ基盤: tracker → Cloud Logging → BigQuery(生) → **dbt(staging→intermediate→mart)** → **Cube.js** → 画面。△ **dbt は定期実行で数分の更新ラグ**（承認直後は古い値を参照しうる）。

## インフラ

- フロント = Vercel（advertiser-web / publisher-web、PR ごと preview）。バックエンド = GCP Cloud Run（2025/11 に GKE+ArgoCD から移行）。
- ルーティング: `server.*` → onetag-server（`X-Is-Agency: true` は alladin-onetag-server）/ `t.*` → onetag-tracker。
- ASP 連携: Airbyte + Playwright クローリング + 手動 CSV の2経路（ASP ごとに管理画面がバラバラ、`partner-list` API は A8 のみ）。

## 設計原則（実装で必ず効く）

### グロス / ネットの情報非対称
```
広告主 --[salesAmount グロス]--> Macbee Planet --[costAmount ネット]--> 媒体
                                    差額 = マージン
```
マージン率を双方に見せないのが ASP 事業の根幹。**advertiser-web にネットを出す / publisher-web にグロスを出す = 事故**。

### 成果のライフサイクル
```
計測(PENDING) → 承認(APPROVED/REJECTED) → ASP反映 → 確定(Finalization) → ロック(ApprovalLock)
```
承認は3経路（画面操作 / CSV インポート / 自動承認フラグ）。承認ボタン押下と ASP 反映は別業務。月末確定・月初5営業日ロック、以降は翌月調整エントリ。

## 実装 gotcha（`.claude/rules` 由来・違反すると事故）

| gotcha | 対応 | 出典 rule |
|--------|------|-----------|
| 新テーブルに `tenant` 列 → 同 migration で RLS 必須。無い場合も「迷ったら RLS」で default、省くなら理由明示 | `ENABLE ROW LEVEL SECURITY` + policy + GRANT | security.md |
| migration とコードのデプロイ順序（`include`/`select` が未作成カラムを参照して落ちる = include trap）。tracker テーブルは migration 先行必須 | 列追加は migration 先行 → コード後。tracker は 2 PR 分割検討 | prisma-schema.md |
| `tenantProcedure` だけでは role 未チェック。mutation は role/membership を明示検証 | ADMIN / AGENCY_ADMIN 等を確認 | security.md |
| 表示値は Cube → dbt マート。フロントで画面ごと変換より dbt 変換の方が全レポート一貫（保守性） | 変換箇所を見極める | （OT-4544 の教訓） |
| BigQuery emulator は EXTERNAL_QUERY / 一部関数を実行不可 → Vitest 不可 | `--dry_run` + staging で検証 | testing.md |
| 外部向け変更（API/postback/CSV）は後方互換 + ステークホルダー通知 | Expand-Contract | release.md, backend-trpc.md |
| 金額は最小単位(円)を Int。Decimal 不可 | Int | prisma-schema.md |

## 関連 SEV / CUJ
- SEV は変更ファイルパスで判定（`.claude/rules/sev-classification.md`）。tracker/SDK/migration/schema = SEV-1。web/trpc/workflow = SEV-2。
- CUJ-1 = 計測（tracker）。ここへの波及は最優先で確認。
