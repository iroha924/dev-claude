# 横断対象マップ（漏れ防止の中核）

成果物を確定するとき、**以下の全レイヤについて「対象/対象外」を必ず判断**する。判断せずに飛ばした層があれば、それが漏れ。特に太字は過去に見落とした・見落としやすい層。

## monopoly-source（現行システム本体・cwd）

| 層 | パス | 見るもの | 見落としがちな点 |
|----|------|----------|------------------|
| DB schema | `packages/onetag-database/prisma/schema.prisma` | 対象モデル・関連・tenant 列・index | tenant 列の有無 → RLS 要否（`.claude/rules/security.md`「新テーブルで tenant 列があれば RLS 必須」） |
| migration | `packages/onetag-database/prisma/migrations/**` | 破壊的変更・RLS policy・デプロイ順序 | tracker が使うテーブルの列追加は migration 先行必須（`.claude/rules/prisma-schema.md` の include trap） |
| tRPC | `packages/onetag-trpc/src/router/**` | 該当 router の procedure・認可・入出力・Zod | `tenantProcedure` だけで role 未チェックの mutation（`.claude/rules/security.md`） |
| advertiser-web | `apps/onetag-advertiser-web/app/**` | 画面・表示・CSV・権限ゲート | どの画面がその値/機能を表示するか（1画面だけ直すと不整合） |
| publisher-web | `apps/onetag-publisher-web/app/**` | 同上（媒体側） | agency 系画面（agency-conversions 等）の見落とし |
| **Cube** | `packages/onetag-cube/cube/model/cubes/*.yml` | 画面が読む view/cube・dimension・EXTERNAL_QUERY・RLS | **フロントは Cube 経由でマートを読む。表示値の出所は Cube → dbt** |
| tracker | `apps/onetag-tracker/src/**` | CUJ-1。計測・redirect・postback | schema 変更の影響（SEV-1） |
| sdk | `packages/onetag-sdk/**` | クライアント計測 | 外部サイト埋め込み = 後方互換必須 |
| workflow | `apps/onetag-workflow/**` | postback/webhook・Upstash | Cube を SDK 経由で叩く（Playground と挙動差） |

## dbt-onetag-project（データ変換層）★見落とし注意

| 層 | パス | 見るもの |
|----|------|----------|
| staging | `models/staging/*.sql` | `EXTERNAL_QUERY` で Postgres を直読みするモデル。新テーブルはここで staging 化が必要 |
| intermediate | `models/intermediate/*.sql` | 突合・整形ロジック（例: `int_custom_event_parameters.sql` がイベントパラメータを JSON 化） |
| mart | `models/mart/*.sql` | `fact_events` / `dim_*`。Cube が参照する最終形 |

**重要なデータフロー**: `Postgres → (EXTERNAL_QUERY) stg → int → mart(fact_events) → Cube.js → 画面`。
- レポート表示値の変換は **dbt(int/mart)** で行うと、Cube・フロント無改修で全レポートに反映される（保守性高）。フロントで画面ごとに変換するのは不整合・保守コスト増。
- **RLS 対応**: `bq_sql_connection`（EXTERNAL_QUERY の接続ユーザー）は **BYPASSRLS**。Cube が同接続で `Program`/`Contract`/`Term` 等 RLS 対象テーブルを本番で読めている実証あり（OT-4434）→ 新テーブルに RLS を貼っても dbt は全行読める。
- BigQuery emulator は `EXTERNAL_QUERY` / 一部関数を実行不可 → Vitest 不可。`--dry_run` + staging で検証（`.claude/rules/testing.md`）。

## legacy（要件の一次資料・デグレ検出）★毎回突合

| repo | パス | 言語 | 位置づけ |
|------|------|------|----------|
| asta | `~/Projects/asta` | Java(Spring) | ALLADiN の移行先。多くの画面がここ |
| ALLADiN | `~/Projects/ALLADiN` | PHP | 最古。**一部画面は現役運用中** |

legacy 2repo は `~/Projects/` に clone 済み（永続）。存在すればそれを使い、無ければ `gh repo clone netmarketing/asta ~/Projects/asta`（ALLADiN も同様、`--depth 1` で可）。

- OneTag の成果物は **asta / ALLADiN の既存仕様を満たす**必要がある（移行でデグレさせない）。
- 「asta ではこの値をどう使うか」「ALLADiN 側にまだ残っている挙動か」を必ず確認し、issue の「① 事実（根拠）」に file 参照付きで残す。
- Explore/general-purpose に「`~/Projects/asta` で {機能名} の実装（Controller/Service/Entity/バッチ/画面）を探して」と依頼すると横断調査が速い。

## クロスカッティング（層をまたぐ観点）

- **テナント分離 / RLS**（`.claude/rules/security.md`）: tenant 列・RLS policy・`tenantProcedure`・BigQuery/Cube の tenant filter。
- **デプロイ順序 / クロスリポジトリ**（`.claude/rules/prisma-schema.md`・`.claude/rules/release.md`・`.claude/rules/terraform-review.md`）: migration 先行、dbt が読むテーブルはアプリ側で先に作成、monopoly-source と dbt/manifests の merge 順。
- **SEV 分類**（`.claude/rules/sev-classification.md`）: 変更ファイルパスから最大 SEV を判定。
- **後方互換**（`.claude/rules/backend-trpc.md`）: API/postback/CSV の外部向け変更はステークホルダー通知。
- **受入条件の検証可能性**（`.claude/rules/acceptance-criteria.md`・`.claude/rules/testing.md`）: 各成果物に観測可能な AC。EXTERNAL_QUERY/BigQuery 依存は検証手段を明記。
