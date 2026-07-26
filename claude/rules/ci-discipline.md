# CI Discipline

CI workflow を触る / CI 結果を信用する時の原則。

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

## CI 失敗は「新規か既存か」を履歴で確認してから対応する

- 自分の diff と無関係に見える CI 失敗 (別パッケージ、Windows 固有の flaky test 等) に遭遇したら、まず **同じブランチの直近の CI 実行履歴** (`gh run list` / `gh run view <run> --job <job> --log`) を見て、同じテストが**過去の実行で通っていたか**を確認する
- 過去に (自分が触っていないコードで) 通っていたなら、それは自分の変更が原因ではない flaky/一過性の失敗である可能性が高い。再現性のない失敗に対して**推測でコードを変更しない** — 存在しない不具合の "修正" は新たな不具合を生みかねない
- この場合は `gh run rerun <run> --failed` で再実行し、実際に再現するかどうかで確定させる。再現しなければ「一過性 CI インフラ flake として確認済み、再実行で解消」と扱ってよい
- 逆に、自分の diff に含まれるコードパスで起きている失敗は、上記の「新規か既存か」チェックをスキップして直ちに調査・修正する

## push したら CI を完了まで見届ける

- push した時点で「作業完了」と報告しない。CI (`gh pr checks <PR番号>`) が **全項目 pass になるまで実際にポーリングして確認**する
- 「ローカルで lint/typecheck/test/build が通った」は CI が通ることの**予測**であって**証明**ではない (OS 差異 / CI 専用ツール / 並列実行タイミング等、ローカルで再現しない失敗クラスが存在する — 実例は [[path-and-symlink-safety]] の Windows 8.3 短縮名、および本ファイル冒頭の secret scan 乖離)
- 複数コミットを連続で push する場合も、**それぞれの push 後に CI 結果を確認してから次に進む** (まとめて push して最後に一度だけ見る、をしない) — 原因の切り分けが困難になる
- CI が新たな失敗を出したら、その場で原因を切り分けて修正し、再度 push → 完了確認のループを回す。「あとでまとめて直す」で止めない

## 関連

- review triage 側の規律は [[code-review-triage]]
