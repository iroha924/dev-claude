---
name: weekly-cost-review
description: 週次コスト集計、異常増を検知
---

Mumei の週次コストレビュー。今日から過去 7 日で集計。

1. Supabase の Message テーブルを集計。mumei-verify-schema skill または直接 prisma で
```
SELECT DATE(createdAt) AS day, SUM(costUsd) AS cost, COUNT(*) AS msgs
FROM "Message" WHERE createdAt > NOW() - INTERVAL '7 days'
GROUP BY 1 ORDER BY 1;
```

2. ストア別も集計 (Shop.domain JOIN)
```
SELECT s.domain, SUM(m.costUsd), COUNT(m.id)
FROM "Message" m JOIN "Conversation" c ON c.id = m."conversationId"
JOIN "Shop" s ON s.id = c."shopId"
WHERE m."createdAt" > NOW() - INTERVAL '7 days'
GROUP BY 1 ORDER BY 2 DESC LIMIT 10;
```

3. `fly logs -a mumei --no-tail | grep -vE "healthz" | wc -l` で直近リクエスト数概算

4. 前週比で異常増 (2 倍超) があれば原因調査 (特定ショップ / 特定 user の burst / webhook 再送ループ等)
- 前週値は前回の docs/benchmarks/weekly-cost-*.md (日付が最新のもの) を読んで取得する。初回や欠損時は比較をスキップし、その旨をサマリに明記

5. 結果を docs/benchmarks/weekly-cost-YYYY-MM-DD.md に保存 (YYYY-MM-DD は今日の日付、JST) し、commit する

出力は 15 行以内のサマリで十分。週次トレンドが分かる簡潔な表 + 異常点だけ。