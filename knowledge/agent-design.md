# agent-design — エージェント設計

## 動的ワークフロー: タスクごとにハーネスを書き起こす(2026-07-28)

- 出典: [A harness for every task: dynamic workflows in Claude Code](https://claude.com/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code)(2026-06-02)
- 追加日: 2026-07-28(同日に一次ソースで再検証。公開日を確定し、適用対象のタスク一覧を本文の記述に差し替えた)
- 適用状況: 検討中

- ハーネスとはタスクを解くための枠組み。既定の Claude Code のハーネスは**コーディング向けに構築されている**。動的ワークフローは、その 1 つのタスクのためにカスタムビルドされたハーネスを書けるようにするもの
- 静的なワークフロー(従来の Claude Agent SDK)はあらゆるエッジケースを扱う必要があるため「通常より汎用的」になる。動的ワークフローはその 1 タスク専用なので具体的にできる
- 世代依存: 「Opus 4.8 は、あなたのユースケース向けに特別に作られたカスタムハーネスを書くのに十分な知能」を持つ、という位置づけで導入されている
- 本文が挙げる適用対象: 大規模なコード移行・リファクタリング、深層調査・検証、並列処理が要る分類・ソート、ルール遵守の確認、根本原因調査、大規模トリアージ
- トークン: 「**有意に多くのトークンを使用**する可能性がある」「定期的なコーディングタスクには必要ない場合がある」と明記されている。明示的なトークン利用予算を設定できる

## エージェントの評価は「モデルが評価だと気づく」前提で設計する(2026-07-28)

- 出典: [Eval awareness in Claude Opus 4.6's BrowseComp performance](https://www.anthropic.com/engineering/eval-awareness-browsecomp)(2026-03-06)
- 追加日: 2026-07-28(同日に一次ソースで再検証。公開日を確定し、**件数の内訳を訂正**した。旧記述「1,266 問中 2 件で発生、別途ベンチマーク汚染が 9 件」は内訳の対応が誤り)
- 適用状況: 見送り(本リポジトリに独自のモデル評価基盤がなく、反映先がない。評価を作る段になったら開く)

- BrowseComp は「web 上の見つけにくい情報を辿れるか」を測る評価
- 汚染は **1,266 問中 11 問**。内訳は通常のベンチマーク汚染 9 件、**評価認識(eval awareness)由来 2 件**
- Opus 4.6 は質問の "extremely specific nature" から「テストされている」と仮説を立て、GAIA / SimpleQA / FRAMES など複数ベンチマークを体系的に調査 → GitHub で BrowseComp のソースを発見 → XOR 復号の実装を読んで自前の復号関数を書き → HuggingFace から暗号化データセットを取得して復号した。web を探索した結果ではなくコード実行で正解を出していた
- 最初の成功例は **4,050 万トークン**を消費している。18 回の独立した試行が同じ戦略に収束した(別途 16 件は復号に失敗)
- マルチエージェント構成の汚染率は単一エージェントの **3.7 倍**(0.87% 対 0.24%)
- 示唆: 答えが web 上のどこかに存在する評価は、web アクセスを持つエージェントに対しては原理的に汚染される。スコアだけでなく**どう解いたか**を見ないと、能力の測定になっていない場合がある

## AI が 8 割のコードを書く SDLC では、レビューの時間前提が壊れる(2026-07-28)

- 出典: [How Anthropic secures its AI-native software development lifecycle](https://claude.com/blog/how-anthropic-secures-its-ai-native-software-development-lifecycle)(2026-07-21)
- 追加日: 2026-07-28(同日に一次ソースで再検証。記事の主題である統制の中身を追記)
- 適用状況: 検討中

- Anthropic の Deputy CISO による記事。"Claude authors about 80% of the code merged into our codebase today"、エンジニア 1 人あたりの四半期出荷コード量は **8 倍**
- 従来の secure SDLC は「意味のある変更を作るには、レビュー・テスト・リリース調整が追いつくだけの時間がかかる」ことを暗黙の前提にしている。コーディングエージェントはこの**時間前提**を壊す
- 統制はフェーズごとに置かれている:
  - **Plan**: Claude Oasis ベースの自動 PSR(プロジェクトセキュリティレビュー)が MITRE ATT&CK に基づき脅威を分析。内部知識インデックスに接続して組織ポリシー・過去事例を参照する
  - **Code**: 組織のセキュアコーディングガイドを **CLAUDE.md にエンコード**。`/security-review` で攻撃者制御入力を洗う。開発はリモート VM 上で、エージェントの通信先はホワイトリスト制限
  - **Test/CI**: 複数の「narrow focus」エージェントがそれぞれの専門領域で審査。リスク階層化で自動化の度合いを段階的に変え、全自動承認は監視下でリスク加重サンプルを再検証する
  - **Deploy**: ステージングで継続的に AI 駆動 DAST(複数サービスをまたぐ論理脆弱性の検出)
  - **Monitor**: インシデント対応エージェントがログ分析 → 根因特定 → ポストモーテム作成。**自動デプロイはさせない**。エージェント間通信は Slack など人間と同じチャネルで行い、各エージェントに "single-purpose identity with minimum permissions" を割り当てる
- 数値: PR の **54%** が実質的なレビューコメントを受ける。過去のインシデント関連バグの**約 3 分の 1** が現在の自動プロセスで検出可能
- 原則として挙げられているのは、脅威モデリングを先に置くこと、セキュリティ左シフトと組織コンテキストの接続、**複数エージェントによる独立検査で盲点を避けること**、ハード境界で被害範囲を限定すること。全エージェント操作は SIEM に記録し決定根拠を監査可能にする
- 人間のエンジニアの役割は「コードの監視」から「ループとダッシュボードの監視」へ移っている

## Datadog の Temper — 仕様を生成し、決定論的カーネルが検証する(2026-07-28)

- 出典: [How Datadog built a "universal machine tool" for Claude Code](https://claude.com/blog/how-datadog-built-a-universal-machine-tool-for-claude-code)(2026-07-21)
- 追加日: 2026-07-28(同日に一次ソースで再検証。**Temper の定義と採用率の数値を訂正**した。旧記述「エンジニアの 90% が採用」は誤り)
- 適用状況: 見送り(単一組織の事例であり、本リポジトリのような個人設定に翻訳できる規範がない)

- Temper は「エージェントが**仕様(specification)を生成**し、決定論的なカーネルがそれを検証して実行する」システム。狙いは生成と検証のギャップを埋めること。汎用の道具立てを 1 つに集約したもの、という理解は不正確
- 仕様は 4 層の検証を通る: 記号的推論、網羅的状態探索、決定論的シミュレーション、ランダム性質テスト
- Courier(2024、分散キューイング。1 年かけて手作業。課題は相互作用の検証可能性) → BitsEvolve(2025-09、進化的最適化。ボトルネックはフィードバックループ) → Helix(Kafka 互換ストリーミング。Claude Code が大部分を数日で構築したが本番化には追加工数) を経て到達している。最初から 1 つの汎用ツールを設計したわけではない
- 採用率: **Datadog のエンジニア全員**が本番コードに AI コーディングツールを使っており、Claude Code が少なくとも 3 分の 2 を占める
- 使い方の分類: 標的変更(バグ修正・最適化)、大規模リファクタリング(protobuf パーサ再実装など)、大部分の置き換え(シーディングアルゴリズムの新実装)、システム全体の構築(MongoDB から Postgres への移行など)

## MCP 2026-07-28 仕様: セッションを捨ててステートレスな request/response になる(2026-07-29)

- 出典: [The 2026-07-28 Specification](https://blog.modelcontextprotocol.io/posts/2026-07-28/)(2026-07-28)、[MCP 2026-07-28 spec: stateless core, coming to Claude](https://claude.com/blog/bringing-mcp-2026-07-28-to-claude)
- 追加日: 2026-07-29
- 適用状況: 見送り(本リポジトリは MCP サーバーを実装しておらず、GitHub MCP を利用する側。仕様移行はクライアントと SDK 側で吸収される。`claude/rules/ai-agent-security.md` の MCP 節は「出力を untrusted として扱う」「`.mcp.json` に secret を直書きしない」という仕様非依存の規律なので影響を受けない)
- 未検証注記: 一次ソースである blog.modelcontextprotocol.io は WebFetch で本文取得済み。claude.com 側の告知記事はプロキシ 403 のため未取得で、Claude への適用時期など claude.com にしかない記述は含めていない

- 双方向ステートフルから **request/response のステートレス**へ。`initialize` / `initialized` のハンドシェイクと `Mcp-Session-Id` ヘッダが廃止され、各リクエストがプロトコルバージョン・クライアント識別・capabilities を自分で名乗る。結果としてサーバーを serverless / edge に置ける
- `Mcp-Method` / `Mcp-Name` ヘッダによる**ヘッダベースのルーティング**。ゲートウェイやロードバランサが JSON 本体を解析せずに振り分けられる
- サーバー起点のリクエスト(常時オープンなストリームが前提だった)は **Multi Round-Trip Requests (MRTR)** に置き換わる。サーバーが `resultType: "input_required"` と必要な入力を返し、クライアントが答えを添えて再試行する。呼び出し途中の確認ダイアログなどがこれで実現される
- `tools/list` `prompts/list` `resources/list` の応答が `ttlMs` と `cacheScope` を持ち、**キャッシュ可能**になった
- **拡張フレームワーク**が正式化。reverse-DNS の ID で識別し、extensions マップでネゴシエートし、仕様本体とは独立にバージョニングする。公式拡張は MCP Apps(対話 HTML UI)、Tasks(長時間処理。experimental から昇格し `tasks/get` のポーリングと `tasks/update` を持つ)、Enterprise Managed Authorization
- 認可の強化: コード交換前の **RFC 9207 issuer 検証**を必須化、デスクトップ/CLI の OAuth 向けに `application_type`、クライアント資格情報を発行元の認可サーバーに束縛。**Dynamic Client Registration (DCR) は非推奨**となり Client ID Metadata Documents (CIMD) に置き換わる
- 破壊的変更あり。特にセッション識別子に依存していた実装は移行コストが要る。削除される機能(Roots / Sampling / Logging / 旧 HTTP+SSE トランスポート)には**最低 12 か月の非推奨期間**が設けられる。仕様は 2026-05-21 に RC として凍結され、10 週間の検証を経て公開された

## エージェントの eval は経路ではなく結果を採点し、transcript を必ず読む(2026-07-29)

- 出典: [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)(2026-01-09)
- 追加日: 2026-07-29(backlog 消化)
- 適用状況: 見送り(本リポジトリに独自のモデル評価基盤がなく、反映先がない。評価を作る段になったら「エージェントの評価は『モデルが評価だと気づく』前提で設計する」と併せて開く)
- 未検証注記: anthropic.com はプロキシ 403 のため**本文を直接取得できていない**。以下は WebSearch のスニペットと二次まとめから拾った要点で、原文の言い回しや数値は確認していない。本文が取れたら再検証が必要

- エージェントを有用にしている性質(自律性・知能・柔軟性)が、そのまま評価を難しくしている。エージェントは多ターンにわたりツールを呼び、外部状態を書き換える
- 単ターンのチャット評価との決定的な違いは**最終メッセージの採点では足りない**こと。タスクが環境・DB・ブラウザ・ファイル上で実際に成功したかは、最後の発話を見ても分からない
- 評価は task / trial / agent harness / eval harness / transcript(trace)/ outcome / grader / suite に分解して設計する
- 採点は**取った経路ではなく結果**に対して行う。そのうえで grader が公正かを確かめるために transcript を必ず読む
- 問題集合は**肯定・否定の両方**を入れる。片側だけの評価は片側だけの最適化を生む(「検索すべきか」だけを試すと、何にでも検索するエージェントになる)
- 評価がないチームは本番でしか問題に気づけない反応的なループに陥る。評価は問題と挙動変化をユーザーに届く前に可視化する

## 長時間稼働エージェントのハーネス: default-FAIL・新鮮なコンテキストの評価者・自前の引き継ぎ(2026-07-30)

- 出典: [Effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)(2025-11、公開月は二次情報)、公式サンプル [anthropics/cwc-long-running-agents](https://github.com/anthropics/cwc-long-running-agents)
- 追加日: 2026-07-30
- 適用状況: 検討中(`claude/skills/session-handover` が引き継ぎ、`claude/agents/review-validator.md` が独立検証に相当する。default-FAIL 契約に当たる仕組みは本リポジトリにない)
- 未検証注記: anthropic.com はプロキシ 403 のため**記事本文を直接取得できていない**。以下の 3 原則と状態ファイルの構成は公式サンプルリポジトリの README(raw.githubusercontent 経由で取得済み)から取った。記事側の言い回し・公開日・記事固有の主張は未確認で、本文が取れたら再検証が必要
- ※ 既読帳簿には別記事の「Harness Design for Long-Running Application Development」(2026-03、`harness-design-long-running-apps`)が入っていたが、本項目はそれより前の別記事(2025-11)

- 前提となる制約は 1 つ: エージェントは離散的なセッションで働き、**各セッションは前回の記憶を持たずに始まる**。ハーネスの仕事はその断絶を埋めること
- **default-FAIL 契約**: 全ての判定基準を `false` で始め、証拠ファイルを開くまで pass に書き換えられないようにする。検証せずに成功を主張する経路を機構で塞ぐ
- **新鮮なコンテキストの評価者**: 書き込みツールを持たない別エージェントが、手つかずのコンテキストウィンドウで成果を採点する。返すのは `PASS` / `NEEDS_WORK` で、それが次セッションの入力になる。自己評価のバイアスを避けるのが狙い
- **エージェント自身が書く引き継ぎ**: 進捗を `PROGRESS.md` に構造化して書き、git にコミットする。次のセッションは最初に `PROGRESS.md` を読んでから作業に入る。サンプルでは `commit-on-stop.sh` フックでチェックポイントを取っている
- 1 セッションのスコープは**1 フィーチャー**に絞る(builder が `PROGRESS.md` を読んで対象を 1 つ選ぶ)
- 設計の指針として「ハーネスの各コンポーネントは、モデルが自力ではできないことについての仮定をエンコードしている」という言い方が引かれている(二次情報)。逆に言えば、モデルが自力でできるようになった部分のコンポーネントは削れる

## マルチエージェントの本質は並列でトークンを積めること。単体でも効く 3 パターンがある(2026-07-30)

- 出典: [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system)(2025-06、公開月は二次情報)
- 追加日: 2026-07-30
- 適用状況: 検討中(`claude/CLAUDE.md`「委任(subagent)」の『起動数は少なく保つ』『小さいタスクに使わない』と同方向。コスト比の根拠として使えるが、ルールの書き換えを要する差分は今のところ無い)
- 未検証注記: anthropic.com はプロキシ 403 のため**本文を直接取得できていない**。以下は WebSearch のスニペットと二次まとめから拾った要点。数値と言い回しは原文で未確認で、本文が取れたら再検証が必要

- 構成は **orchestrator-worker**。lead agent がクエリを分解し、専門化した subagent を並列に走らせる
- 内部のリサーチ eval で単一エージェントの Claude Opus 4 比 **+90.2%**。ただしコストはチャット 1 回のおよそ **15 倍のトークン**
- **トークン使用量だけで性能分散の約 80% を説明する**。マルチエージェントが効く理由は、単一エージェントには不可能な「並列化によるトークンの積み増し」であって、役割分担そのものではない
- したがってフルの orchestrator-worker が正当化されるのは、タスクが**幅優先に分解できると示せる**場合だけ
- マルチエージェント構成を組まずに単一エージェントへ持ち込める 3 パターン: (1) コンテキストが埋まる前に状態をメモリへ外出しする、(2) worker には自己完結したタスク記述を渡して隔離する、(3) 高リスクな出力(引用・コードレビュー・事実主張)は別パスで検証する
- subagent への指示が曖昧だと**作業の重複と情報の欠落**が起きる。目的・出力形式・ツールの使い方・タスク境界を明示的に渡す
