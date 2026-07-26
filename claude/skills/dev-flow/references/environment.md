# 環境プリフライト + このリポジトリの環境癖

OT-4544 実走で即興対応した環境の詰まりどころを、Phase 0 で先回りチェックするためのプリフライト。ローカル検証（migrate/test）に入る前に確認する。

## プリフライト（Phase 0 で実行）

```bash
# 1. Docker デーモン（OrbStack）稼働確認
docker info >/dev/null 2>&1 && echo "docker OK" || echo "STOP: OrbStack/Docker 未起動 → ユーザーに `! open -a OrbStack` を依頼"

# 2. Postgres 到達確認（未起動なら起動）
nc -z -w2 localhost 5432 2>/dev/null && echo "pg OK" || docker compose up -d db dwh

# 3. 現ブランチ / working tree の汚れ
git branch --show-current
git status --short | head
```

- **Docker デーモンは自分で起動できない**（アプリ起動＝ユーザー操作）。停止していたら `! open -a OrbStack` を依頼して待つ。SEV-1 の migration は verify 必須なので、環境が無いまま「書くだけ」で進めない。
- docker compose のサービス名は `db`（Postgres）/ `dwh`（BQ emulator）。`postgres` ではない。

## 環境癖（詰まりどころ → 対処）

| 症状 | 原因 | 対処 |
|------|------|------|
| `prisma migrate dev` が reset を要求（drift 検出） | ローカル/test DB に**別ブランチ由来の migration**が適用済み（例: 別 feature の追加カラム）。main 起点の本ブランチには無い | **reset しない**（他人の作業データを消す）。migration SQL は `prisma migrate diff --from-schema-datamodel <old> --to-schema-datamodel ./prisma/schema.prisma --script` で**オフライン生成**（old = `git show origin/main:...schema.prisma` をファイル化）。生成 SQL に RLS を手で足して migration ファイル化 |
| Kysely 型に新テーブルが出ない | 型は `prisma-kysely` generator が **schema.prisma から生成**（DB introspection 不要） | `prisma generate` → `pnpm --filter "@onetag/database" build`。DB 適用は不要で型は入る |
| E2E が「テーブルが無い」で fail（test DB drift） | test DB も drift | reset せず、migration SQL を `npx prisma db execute --url "$TEST_DATABASE_URL" --file <sql>` で**非破壊適用**。RLS の rlsuser 権限は test の setup が付与 |
| `prettier --write $files`（unquoted）が `[error]` | zsh が `[workspaceId]` 等の `[...]` を glob 展開してパスを壊す | ファイルごとに quote してループ: `... | while IFS= read -r f; do npx prettier --write "$f"; done` |
| husky pre-commit が発火しない/権限 | `.husky/pre-commit` に実行権限が無い worktree 等 | commit 前に手動 prettier 済ませる。main repo では発火する（lint-staged が走る） |
| dbt をローカルで parse したい | サンドボックスに dbt/poetry/gcloud 無し | 使い捨て venv（`uv venv .venv-check` + `uv pip install dbt-core dbt-bigquery`）で `dbt parse` まで。`dbt build`/unit test 実行は BQ 接続必須 → staging。検証後 `.venv-check`/`target/` は削除 |
| dbt の変更が `staging` ブランチに乗った | dbt repo の既定ブランチが `staging` | feature ブランチへ移す: `git checkout -b feat/ot-xxxx-...`; `git branch -f staging origin/staging`。PR の base は `staging` |

## クロスリポジトリの CI/デプロイ順序（実走で確認済み）

- monopoly-source の **migration が本番適用されるまで dbt PR の data_test は赤**（EXTERNAL_QUERY が新テーブルを本番 Postgres に見つけられず `relation ... does not exist`）。これは**想定内**。dbt PR に「デプロイ順序による想定内の赤」と注記し、`monopoly-source` の migration 本番反映**後**に dbt PR を merge する。
- `check-migration-deploy-order` CI（monopoly-source）が tracker テーブルとの競合を検出する。新テーブルが tracker 非参照なら pass。
- `evaluate`（LLM-as-a-Judge）は harness の JSON.parse で稀にクラッシュする（大きい diff で judge 出力が切れる）。**非ブロッキング**。`/eval` コメントで再実行。判定内容が肯定的でもクラッシュしうるので、赤＝品質否定と即断しない。
