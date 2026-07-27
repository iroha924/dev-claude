---
name: retrieval-check
description: 週次 retrieval 品質回帰チェック
---

Mumei の retrieval 品質回帰チェック。以下を実行:

1. `npx tsx scripts/eval/compare-configs.ts` で最新 4 config の recall@10 / MRR を計測 (5 分以内で完了)
2. `npx tsx scripts/eval/regression-check.ts` で前週 baseline と比較
3. exit code 0 (退行なし): 1 行サマリで「週次 eval OK (recall@10 XX%、MRR X.XXX)」
4. exit code 1 (退行検知): 原因候補を特定する調査を開始
   - 新規追加された商品で goldset カバーしてない可能性 → `scripts/eval/data/retrieval-goldset.json` に追加検討
   - `app/lib/retrieve.server.ts` / `rerank.server.ts` / プロンプト系 file の直近 1 週間の diff を確認
   - 結果を Markdown で `docs/benchmarks/regression-YYYY-MM-DD.md` に保存して提案まで (YYYY-MM-DD は今日の日付)
5. exit code が 0 / 1 以外 (異常終了): 退行とは区別して「実行エラー」として報告 (exit code とエラー出力を添える)。原因調査は退行時と同様に行うが、品質退行と断定しない

長期的な比較のため `scripts/results/compare-*.json` は削除しない。