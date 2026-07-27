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

# CI workflow を書くときの規律

CI 設定そのものを書き換えるときの原則。CI の結果をどう信用するかは `rules/ci-discipline.md`。

## CI 上で実走できない変更は merge しない

- workflow が `pull_request.base.sha` を checkout する設計の場合、PR head のコード変更 (新 API endpoint、新 request shape 等) は **merge 後の次 PR で初めて実走** する
- 「CI 上で status=ok / 緑」は base ref (= main の old コード) の success を意味するだけで、新コード (PR head) の動作証明にならない
- 「merge して次 PR で fail-closed CI で気づける」は **監視できているのと同義ではない**: revert PR を出すしかなく、ダメージは生じている、CI 履歴も汚れる
- 検証手段が無い変更は **入れない** か、**別経路で検証してから入れる** (公式 SDK のローカル実行 / curl 手動叩き / staging 環境)
- 「公式 doc にこう書いてある」は実走確認の代替にならない (doc 同士で矛盾、preview API の挙動差異、SDK 経由と raw curl の差異 などがある)

## Retry budget は job timeout より十分小さく

- `curl --retry N --max-time M --retry-delay D` の worst-case 総時間 = `(N+1) * M + N * D`
- これが GitHub Actions `timeout-minutes` 値と接近すると、provider 単発遅延で job timeout により kill されて成果物が失われる
- 推奨: 総時間 ≤ job timeout の **50%** (50% は緩衝、provider warm-up や ubuntu runner の cold start 等に充当)
- 例: `timeout-minutes: 8` (480s) なら curl 総予算は 240s 以内 → `--retry 2 --max-time 90 --retry-delay 2` で 184s
- workflow を触る時は同じ計算を実施: 任意の network I/O retry 設定 (curl / wget / gh / aws / kubectl 等) について

## fail-closed は実装上の意図、運用上の証拠ではない

- スクリプトに `exit 1 on error` を書いただけでは、その error path が実際に triggered されることを意味しない
- error path をテストせずに merge すると、本番初遭遇 (= 初 production failure) で初めて挙動が分かる = 監視できていない
- 重要な error path は bats / unit test で **実際に triggered させる test** を 1 本書く

## ローカル検証は CI と同じ検知ツールを使う

- 「ローカルでは緑だったのに CI で落ちる」の典型パターンは、ローカルの pre-commit/pre-push フックが CI と**別の(弱い)検知ロジック**を使っていること
- 実例 (iroha, 2026-07-19): pre-commit の secret scan が独自の正規表現 grep (AWS/GitHub/Slack/PEM の固定パターンのみ) だった一方、CI は `gitleaks`(entropy ベースの `generic-api-key` ルールを含む) を使っていた → ローカルは通るが CI が落ちる、が複数 PR で再発していた
- 新しい CI check (secret scan、lint rule、脆弱性スキャン等) を追加/変更する時は、pre-commit/pre-push フックが **同じツール・同じ設定** を(軽量モードでよいので)実行するように揃える。「近い検知ロジックを自作する」で妥協しない
- 揃えられない場合 (ツールが重い、ライセンスの都合等) は、その乖離を hook のコメントに明記し、「CI 側でしか検知できない」ことを認識した上で運用する
