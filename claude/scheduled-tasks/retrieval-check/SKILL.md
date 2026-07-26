---
name: retrieval-check
description: 週次Retrieval品質回帰Check
---

Mumei の retrieval 品質回帰チェック。以下を実行:

1. `npx tsx scripts/eval/compare-configs.ts` で最新 4 config の recall@10 / MRR を計測 (5 分以内で完了)
2. `npx tsx scripts/eval/regression-check.ts` で前週 baseline と比較
3. exit code 0 (退行なし): 1 行サマリで「週次 eval OK (recall@10 XX%、MRR X.XXX)」
4. exit code 1 (退行検知): 原因候補を特定する調査を開始
   - 新規追加された商品で goldset カバーしてない可能性 → `scripts/eval/data/retrieval-goldset.json` に追加検討
   - `app/lib/retrieve.server.ts` / `rerank.server.ts` / プロンプト系 file の直近 1 週間の diff を確認
   - 結果を Markdown で `docs/benchmarks/regression-{日付}.md` に保存して提案まで

長期的な比較のため `scripts/results/compare-*.json` は削除しない。