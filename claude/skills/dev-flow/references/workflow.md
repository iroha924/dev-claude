# 開発フロー（命名規則・PR・レビュー依頼）

出典: Notion「開発の進め方について」「コミュニケーションの取り方について」＋ `.claude/rules/git-workflow.md`。

## 全体フロー（実装〜マージ）

```
1. Linear チケットをアサインで受領（Slack 経由）
2. 内容理解・不明点確認（PdM / 開発チーム）
3. ブランチを切る
4. 実装・ローカル動作確認
5. コミット
6. PR 作成（WIP 状態）
7. CI 通過確認
8. 説明・スクショ・動作確認内容を PR に記載
9. PR に「レビュー」または「review」とコメント
10. Ready to review に切替 → Slack @onetag-dev へ通知
11. レビュー対応 → Approve → マージ
```

着手前の確認推奨: 仕様の曖昧点（UI/文言/例外）/ 対象範囲（advertiser/publisher/各テナント）/ PR の分け方（1PR か分割か）。

## 命名規則

| 項目 | フォーマット | 例 |
|------|------------|-----|
| ブランチ | `{type}/{ot-nnnn}-{範囲}-{内容}`（小文字・ハイフン） | `fix/ot-3952-publisher-pagination-pagesize` |
| PR タイトル | `{type}(@scope/package): {英語説明} [OT-NNNN]` | `feat(@onetag/advertiser-web): add pagination to approvals page [OT-3940]` |
| コミット | `{type}: {英語説明} [OT-NNNN]` | `fix: correct dependency array for re-fetch [OT-3952]` |

**type**: `fix`（バグ修正）/ `feat`（新機能）/ `refactor`（振る舞い不変）/ `chore`（雑務・依存）/ `docs`（ドキュメント）。

## コミット

- 論理単位（1 コミット = 1 意図）。WIP 積み上げはレビュー前に整理。できる限りコミット単体で CI が通る単位。
- `git add` と `git commit` を `&&` で繋がない（husky/lint-staged が間で変更するため分ける）。
- `--no-verify` で hook をスキップしない。amend より新規コミット優先。
- 変更ファイルは commit 前に `npx prettier --write`（worktree で husky が発火しない場合の保険）。

## PR

- **必ず `/pr-create` スキルを使う**（`gh pr create --body-file` で本文引用崩れを回避、テンプレ準拠）。手動 `gh pr create` はしない。
- PR 本文の必須セクション（`.github/PULL_REQUEST_TEMPLATE.md`）:
  - **受入条件**: チェックリスト（観測可能な振る舞い）
  - **テスト実施状況**: 自動テスト追加/更新・ローカル全件 pass・手元で動作確認 の3項目 + 各「何をやったか」の log
- レビュー依頼前チェック: CI 全通過 / PR 説明に変更内容・動作確認記載 / AI レビュー（Gemini Code Assist 等）の指摘に対応済みか方針記載。

## Slack レビュー依頼テンプレ（下書き提示のみ・投稿は確認後）

```
@onetag-dev
お疲れ様です、[氏名]です。
[チケット番号] の PR、CI が緑になりましたのでレビューをお願いいたします🙏
・[チケット番号]:[PR URL]
■ 補足
・[AI レビュー対応状況 / 動作確認状況 / 補足事項]
よろしくお願いいたします。
```

## 稼働報告（参考）

稼働終了時にその日の内容を所定 Notion に記載 → Slack 自動通知。フォーマット:
```
## 稼働内容(M/D)
- MTG参加            ← 当日 MTG があった場合のみ
- 大項目(補足)        ← 「- 」開始、チケット番号/作業テーマ単位
    - 詳細項目        ← 半角スペース4 + 「- 」
    ・更に細かい補足   ← 半角スペース4 + 「・」
- 次回以降の予定      ← 必ず最後に記載
```
「実装」「対応」など自走ベースの表現で書く。
