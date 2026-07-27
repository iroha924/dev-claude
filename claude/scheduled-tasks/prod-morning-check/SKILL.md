---
name: prod-morning-check
description: Fly + Sentry の朝サマリ
---

Mumei 本番 (mumei.fly.dev) の朝サマリを作成。1 分以内で完了させて。

1. `fly logs -a mumei --no-tail 2>&1 | grep -vE "GET /healthz" | tail -100` で直近ログを確認
- 4xx / 5xx の件数とエンドポイント別分布
- 100ms 超のレスポンスが急増してないか
- 例外スタックトレースが出てたら原因箇所を特定
- fly CLI が失敗したらこのステップをスキップし、取得できた範囲で報告 (失敗した旨を明記)

2. mcp__sentry__search_issues で過去 24h の unresolved issues:
- organizationSlug=hir4ta, projectSlugOrId=javascript-remix
- 新規で critical / high severity があれば mcp__sentry__get_sentry_resource で stack trace を取得
- Sentry MCP が失敗したらこのステップをスキップし、取得できた範囲で報告 (失敗した旨を明記)

3. `fly status -a mumei` で machine 状態、health check 通ってるか確認
- fly CLI が失敗したらこのステップをスキップし、取得できた範囲で報告 (失敗した旨を明記)

サマリを 10 行以内で出力:
- ○ 正常 (今日は触らなくて OK) / △ 要確認 / × 即対応必要 の判定
- key metric (リクエスト数 / エラー率 / 新規 issue 数)
- 気になる issue があれば該当 URL

何も異常がなければ「今日も健康」だけ返していい。
本番に影響する修正は勝手に実行せず、要対応項目のみ提示で止まる。