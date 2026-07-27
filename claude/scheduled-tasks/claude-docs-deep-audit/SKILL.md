---
name: claude-docs-deep-audit
description: 週次ディープ監査。rules/skills/hooks/agents/CLAUDE.md 全体を knowledge/ の最新プラクティスと突き合わせ、修正を 1 本の PR にまとめる
---

# claude-docs-deep-audit — 週次ディープ監査

毎週日曜 9:00 JST に新規セッションで実行される。日次の `claude-docs-watch` が「新着への追従」を担うのに対し、こちらは「リポジトリ全体の網羅的な突き合わせ」を担う。

書き込み権限の区分は claude-docs-watch と同じ: `freshness.json` と `claude-docs-watch/state.json` は main へ直接、rules/skills/hooks/agents/CLAUDE.md/settings.json の変更は必ず PR。

## 手順

### 0. 準備

1. `git checkout main && git pull origin main`
2. `knowledge/` 全ファイルと `claude/scheduled-tasks/claude-docs-deep-audit/freshness.json` を読む

### 1. 構造監査(既存スキルの活用)

以下の監査スキルを実行し、指摘を収集する:

- `rules-audit --all`
- `claude-md-audit`(~/.claude/CLAUDE.md 相当として claude/CLAUDE.md)
- `skill-audit`(claude/skills/ 配下)
- `hooks-audit`(claude/hooks/ と settings.json のフック設定)
- `agents-audit`(claude/agents/ 配下)

スキルが直接呼べない環境なら、各 SKILL.md を読んでチェックリストを自分で適用する。

### 2. ナレッジ突き合わせ

`knowledge/` の全項目について適用状況を検証する:

- 「反映済み」の項目: 参照先ファイルに実際にその内容があるか。消えていたら不整合として指摘
- 「検討中」の項目: 反映すべきか改めて判断。価値があれば今回の PR に含める。3 週以上「検討中」のままの項目は「見送り(理由)」に倒すか反映するか決める
- 「見送り」の項目: 理由が今も成立しているか

### 3. 陳腐化スキャン

- **モデル名**: rules/skills/agents/CLAUDE.md 内のモデル名・モデル ID が現行世代か。deprecated なら置き換えを提案
- **リンク切れ**: ドキュメント内の URL を確認(HEAD 相当の軽い取得で可)。リダイレクトは新 URL へ更新、404 は代替を探す
- **仕様変更**: settings.json のキー、hooks のイベント名、skills のフロントマターが現行仕様か。判断には記憶を使わず公式ドキュメント(<https://code.claude.com/docs/llms.txt> から辿る)を参照する

### 4. freshness.json 更新

今回検証した各ファイルについて `{"<repo相対パス>": "YYYY-MM-DD"}` を更新する。監査できなかったファイルは日付を進めない。90 日以上検証されていないファイルがあれば通知の要点に含める。

### 5. スコアカードとダッシュボード

監査結果を 100 点満点でスコア化し(構造監査・ナレッジ不整合・陳腐化の全指摘を対象に、基礎点 100 から HIGH 1 件 -4、MEDIUM 1 件 -1.5、LOW 1 件 -0.5 を減点。下限 0)、`claude-docs-watch/history.json` の `scorecards` 配列に**追記**する(置き換え禁止。スコア推移を蓄積するため): `{"date", "score", "prev_score", "open_findings", "highlights": [一行 x 最大3]}`。`prev_score` は直前エントリの `score`。その後 claude-docs-watch の `references/dashboard.md` の仕様でダッシュボードを再生成・更新する。

### 6. 修正 PR

価値ゲートとリジェクト記憶、敵対的セルフレビュー、PR 作成ツールが使えない場合のフォールバックは claude-docs-watch の手順 5 と同一基準。生き残った修正をブランチ `claude/deep-audit-YYYYMMDD` にまとめ、PR を 1 本作成する。指摘ゼロなら PR は作らず、freshness.json と scorecard の更新だけ main へ commit & push する。

### 7. 通知

最後の応答に要点をまとめる: スコアと前回比、指摘件数の内訳、PR の URL(作った場合)、90 日以上未検証のファイル。
