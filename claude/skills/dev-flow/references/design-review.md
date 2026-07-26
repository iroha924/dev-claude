# 設計レビュー観点（Phase 2）

**設計フェーズ専用**のレビュー。`/design-doc` が作った設計書（と Linear issue の成果物・受入条件）を、実装に入る前に複数エージェントの視点でレビューし、**設計段階で漏れ・矛盾・事故の芽を潰す**（実装後に直すより安い）。

役割分担: `/linear-issue` = 要件（issue）の確定・レビュー。`/design-doc` = 設計書（HOW）の作成。本レビュー = その**設計書 HOW レベルの妥当性**を見る（要件→設計のトレーサビリティ + 設計判断の技術的正しさ）。

## 各レビューアへ渡す共通指示

```
【役割】あなたは「<観点名>」の設計レビューア。設計書と Linear issue（成果物/受入条件）を、
この観点で批判的にレビューし、実装前に潰すべき漏れ・矛盾・リスクを洗い出す。
【入力】<設計書><issue 本文/成果物/受入条件><関連コード・legacy(asta/ALLADiN)・dbt のパス>
【やること】設計の主張をコード/一次資料と突合（推測でなく file:line）。この観点の問題を全て挙げる。
【返す形式】findings 配列。各 = { severity: HIGH|MEDIUM|LOW, 種別, 主張(一文), 根拠(file:line/設計箇所), 修正案 }
【禁止】根拠のない指摘。憶測を確定として書く。確認できない場合は severity=LOW + 「要確認」。
```

## 6観点（並列 spawn）

### 1. 要件トレーサビリティ
- issue の成果物・受入条件を、設計が**1つずつカバー**しているか。設計にあって要件に無い（過剰）/ 要件にあって設計に無い（欠落）を検出。
- 受入条件が設計の成果物と対応づくか（各成果物に検証可能な AC）。

### 2. レガシー整合（asta / ALLADiN parity）
- 移行案件なら、asta/ALLADiN の既存挙動・**edge（例: 未登録値→「その他」、空→空、設定なし→生値）**を設計が満たすか。デグレ設計になっていないか。
- issue の「① 事実」やレガシー参照を実ソース（file:line）で裏取り。**既存の「事実」記述も鵜呑みにしない**（過去に誤りがあった）。

### 3. クロスリポジトリ網羅（今までの教訓）
- 設計が **app / dbt-onetag-project / onetag-cube / legacy** の全層を「対象/対象外」まで判断しているか。**dbt・Cube の見落とし**を最優先で探す。
- 表示値の出所（Cube → dbt マート）を正しく特定し、改修箇所が妥当か。`fact_events → fact_conversions → conversions_v1` のような連鎖を追えているか。

### 4. テナント分離・セキュリティ設計
- 新テーブルの tenant/RLS を設計しているか。tenant 列が無い設計は「本当に不要か」を疑う（迷ったら RLS。親が tenant なしでも正当化にならない）。
- 認可（`tenantProcedure` + role）、**グロス/ネットの情報非対称**（advertiser/publisher 出し分け）の設計。

### 5. データ整合・デプロイ順序・可逆性
- migration 戦略（破壊/追加）、**デプロイ順序**（migration 先行・include trap・tracker）、後方互換（API/postback/CSV）。
- dbt を触るなら EXTERNAL_QUERY・数分ラグ・BYPASSRLS 前提の妥当性。ロールバック実現性。

### 6. スコープ妥当性
- スコープの**過小（漏れ）**と**過大（到達不能な対象・不要スコープ）**の両方向。到達性ゲート（`tenant===X` / `viewerCan*` / sidebar 動線）で対象画面×テナントを裏取り。
- スコープ外が明示されているか。feature interaction（新機能 × 既存特例/whitelist/legacy 分岐）の 2×2 で抜けセル。

## 追加観点（OT-4544 dogfood 実測反映・2026-07-13）
- **外部出力コンシューマ**: 表示用に変換するデータ（dbt 列/JSON）を、ASP反映CSV・postback・webhook・エクスポート等の外部提出経路が同ソースで読んでいないか。設計が「表示は変換後・外部は生値」の出し分けを持つか。同一 dbt 列を共有していると表示変換が外部データを化けさせる（OT-4544: ASP反映CSV が表示画面と同じ `conversions_v1` 列を消費）。
- **write の所有認可**: 設計の tRPC が create/update/remove でキー ID の所有（自 workspace/tenant）を解決して検証する設計か。「親と同一ロール」記述だけで所有解決が抜けていないか（OT-4544 で検出）。

## レビュー規模と消費者洗い出し（必須の前処理）
**このレビューを spawn する前に必ず `references/review-scaling.md` を実行する**:
1. `scripts/review-scale.sh --files "<想定変更ファイル>"` で SEV を見積もり、観点セット（SEV-1=全6 / SEV-2=1,2,5,6 / SEV-3=1,6 / SEV-4-5=スキップ）に従う。
2. 消費者マップを1回だけ作り各観点に配布（再導出しない）。
詳細は `references/review-scaling.md`。

## 集約（本体 = Phase 2→3 の間）
- 全 findings を重複排除 → 各主張を本体で実証 → **HIGH/MEDIUM がゼロになるまで**設計書に反映 → 再レビュー。必要なら `/design-doc` / `/linear-issue` に戻る。
- 残 LOW は設計書の「残論点」に明記。設計が Ready（未解決ゼロ）になってから Phase 3 実装へ。
