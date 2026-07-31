# 実例集（小・中・大規模）

各規模で「入力（セッション概要）→ 出力（handover ドキュメント）」の具体例を示す。

## Contents

- ○ Small 例: バグ修正 1 件 — `README.md` 1 枚
- △ Medium 例: フィルタ UI リファクタ — `README.md` + `decisions.md` + `next-actions.md`
- × Large 例: 検索基盤移行 — 6 ファイル構成

## ○ Small 例: バグ修正 1 件

### 入力

- 状況: CSV エクスポート API で日付が UTC 固定になっていた
- 作業: タイムゾーン引数を追加して JST 出力に対応
- 変更: `server/api/export.ts` 1 ファイル、テスト 1 ファイル
- 所要: 2 時間、決定 1 件（タイムゾーン文字列で受けるか IANA ID で受けるか → IANA ID 採用）

### 出力: `README.md` 1 枚

```markdown
# CSV エクスポート タイムゾーン対応

## 1 行サマリー
CSV エクスポート API にタイムゾーンパラメータを追加し、UTC 固定から任意タイムゾーン出力に対応。

## 背景（Why）
- 日本の管理画面から UTC 日付が返り、利用者が毎回 +9h 補正していた
- Issue #1234 で複数部門から報告あり

## 決定
- タイムゾーン指定は **IANA ID**（例 `Asia/Tokyo`）で受ける
  - Why: 夏時間を持つ国で "JST" のような略称が曖昧。IANA が業界標準
  - 却下: 固定文字列列挙 → 新規 TZ 追加時にリリース必要になる

## 完了したこと
- `server/api/export.ts` に `timezone` クエリパラメータ追加
- `server/api/export.spec.ts` に `Asia/Tokyo` / `UTC` / invalid 3 ケース追加

## 次にやること
- [ ] フロント側 UI にタイムゾーン選択 UI を追加（別 Issue #1235）
- [ ] ドキュメント更新（API reference）

## 関連リンク
- Issue: #1234
- PR: #5678
```

## △ Medium 例: フィルタ UI リファクタ

### 入力

- 期間: 3 日
- 変更: 6 ファイル（composable + コンポーネント 3 + テスト 2）
- 決定: 3 件（状態管理の場所、計算タイミング、非表示ロジックの切り分け）
- 却下: 2 件
- 失敗: `watch` で再計算していたが無限ループ、`computed` に変更

### 出力: 3 ファイル

**`README.md`**:
```markdown
# フィルタ UI リファクタ

## 推奨読み順
1. この README
2. `decisions.md` — なぜこの設計か
3. `next-actions.md` — 何をやるか

## 1 行サマリー
フィルタ状態の集約を composable に寄せ、非表示ロジックを `filterCounts` 駆動に変更。

## 現状
- composable `useFilterItems.ts` の書き換え完了
- E2E テスト 2 件 passing
- ⚠ Storybook の snapshot 更新が未完了

## 関連
- PR: #6245
- Slack: #frontend チャンネル

## 更新履歴
- 2026-04-18: 初版
- 2026-04-20: Storybook snapshot の TODO を追記
```

**`decisions.md`**:
```markdown
# 意思決定

## D1: 状態管理を composable に集約（2026-04-18）
- Why: 親コンポーネントに prop drilling していたのが保守性を落としていた
- 却下: Pinia store 化 → このフィルタのためだけの global state は過剰

## D2: 非表示判定を filterCounts 駆動に（2026-04-19）
- Why: ハードコードされた `categoryFilterMapping` は実データとズレる
- 却下: API 側で hidden_sections を返す → round-trip が増える

## D3: 再計算タイミングは computed（2026-04-19）
- Why: watch で無限ループを起こした（失敗アプローチ #F1 参照）

## 失敗アプローチ
### F1: watch で filterCounts を監視して isVisible を再計算
- 症状: 無限ループ、DevTools でフリーズ
- 原因: isVisible の変更が parent を再描画し filterCounts が新規参照に
- 教訓: 派生値は computed、副作用だけ watch
```

**`next-actions.md`**:
```markdown
# 次にやること

## 優先度 1
- [ ] Storybook snapshot 更新: `yarn sb:test -u` 実行し差分を確認
  - 対象: `FilterV2.stories.ts`
  - 完了条件: CI green

## 優先度 2
- [ ] モバイル版 QuickFilter の同等リファクタ
  - 対象: `components/product/QuickFilterV2.vue:178`
  - `categoryFilterMapping` の import を削除
```

## × Large 例: 検索基盤移行

### 入力

- 期間: 2 週間以上
- Phase 1-3 を経て Phase 4 計画中
- 変更: 40+ ファイル、3 つの PR
- 決定: 8 件（MongoDB Atlas Search 採用、インデックス設計、フィルタ互換性、SageMaker 除去、etc）
- 却下: 5 件
- 失敗: 3 件（`regex` operator でパフォーマンス悪化、fuzzy 検索の prefixLength 未設定で誤マッチ、etc）
- ステークホルダー: 事業部 + エンジニア 4 名

### 出力: 6 ファイル

構成は `TEMPLATE.md` 参照。各ファイルの要点:

- **README.md**: Phase 1-4 の全体像、Phase 4 は何を残しているか、次セッションの読み順
- **01-background.md**: なぜ移行したか（SageMaker コスト、精度問題）、ビジネス要件、関連 Issue #6000 系列
- **02-decisions.md**: 8 件の決定それぞれに Why / 却下案 / 関連コミット。失敗アプローチ独立セクション
- **03-progress.md**: Phase 1 完了 / Phase 2 完了 / Phase 3 PR マージ済 / Phase 4 スコープのみ定義
- **04-next-actions.md**: Phase 4 タスク（ピン留め拡張、フィルタ動的非表示）を優先度付きで。対象ファイル、変更内容、完了条件を明記
- **05-open-questions.md**: `display_priority` フィールドを削除するか残すか（@deprecated 扱い）、フィルタ CMS の DB スキーマ確定待ち

**更新履歴の例**:
```markdown
## 更新履歴
- 2026-04-10: 初版（Phase 1-2 実装時点）
- 2026-04-15: Phase 3 着手に伴い decisions に D4-D5 追加
- 2026-04-18: スコープ変更（Phase 5 を分離、DB 設計は別案件に）
  - 02-decisions.md: D8 追加（商品起点モデル採用）
  - 04-next-actions.md: DB 設計タスクを削除
- 2026-04-20: Phase 3 PR #6245 マージ、Phase 4 の next-actions 更新
```

## 選び方のヒント

迷ったら以下を自問:

1. **1 週間後の自分が README 1 枚で再開できるか？** → Yes なら Small
2. **意思決定の Why を decisions に分離したくなるか？** → Yes なら Medium
3. **別の Claude セッション / 別の人に引き継ぐ可能性があるか？** → Yes なら Large

**原則**: ドキュメントの厚さは「読む側が必要な情報」で決める。書く側の負担ではない。
