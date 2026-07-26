# 既存ハンドオーバーの鮮度判定とリフレッシュ手順

新規セッション開始時、既存 handover を見つけた場合の判定と対処。

## 鮮度レベル

| レベル | 判定基準 | 信頼度 | 対処 |
|---|---|---|---|
| 🟢 FRESH | 最終更新 < 24 時間 | 高 | そのまま信頼してよい |
| 🟡 SLIGHTLY_STALE | 最終更新 1-3 日 | 中 | 内容を確認、git log と突き合わせ |
| 🟠 STALE | 最終更新 3-7 日 | 低 | 内容要検証、最新状態と齟齬があるか調査 |
| 🔴 VERY_STALE | 最終更新 > 7 日 | 極低 | **信頼せず、再確認・更新してから使う** |

## 判定手順

```bash
# 最終更新日時を取得
stat -f "%Sm" <handover-dir>/README.md  # macOS
stat -c "%y" <handover-dir>/README.md  # Linux

# 比較対象: 現在の git log
git log -5 --format="%cI %s"
```

- handover の最終更新日 < 最新コミット日 → STALE の可能性
- PR/Issue の更新と handover の更新を比較

## STALE 時のリフレッシュフロー

### Step 1: 差分を洗い出す
```bash
# handover 作成日以降のコミット
git log --since="<handover-update-date>" --oneline
# PR の更新
gh pr view <number> --json updatedAt,state
```

### Step 2: 齟齬を特定
- handover に書かれた進捗 vs 実際のコミット状況
- handover の "Open Questions" vs 実際に解決済みか
- handover の "Next Actions" vs 既に完了しているか

### Step 3: 更新 or 破棄の判断
- 軽微な齟齬 → 追記更新
- 大幅な齟齬（スコープ変更等）→ 大規模書き換え、旧版を参考記録として保存
- 完全に無関係 → 旧 handover を退避（`archive/` へ移動）して新規作成

## 更新履歴の書き方

README.md の末尾に追加:

```markdown
## 更新履歴

- 2026-04-21: 初版（Phase 1 + Phase 2 構成）
- 2026-04-24: スコープ変更（Phase 1 除外、Filter CMS のみに）
  - 02-decisions.md 決定 X を追加
  - 04-next-actions.md のタスク 1-2 を削除、Phase 2 を優先度 1 に昇格
- 2026-04-28: 実装着手（優先度 1 完了、優先度 2 着手中）
  - 03-progress.md 更新
```

## ⚠️ STALE 時に絶対やってはいけないこと

- ❌ そのまま信じて実装着手する（齟齬で無駄作業発生）
- ❌ 旧版を削除する（経緯が失われる）
- ❌ 「多分大丈夫」と思い込む（必ず git log と突き合わせる）

## 次回セッションへの警告

STALE な handover を更新したら README に警告追加:

```markdown
## ⚠️ 重要: 鮮度について

**最終検証日**: 2026-04-28
最終コミット (<commit-hash>) と照合済。

次回セッションは必ず以下を実施:
1. `git log --oneline -5` で handover 後のコミットを確認
2. `gh pr view <number>` で PR 状態を確認
3. 齟齬があれば本ドキュメントを更新してから実装着手
```
