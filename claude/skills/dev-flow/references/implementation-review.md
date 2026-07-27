# 実装レビュー観点（Phase 4）

**実装フェーズ専用**のレビュー。/linear-issue の spec レビュー（仕様の網羅性）とは別に、**実装が仕様に合致し、事故・リグレッションを起こさないか**を複数エージェントの新視点で並列に見る。変更 diff（`git diff main...HEAD`）とコードを対象にする。

## 各レビューアへ渡す共通指示

```
【役割】あなたは「<観点名>」の実装レビューア。ブランチの変更（git diff main...HEAD）とコードを、
この観点で批判的にレビューし、仕様不一致・事故・リグレッションを洗い出す。
【入力】<Linear issue の成果物/受入条件><変更ファイル一覧><関連コード/リポジトリ>
【やること】diff の実体をコードと突合（推測でなく file:line で確認）。この観点の問題を全て挙げる。
【返す形式】findings 配列。各 = { severity: HIGH|MEDIUM|LOW, 種別, 主張(一文), 根拠(file:line), 修正案 }
【禁止】根拠のない指摘。憶測を確定として書く。確認できない場合は severity=LOW + 「要確認」。
```

## 6観点（並列 spawn）

### 1. 仕様適合（design-doc / AC）
- 受入条件（issue / ac.json）を1つずつ diff と突合し、満たしているか。未実装・部分実装・過剰実装（スコープ外を勝手に足していないか）。
- 設計書の制約・スコープ境界を破っていないか。

### 2. テナント分離・セキュリティ
- 新テーブルの `tenant` 列 + RLS（同 migration）。無い場合は「本当に不要か」を疑う（迷ったら RLS）。
- `tenantProcedure` だけの mutation に role/membership チェックがあるか。認可漏れ。
- **グロス/ネットの情報非対称**: advertiser-web にネット、publisher-web にグロスを出していないか。
- Zod 入力バリデーション / Kysely パラメータ化（生 SQL 連結なし）/ 監査フィールド。

### 3. データ整合・デプロイ順序
- migration の破壊性・可逆性（drop/rename/型変更）。`prevent_destroy` 相当の考慮。
- **デプロイ順序**: 新カラム参照（`select`/`include`）が migration 先行か。tracker テーブルは特に。include trap。
- dbt を触る場合: staging/int/mart の整合、EXTERNAL_QUERY、dbt の数分ラグ影響。
- 後方互換: API signature / postback payload / CSV フォーマットの外部向け変更。

### 4. コード品質・再利用
- 既存パターンを踏襲しているか（類似 router / 画面 / factory を先に確認したか）。
- **直接 SQL を書かず tRPC 経由か**（database → trpc → app の流れ）。共有パッケージ変更の連鎖影響。
- DRY（3回以上の重複で共通化）/ KISS（過剰な抽象化・将来仮定・防御的コードがないか）/ 未使用コードの残存。

### 5. テスト網羅
- PostgreSQL 依存 API は E2E 必須。**factory 使用**（生 insert 禁止）。afterEach で server close。エラーは code で assert。
- 境界値・異常系・NOT_FOUND/BAD_REQUEST/FORBIDDEN・テナント分離。
- feature interaction マトリクス（新機能 × 既存特例/whitelist/legacy 分岐の 2×2）で抜けセル。
- URL 検証は `new URL().searchParams` で意味検証（`toContain` の盲点回避）。

### 6. リグレッション・影響範囲
- `/affected-screens` 相当で、変更が波及する画面×テナントを洗い出し、対象と主張した範囲が到達可能か（過小＝漏れ / 過大＝到達不能な対象、両方向）。
- 共有パッケージ（trpc/ui/database/cube）変更の他 app への連鎖。
- **CUJ-1（tracker）への波及**を最優先で確認（計測が止まると売上直結）。
- 既存クエリ・既存画面のデグレ（一律フォールバックで既存挙動を壊していないか等）。

## 追加観点（OT-4544 dogfood 実測反映・2026-07-13）
- **外部出力コンシューマ**: 表示用に変換するデータ（dbt 列/JSON/BigQuery）を、ASP反映CSV・postback・webhook・エクスポート等の**外部提出経路**が同ソースで読んでいないか。表示変換が外部データを化けさせる（同一 dbt 列を表示画面と ASP反映CSV が共有＝生値必須の外部側が壊れる）。表示/外部で raw/変換後を出し分ける実装か。
- **write の所有認可**: create/update/remove が、キーにした ID の外部キー先（Program/Workspace 等）の**所有（自 workspace/tenant）を解決して検証**しているか。ロールチェックだけ・親 router の丸コピーだけだと別 workspace のリソースを操作できる穴。

## レビュー規模と消費者洗い出し（必須の前処理）
**このレビューを spawn する前に必ず `references/review-scaling.md` を実行する**:
1. `scripts/review-scale.sh origin/main` で SEV を算出し、出力の観点セット（SEV-1=全6 / SEV-2=1,2,3,5,6 / SEV-3=1,4,5 / SEV-4-5=`/code-review` のみ）に従う。勘で観点数を決めない。
2. 消費者マップを1エージェントで1回だけ作り、各観点に共通配布する（各観点が同じ消費者を独立に再導出しない）。
詳細は `references/review-scaling.md`。

## 集約（本体 = Phase 5→6 の間）
- 全 findings を重複排除。各主張を本体で file:line 実証（`.claude/rules/subagent-verification.md`・`~/.claude/rules/code-review-triage.md`）。誤検知は棄却理由を記録。
- **HIGH/MEDIUM の未解決がゼロになるまで**修正 → 変更箇所を再レビュー、をループ。cyclic false positive は実証で再判定。
- 残 LOW は PR 本文か issue に「既知の残論点」として明記。
- あわせて bug 検出は `/code-review`（別途）で補完。
