# 探索プロトコル（Phase 2）

目的: issue の機能について、横断対象マップの各層を **並列**に深掘りし、成果物・受入条件・legacy parity の根拠を file:line で集める。

## 進め方

1. issue 本文から「対象エンティティ / 機能名 / 対象 rowid / 参照している legacy 挙動」を抽出。
2. 下記エージェントを **1メッセージ内でまとめて spawn**（並列）。read-only の横断調査は `Explore`、legacy repo の実装追跡は `general-purpose`。
3. 各エージェントの戻り値を本体で受け、`.claude/rules/subagent-verification.md` に従い主要な主張を file:line で再確認。
4. 層ごとに「対象 / 対象外 + 根拠」を一覧化 → Phase 3 の成果物へ。

## 各エージェントへ渡す共通指示

```
【対象 issue】<id とタイトル、本文の該当抜粋>
【調べる観点】<この層で確認すべき点（下記テンプレ）>
【返す形式】
- 事実: 「<内容>（<file>:<line>）」形式で file:line 必須
- 推測: 「(推測) <内容>」と明記
- 対象/対象外の判断とその根拠
- 成果物・受入条件に効く発見を優先
不明点は「未確認」と明記。憶測を事実として書かない。
```

## 層別の調べる観点

### monopoly-source（app/trpc/cube/db）
- 対象エンティティの schema（tenant 列・関連・index）と RLS 有無。
- 該当 tRPC router の procedure・認可（role/tenant）・入出力・エラーコード。
- その値/機能を**表示・入力・出力する画面を全て**列挙（advertiser/publisher、agency 系含む）。CSV・権限ゲートも。
- Cube: 画面が読む view/cube と dimension、値の出所（dbt マートのどのカラム/JSON か）。
- tracker/sdk/workflow に影響があるか（CUJ-1・後方互換）。

### dbt-onetag-project
- 対象の値が通る staging→int→mart のパス。`fact_events` / 該当 dim。
- `EXTERNAL_QUERY` で読んでいる Postgres テーブルと、新規に staging 化が要るか。
- 変換を dbt で行う場合の改修箇所（どの int/mart のどのカラム・JSON struct か）。
- RLS/tenant の扱い（BYPASSRLS 前提の確認）。

### onetag-cube
- 該当 cube/view の SQL・dimension・`shown` 設定・refresh_key。
- Playground と SDK/API の挙動差（`shown: false` の hidden member 等、`.claude/rules/testing.md`）。

### asta（Java/Spring）
- 対象機能の Controller / Service / Entity / Repository / バッチ / 画面(jsp/テンプレ)。
- その設定値が **どこで消費されるか**（画面表示・CSV・集計・postback・action_id 生成 等）。
- OneTag に無い前提（3層単価など）があれば明示。

### ALLADiN（PHP）
- 対象機能の実装ファイル（`*.php`）と、**現役で残っている画面/処理か**。
- asta へ移行済みか、ALLADiN 側にのみ残る挙動か。

## 完了条件
- 横断対象マップの全層に「対象/対象外 + 根拠」がついた。
- 「① 事実（legacy がどこで何を消費するか）」を file:line で裏取りできた。
- 成果物候補と、それぞれに対応する受入条件候補が出そろった。
