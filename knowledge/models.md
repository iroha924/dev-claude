# models — モデル情報

## Claude Opus 5 リリース(2026-07-24)

```yaml
added_on: 2026-07-27
added_note: |-
  2026-07-28 に破壊的変更とモデル挙動差を追記
status: 見送り
status_detail: |-
  モデル固有情報を knowledge に隔離する方針は維持。2026-08-01 に audit 6 スキルのフロントマターから `model: sonnet` を**除去**した。これは初期インポート(`d1639d7`)由来の未検証の持ち越しで、既定モデルが替わった後も再評価されていなかった。モデル名・モデル ID の参照は引き続きゼロ。※ 2026-08-02 の週次監査で訂正 — 旧記述は反映の実体を「`effort: low` / `medium` への置き換え」としていたが、その `effort` 指定は eval の実測に基づき同日中に撤回されており(`7e68646`)、audit 6 スキルは現在 `model` も `effort` も持たない。「コスト制御の第一レバーはモデル格下げではなくエフォート」という**モデル非依存に翻訳できる原則**は、rules へは落とさずここに留まっている
source: |-
  [Claude Platform release notes](https://platform.claude.com/docs/en/release-notes/overview)(2026-07-24) / [What's new in Claude Opus 5](https://platform.claude.com/docs/en/about-claude/models/whats-new-opus-5)(2026-07-24)
```

- `claude-opus-5`: 1M コンテキスト(既定かつ最大。小容量バリアントなし)、128k 出力、$5/$25 per MTok
- thinking が既定でオン。Opus 4.8 では `thinking: {"type": "adaptive"}` を明示しない限りオフだった。thinking も `max_tokens` を食うので、4.8 で thinking なしに回していたワークロードは `max_tokens` を見直す
- **破壊的変更**: `thinking: {"type": "disabled"}` はエフォート `high` 以下でのみ受理される。`xhigh` / `max` と併用すると 400 エラー。Opus 4.8 ではエフォートと独立だった。移行時は「thinking を切って effort を high 以下にする」か「effort を保って `thinking` フィールドを外す」かのどちらかを選ぶ
- thinking を切ると、`tool_use` ブロックの代わりにツール呼び出しをテキスト出力に書く・内部 XML タグが可視応答に混じる、といった劣化が時折起きる。公式の推奨は「thinking は入れたまま、コストはエフォートで下げる」
- エフォートラダーは low〜max、既定は `high`。Opus 5 は追加エフォートを結果に変換する効率が過去の Opus より高い。`xhigh` / `max` で回すときは思考とツール呼び出しの余地を残すため `max_tokens` を大きく取る
- プロンプトキャッシュの最小長が 1,024 → 512 トークンに低下(Opus 4.8 比)
- fast mode は Opus 4.7 から削除され、Opus 5 / 4.8 が対象($10/$50 per MTok)。Opus 5 の fast mode は Claude API のみで、Bedrock / Google Cloud / Foundry では未提供
- 会話途中のツール変更(mid-conversation tool changes)がベータ
- モデル挙動の差: 既定の応答と成果物が長め、エージェントセッションで進捗を頻繁に述べる、subagent への委任が積極的、**指示しなくても自己検証する**。旧モデル向けに書いた「最後に検証ステップを入れよ」「subagent で検証させよ」の類は過剰検証を招くので外す
- Legacy Workbench は 2026-08-17 でアクセス終了。実験的 prompt tools API も同日廃止

## Claude Code でのモデルとエフォートの選び分け

```yaml
added_on: 2026-07-28
added_note: |-
  同日に一次ソースを取得して再検証
status: 見送り
status_detail: |-
  モデル固有の運用勘所であり、モデル非依存に翻訳できない。rules には落とさずここに留める
source: |-
  [Claude Code effort level and model selection](https://claude.com/blog/claude-model-and-effort-level-in-claude-code)(2026-07-07)
unverified_note: |-
  本文の取得に成功し、モデル/エフォートの定義と「大半のタスクは既定でよい」は確認済み。ただし下 2 点(「下げるのは実測できたときだけ」「最初に触るべきはコンテキスト」)は取得した本文に対応記述を確認できておらず、**未確認のまま残す**
```

- モデルとエフォートは別の軸。**モデル**は「固定された重みのセット」を決めて能力の範囲を定める(訓練時の知識はここに入っており、プロンプトやコンテキストでは変えられない)。**エフォート**は単なる思考時間ではなく、読むファイル数・使うツール・検証の程度・マルチステップタスクで何ステップ進むかを制御する。エフォートが高いほど、ユーザーに報告するまでに実行するアクションが増える
- 大半のタスクは既定のエフォートでよい。既定は「多くの人がそのタスクに使いたいと思う量」にスケールする設計で、エフォートは徹底さか速さに強い選好があるときの手動オーバーライドとして意図的に選ぶもの
- 下げるのは「自分の評価セットで品質が落ちないと実測できたとき」だけ。勘で下げない
- Claude が誤った答えを返したとき、最初に触るべきはつまみではなく**渡したコンテキスト**
- ※ 記事中の具体的な推奨エフォート値は Opus 4.8 / 4.7 世代を対象にしている。Opus 5 は既定 `high` で、追加エフォートを結果に変換する効率自体が変わっているため、そのまま持ち越さない
