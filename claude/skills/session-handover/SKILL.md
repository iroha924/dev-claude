---
name: session-handover
description: Create or update structured handover docs (6-file default) so a fresh session can resume work with full context — Why / decisions / failed approaches / next actions / open questions preserved. Use when ending a long session, user says "まとめて"・"引き継ぎ"・"handover", 5+ files modified, major decisions made, or before switching projects. Not for trivial 1-2 turn tasks.
when_to_use: >
  「まとめて」「引き継ぎ」「handover」「次のセッション用に残して」と言われたとき。長いセッションの終わり、5 ファイル以上変更したとき、大きな決定をしたとき、別プロジェクトに移る前。
license: MIT
metadata:
  author: hirata
  version: "2.0"
---

# セッション引き継ぎ

次のセッション（Claude or 開発者）が迷わず再開できる引き継ぎドキュメントを生成・更新する。Why / 却下案 / 失敗を必ず残し、読み順を明示し、追記で履歴を保存する。

## クイックスタート

```
User: 引き継ぎ作って
→ この skill を起動
→ scripts/collect-state.sh で git/PR 情報を自動収集
→ 案件規模を判定（references/SIZING.md に沿って小/中/大）
→ 出力先を確認（デフォルト: <project-root>/.claude/handover/）
→ 6 ファイル or 1 ファイル構成で生成
→ scripts/validate.sh で自己検証
→ ユーザーに次回の読み順を報告
```

## いつ使うか

1. **ユーザー明示**: 「まとめて」「引き継ぎ」「handover」「save context」
2. **長時間セッション**: 5+ ファイル変更 or 30+ ターン
3. **重要な意思決定があった**: 設計・スコープ・優先順位
4. **プロジェクト切替前**: 別案件に移る直前
5. **コンテキスト圧迫時**: auto-compact 近い

**使わない**: 1-2 ターンの軽微なやりとり、保存する意味のある状態がない場合

### auto memory があるのに、なぜ手で書くのか

Claude Code の auto memory は既定で有効で、リポジトリ単位の事実を自動保存する。だがそれは**マシンローカル**（他の PC と同期されない）で、粒度も「事実」単位である。このスキルが残すのは、auto memory が拾わないもの — **却下した代替案、失敗したアプローチ、その決定に至った理由、未確認の前提**。次のセッションが同じ回り道をしないための情報であり、成果物として git に載せるか共有するかを人が選べる形で残す点が違う。

したがって、auto memory に書けば済む内容（ビルドコマンド、環境の癖）をここに複製しない。

## 出力先の決定

**推奨の優先順位**:

1. **ユーザーが明示的に指定** → そこに作成
2. **デフォルト: `<project-root>/.claude/handover/`** ★推奨
   - プロジェクト内なので発見容易（迷子にならない）
   - 既存の `.claude/` 配下に他スキル資産が並ぶため自然
   - **.gitignore に追加するか必ずユーザーに確認**
3. **git リポ外 or 個人メモ**: `~/Documents/<project-name>-handover/`
4. **チーム共有で版管理したい**: `<repo-root>/docs/handover/<YYYY-MM-DD>-<slug>/`

**注意点**:
- `.claude/handover/` を gitignore しないと、機密情報が誤って push される可能性
- 出力直後に `.gitignore` を確認・追記するフローを入れる
- ユーザーが指定しない限り、**Claude 側で独断で決めない**（特に Git 管理の可否）

## ファイル構成（案件規模で選ぶ · 詳細は `references/SIZING.md`）

| 規模 | 目安 | 構成 |
|---|---|---|
| ○ Small | 1 日以内・変更 3 ファイル以下・決定 1-2 件 | `README.md` 1 枚 |
| △ Medium | 数日・変更 5-20 ファイル・決定 3-5 件 | `README.md` + `decisions.md` + `next-actions.md` の 3 枚 |
| × Large | 1 週間以上・設計変更あり・複数ステークホルダー | 6 ファイル構成（下記） |

**6 ファイル構成（Large 案件）**:
```
<handover-dir>/
├── README.md              # エントリポイント（5 分でキャッチアップ）
├── 01-background.md       # 背景・Why・経緯
├── 02-decisions.md        # 意思決定と rationale（★ 最重要）
├── 03-progress.md         # 現状と進捗
├── 04-next-actions.md     # 次にやること（優先度付き）
└── 05-open-questions.md   # 未確認事項・懸念点
```

テンプレ本体は `references/TEMPLATE.md` から丸ごとコピーして埋める。

## 実行手順

### Step 1: 既存ハンドオーバーの確認

```bash
# デフォルト候補を探索
ls <project-root>/.claude/handover/ 2>/dev/null
ls ~/Documents/<project-name>-handover/ 2>/dev/null
ls <project-root>/docs/handover/ 2>/dev/null
```

- 存在する → **更新モード**（Step 5 へ）
- 存在しない → **新規作成モード**（Step 2 へ）

