# レビュー観点（Phase 4）

更新後の issue を、**6 観点のレビューアで並列レビュー**する（1メッセージでまとめて spawn）。目的は漏れの検出。各レビューアはドメイン知識で issue とコードを突合し、指摘を構造化して返す。

## 各レビューアへ渡す共通指示

```
【役割】あなたは「<観点名>」レビューア。更新後の Linear issue <id> の成果物と受入条件を、
この観点で批判的にレビューし、漏れ・誤り・リスクを洗い出す。
【入力】<更新後 issue 本文><関連コード/リポジトリのパス>
【やること】
- issue の記述をコードの実体と突合する（推測でなく file:line で確認）。
- この観点での漏れ・矛盾・未考慮を全て挙げる。「問題なし」も可だが、その根拠を書く。
【返す形式】findings を配列で。各 finding =
  { severity: HIGH|MEDIUM|LOW, 種別: <欠落/誤り/リスク/未検証>,
    主張: <一文>, 根拠: <file:line または issue の該当箇所>, 修正案: <どう直すか> }
【禁止】根拠のない指摘。憶測を確定として書くこと。確認できない場合は severity=LOW + 「要確認」。
```

## 6 観点

### 1. クロスリポジトリ網羅性（最重要・今回の教訓の専任）
横断対象マップ（`repo-map.md`）の**全層**について、成果物が「対象/対象外」を明示しているか。特に **dbt-onetag-project / onetag-cube / legacy(asta・ALLADiN)** の考慮漏れを最優先で探す。app 層だけで完結していないか。

### 2. データ層（dbt / Cube / BigQuery / RLS）
- 表示値の出所（Cube → dbt マート）が正しく特定されているか。変換箇所（stg/int/mart）は妥当か。
- `EXTERNAL_QUERY` / BigQuery emulator の制約が検証手段に反映されているか。
- RLS/tenant の扱い（BYPASSRLS 前提、tenant filter）が正しいか。

### 3. レガシー整合（asta / ALLADiN parity）
- asta / ALLADiN の既存挙動を成果物が満たすか。デグレ（移行漏れ挙動）はないか。
- OneTag に無い前提（例: 多層単価）をスコープ外と明示できているか。
- 「① 事実」の legacy 参照が実ソース（file:line）で裏取りされているか。

### 4. バックエンド / セキュリティ
- tRPC 認可（role + tenant、`tenantProcedure` だけで role 未チェックの mutation がないか）。
- migration の破壊性・可逆性・デプロイ順序（tracker テーブル・include trap）。
- **新テーブルの tenant/RLS は「presence の検証」でなく「absence への挑戦」**:
  - tenant 列がある → RLS policy が同 migration にあるか（従来チェック）。
  - **tenant 列が無い場合こそ疑う**: そのテーブルはテナント依存データを持つか？ 持つなら `security.md`「迷ったら RLS／付けない方向に default しない（遠藤さん合意）」に従い、**tenant + RLS を付けない選択には明示的な理由**を要求する。
  - **親テーブルが tenant なしでも正当化にならない**: legacy/既存パターン（親や既存 PR）への追従で tenant/RLS を省いていないか。前例は根拠ではない。省くなら理由を issue に明記させる。
- **write パスの所有認可（ロールだけで満足しない）**: create/update/remove が「キーにした ID の外部キー先（Program/Workspace 等）の所有＝自 workspace/tenant」を**解決して検証**しているか。「親と同一ロール」を丸コピーしただけだと、別 workspace のリソース ID を渡して操作できる穴になる（settingId → Program → Membership を解決して FORBIDDEN、が正）。OT-4544 で検出。
- 後方互換（API/postback/CSV の外部向け変更）。

### 5. フロントエンド / UX
- 値/機能を表示・入力・出力する画面を**全て**カバーしているか（agency 系・CSV 含む）。＝**過小（漏れ）**の検出。
- **外部出力コンシューマを洗い出す**: 表示用に変換するデータ（dbt 列・JSON・BigQuery）を、**外部提出経路**（ASP反映CSV・postback・webhook・エクスポート等）が同じソースを読んでいないか。表示用の変換が外部データを化けさせる事故に直結する（同一 dbt 列を表示画面と ASP反映CSV が共有 → 生値が必要な外部側が壊れる）。表示と外部で raw/変換後を出し分ける設計になっているか。OT-4544 で検出。
- **スコープの過大主張（漏れの逆）を検出**: 「対象」と書いた画面×テナントが、コードの**到達性ゲート**で実際に到達可能か裏取りする。`tenant === X` / `viewerCan*` / `canManage*` / sidebar の動線ゲートで、あるテナントからは画面に到達できない＝「その画面はそのテナントで UI 変更なし」なのに対象と書いていないか。BE が `tenantProcedure` で全テナント動作し e2e が通っても、UI 動線が無ければ UI スコープではない（OT-4585/PR #5079: 「Canvas も UI 変更」と書いたが `canManageWorkspaceSettings` が ONETAG_PLUS ゲートで Canvas 到達不能だった）。
- テナント差異（Canvas / OneTag+）・権限ゲートの出し分け。
- 1画面だけ直して他画面と不整合、が起きないか。

### 6. 受入条件の品質とトレーサビリティ
- 各成果物に観測可能・検証可能な AC が対応しているか。
- 境界値・異常系・フォールバック・feature interaction マトリクスの抜けセル。
- 検証手段が実行可能な形で書かれているか（EXTERNAL_QUERY 等の制約明記）。

## 集約（本体側 = Phase 5）
- 全 findings を重複排除。各主張を本体で file:line 実証（`.claude/rules/subagent-verification.md`・`~/.claude/rules/code-review-triage.md`）。誤検知は棄却理由を記録。
- **HIGH/MEDIUM の未解決がゼロになるまで**、issue 反映 → 変更箇所を再レビュー、をループ。
- 残った LOW は issue の「残論点」に明記するか修正。
- 完了報告に「潰した漏れ」を列挙（このskillの価値の証跡）。
