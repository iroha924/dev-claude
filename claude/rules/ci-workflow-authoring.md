---
paths:
  - ".github/workflows/**"
  - ".github/actions/**"
  - "**/action.yml"
  - "**/action.yaml"
  - "**/.gitlab-ci.yml"
  - "**/Jenkinsfile"
  - ".circleci/**"
  - ".buildkite/**"
  - "**/azure-pipelines.yml"
  - "**/azure-pipelines.yaml"
  - "**/bitbucket-pipelines.yml"
  - "**/.drone.yml"
  - "**/cloudbuild.yaml"
---

# CI workflowを書くときの規律

CI設定そのものを書き換えるときの原則。CIの結果をどう信用するかは`claude/CLAUDE.md`「外へ出すもの」。

**プロジェクトが独自のworkflow規約を持つなら、そちらが優先する**（`claude/CLAUDE.md`「止まるとき」）。

## CI上で実走できない変更はmergeしない <!-- invariant: ci-run-before-merge -->

- workflowが`pull_request.base.sha`をcheckoutする設計の場合、PR headのコード変更 (新API endpoint、新request shape等) は **merge後の次PRで初めて実走** する
- 「CI上でstatus=ok / 緑」はbase ref (= mainのoldコード) のsuccessを意味するだけで、新コード (PR head) の動作証明にならない
- 「mergeして次PRでfail-closed CIで気づける」は監視できているのと同義ではない: revert PRを出すしかなく、ダメージは生じている、CI履歴も汚れる
- 検証手段が無い変更は入れないか、別経路で検証してから入れる (公式SDKのローカル実行 / curl手動叩き / staging環境)
- 「公式docにこう書いてある」は実走確認の代替にならない (doc同士で矛盾、preview APIの挙動差異、SDK経由とraw curlの差異 などがある)

## Retry budgetはjob timeoutより十分小さく

- `curl --retry N --max-time M --retry-delay D`のworst-case総時間 = `(N+1) * M + N * D`
- これがGitHub Actions `timeout-minutes`値と接近すると、provider単発遅延でjob timeoutによりkillされて成果物が失われる
- 推奨: 総時間 ≤ job timeoutの **50%** (50% は緩衝、provider warm-upやubuntu runnerのcold start等に充当)
- 例: `timeout-minutes: 8` (480s) ならcurl総予算は240s以内 → `--retry 2 --max-time 90 --retry-delay 2`で184s
- workflowを触る時は同じ計算を実施: 任意のnetwork I/O retry設定 (curl / wget / gh / aws / kubectl等) について

## fail-closedは実装上の意図、運用上の証拠ではない

- スクリプトに`exit 1 on error`を書いただけでは、そのerror pathが実際にtriggeredされることを意味しない
- error pathをテストせずにmergeすると、本番初遭遇 (= 初production failure) で初めて挙動が分かる = 監視できていない
- 重要なerror pathはbats / unit testで **実際にtriggeredさせるtest** を1本書く

## ローカル検証はCIと同じ検知ツールを使う

- 「ローカルでは緑だったのにCIで落ちる」の典型パターンは、ローカルのpre-commit/pre-pushフックがCIと**別の(弱い)検知ロジック**を使っていること
- 実例 (iroha, 2026-07-19): pre-commitのsecret scanが独自の正規表現grep (AWS/GitHub/Slack/PEMの固定パターンのみ) だった一方、CIは`gitleaks`(entropyベースの`generic-api-key`ルールを含む) を使っていた → ローカルは通るがCIが落ちる、が複数PRで再発していた
- 新しいCI check (secret scan、lint rule、脆弱性スキャン等) を追加/変更する時は、pre-commit/pre-pushフックが同じツール・同じ設定を(軽量モードでよいので)実行するように揃える。「近い検知ロジックを自作する」で妥協しない
- 揃えられない場合 (ツールが重い、ライセンスの都合等) は、その乖離をhookのコメントに明記し、「CI側でしか検知できない」ことを認識した上で運用する