### Step 2: プロジェクト状態の自動収集

```bash
bash "${CLAUDE_SKILL_DIR}/scripts/collect-state.sh" <target-dir>
```

収集される情報:
- timestamp, target_dir, is_git_repo
- branch, head_commit, remote_url, recent_commits（10 件）
- uncommitted_changes, recently_modified_files（20 件）
- ahead/behind from origin
- pr_info（gh pr view）
- project_type（node / rust / python / go 等）

これらを各ドキュメントに自動埋め込みする。

### Step 3: 案件規模を判定して構成を選ぶ

`references/SIZING.md` の判定フローを適用。迷ったら Medium（3 ファイル）。

### Step 4: ドキュメント生成

`references/TEMPLATE.md` のテンプレートを基に、以下 5 点を**必ず書く**（差別化のコア）:

1. **各意思決定の Why**（rationale）
2. **却下した代替案と理由**
3. **失敗したアプローチ**（次の Claude が繰り返さないため）
4. **未確認の前提と、確認方法**
5. **次回セッション推奨読み順**（README 冒頭）

書き方のベストプラクティス: `references/BEST_PRACTICES.md`
実例 3 つ（小/中/大規模）: `references/EXAMPLES.md`

### Step 5: 更新モード時のフロー

1. 既存 `README.md` を読んで現状理解
2. 本セッションで変わった箇所を特定:
   - 新しい意思決定 → `02-decisions.md` に**追記**（削除しない）
   - 進捗の変化 → `03-progress.md` を更新
   - 新 Next Actions → `04-next-actions.md` を更新
   - 解決した Open Questions → チェックマーク付与して残す（削除しない）
3. 更新履歴を README に追記:
   ```
   ## 更新履歴
   - YYYY-MM-DD: <変更概要>
   ```
4. **削除ではなく追記**。過去の判断経緯を残す

### Step 6: 自己検証

```bash
bash "${CLAUDE_SKILL_DIR}/scripts/validate.sh" <handover-dir>
```

自動チェック項目（詳細は `references/VALIDATION.md`）:
- README の読み順・更新履歴
- 各決定の Why / 却下案 / 失敗の記録
- Next Actions の具体性（ファイルパス言及）
- シークレット検出
- ファイルサイズ（500 行以内）

**FAIL が出たら修正してから報告**。

### Step 7: ユーザー報告

必ず報告する内容:
- 作成/更新したファイルの絶対パス一覧
- 次回セッションで Claude に読ませる推奨順序
- `.gitignore` 追記の要否（`.claude/handover/` の場合は注意喚起）
- 検証結果（validate.sh の PASS/FAIL/WARN 数）

## Failure Recovery（途中で止まった場合）

### ケース A: 一部ファイルだけ作成されて中断
- `ls <handover-dir>/` で既存ファイルを確認
- 足りないファイルのみ生成
- `README.md` が無ければそこから着手（エントリポイント優先）

### ケース B: 情報収集（collect-state.sh）が失敗
- git リポ外の可能性 → git コマンド部分をスキップ
- `target_dir` のみ埋め、git 情報は「N/A」とドキュメントに明記
- ユーザーに「git 情報は未収集」と報告

### ケース C: ユーザーが途中で方針変更
- 既存ファイルを破棄せず、`README.md` の更新履歴に「方針変更」を記録
- 変更後の方針に沿って各ファイルを更新（追記ベース）

### ケース D: validate.sh が FAIL
- FAIL 理由を確認（特に Why 不足・具体性不足）
- 該当ドキュメントを補強
- 再度 validate.sh → PASS 確認してからユーザー報告

## アンチパターン

- ✗ 会話ログをそのままコピー（要点抽出なし）
- ✗ 「詳細は Slack 参照」で本文空（リンク切れリスク、情報ソースを内包すべき）
- ✗ 決定だけ書いて Why を省略
- ✗ 失敗した試みを削除（次が繰り返す）
- ✗ 機密情報（API key, token, 個人情報）を書く
- ✗ 出力先をユーザー確認なしで独断決定
- ✗ 更新時に上書き（過去の判断経緯を削除）
- ✗ 曖昧動詞（「改善する」「調査する」）で Next Actions を書く

## 参考ファイル

- `references/TEMPLATE.md` — 6 ファイル構成のコピペ用テンプレート
- `references/SIZING.md` — 案件規模別の構成選択ガイド
- `references/BEST_PRACTICES.md` — 書き方の 10 原則とアンチパターン
- `references/EXAMPLES.md` — 実例 3 つ（小・中・大規模）
- `references/VALIDATION.md` — 品質チェックリスト
- `references/STALENESS.md` — 既存 handover の鮮度判定とリフレッシュ手順
- `scripts/collect-state.sh` — プロジェクト状態自動収集
- `scripts/validate.sh` — ドキュメント品質自動検証
