# claude-code-features — Claude Code の機能

## v2.1.219: Opus 5 対応と新設定・新フックイベント(2026-07-24)

- 出典: [claude-code v2.1.219 release](https://github.com/anthropics/claude-code/releases/tag/v2.1.219)(2026-07-24)
- 追加日: 2026-07-27
- 適用状況: 検討中(`settings.json` と hooks への影響は週次監査で判断)

- Claude Opus 5 がデフォルトの Opus モデルに
- 新設定: `sandbox.network.strictAllowlist`、`workflowSizeGuideline`
- 新フックイベント: `DirectoryAdded`
- ネストされたサブエージェントが深さ 3 まで可能に
- `/code-review` はバックグラウンドのサブエージェントとして実行される(v2.1.218)
