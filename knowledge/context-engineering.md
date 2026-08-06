# context-engineering — コンテキスト管理

## コンテキストは希少資源: コンパクション・構造化ノート取り・ジャストインタイム取得・subagent

```yaml
added_on: 2026-07-28
added_note: |-
  同日に一次ソースで再検証。公開日を確定し、パターン名を本文の用語に合わせた
status: 見送り
status_detail: |-
  2026-08-06 の週次監査で判断。4パターンのうち JIT取得は CLAUDE.md「knowledge/ は常駐させない」、subagent は「委任」節で別途反映済み。残るコンパクション・構造化ノート取りは、対話的な個人設定リポジトリでは翻訳先が薄い(自動コンパクションはプラットフォーム側機構でユーザー設定の対象外)。同ファイルの「Claude 5世代のコンテキストエンジニアリング」項目と主張が重複しており、新規の実質的差分に乏しい
source: |-
  [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)(2025-09-29)
```

- モデルに渡せるトークンを**希少な戦略資源**として扱い、エージェントの作業セットを小さく高信号に保つ。"最小の高信号トークンセットを見つけることが望ましい成果の可能性を最大化する"
- パターンは 4 つ: コンパクション、構造化ノート取り(structured note-taking)、ジャストインタイム取得、subagent
- **コンパクション**: 会話内容を要約して圧縮し、新しいコンテキストウィンドウを再開始する。Claude Code では、アーキテクチャ上の決定・未解決のバグ・実装の詳細を残し、冗長なツール出力や過去メッセージを捨てる
- コンパクションの勘所は**何を残し何を捨てるかの選択**にある。攻めすぎた圧縮は、微妙だが決定的なコンテキストを失わせる
- **構造化ノート取り**: コンテキストウィンドウ外の永続メモリに定期的に記録する。Pokémon の例では「過去 1,234 ステップ、ピカチュウがレベル 10 を目指して訓練中」といった精密な記録を維持している
- **ジャストインタイム取得**: 事前処理で全部積まず、軽量な識別子だけ保持してツール経由で実行時に動的にロードする
- **subagent**: 詳細な探索コンテキストを subagent の中に閉じ込め、リードエージェントは結果の統合と分析に集中する。この関心の分離により、複雑なリサーチタスクで単一エージェント構成を大きく上回った

## Claude 5 世代のコンテキストエンジニアリング: 6 つのシフトと 4 層アーキテクチャ

```yaml
added_on: 2026-07-27
added_note: |-
  2026-07-28 に一次ソースで再検証し、4 層アーキテクチャと eval の限定条件を追記
status: 反映済み
status_detail: |-
  `claude/CLAUDE.md`「ルールの適用範囲」、`claude/rules/ci-discipline.md`、`claude/rules/think-before-coding.md`。2026-07-28 に適用
applied_to:
  - claude/CLAUDE.md
  - claude/rules/ci-discipline.md
  - claude/rules/think-before-coding.md
source: |-
  [The new rules of context engineering for Claude 5 generation models](https://claude.com/blog/the-new-rules-of-context-engineering-for-claude-5-generation-models)(2026-07-24)
```

- Anthropic は Claude 5 世代向けに Claude Code のシステムプロンプトの 80% 以上を削除したが、"no measurable loss **on our coding evaluations**"。旧モデル向けにチューニングした指示が新モデルでは足を引っ張る
- ※ 限定条件: 効果が確認されたのは**自社のコーディング評価上**であり、他タスクへの汎化は明示されていない。削減率をそのまま外挿しない
- シフト 1「ルール → 判断」: 細かい禁止事項の列挙(「コメントを追加しない」「複数行の docstring を書くな」)をやめ、判断基準を渡す。残した書き方の例は "Write code that reads like the surrounding code: match its comment density, naming, and idiom."
- シフト 2「例示 → インターフェース設計」: few-shot 例は探索空間を狭める。ツールのインターフェース自体を自己記述的に設計する(status を自由文字列でなく enum にする等)
- シフト 3「事前の全量コンテキスト → プログレッシブ・ディスクロージャー」: 検証手順を Skill に分離し、ツール定義は遅延ロード(ToolSearch)する
- シフト 4「繰り返し → 一本化」: システムプロンプトとツール説明の重複指示はツール定義側に一本化
- シフト 5「手動メモリ → オートメモリ」: `#` での手動追記から自動保存へ。CLAUDE.md は人間が意図を持って書く薄いファイルに戻る
- シフト 6「素朴な仕様書 → リッチな参照」: 実コード・テストスイート・評価ルーブリック・HTML モックなど情報量の多い参照物を渡す
- **4 層アーキテクチャ**: システムプロンプト(製品コンテキストと役割) / CLAUDE.md(**軽量に保ち、リポジトリの gotcha のみ**) / Skills(チーム・製品固有の知見) / References(仕様書・コード例・HTML アーティファクト)
- ※ この 4 層はプロジェクト単位の構成を前提にしており、**全プロジェクト横断のグローバル規範をどこに置くかは扱っていない**。ユーザーレベルの `~/.claude/CLAUDE.md` に「リポジトリの gotcha のみ」は適用できない。また 80% を削ったのは Anthropic が自ら所有するプロダクトのシステムプロンプト、つまり利用者が触れない層であり、この数字は利用者側の rules リポジトリには外挿できない
