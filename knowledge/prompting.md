# prompting — プロンプト設計

## Claude Opus 5 のプロンプティング指針(旧世代からの移行ポイント)

```yaml
added_on: 2026-07-27
status: 反映済み
status_detail: |-
  `claude/CLAUDE.md`「出力の量」「委任」、`claude/rules/code-review-triage.md`「直す基準を先に決める」、`claude/rules/goal-driven-execution.md`「完了報告に添える証拠」。2026-07-28 の週次監査で 3 箇所とも実在を確認。2026-08-01 に skills 側へも展開: audit 6 スキルの独自スコアを廃して「全件報告 → 直す/見送りに仕分け」の 2 パス構成に統一し、`claude/skills/docs-review/SKILL.md` から抑制指示 2 件(「最大 20 件に制限」「偽陰性を偽陽性より優先」)を除去、委任数を対象規模に合わせる表を追加。2026-08-06 に `claude/rules/think-before-coding.md`「混乱時の停止」へ 3 点を反映(一度に一つずつ尋ねる / 設計が変わる質問を先に / 参照実装を渡す)
applied_to:
  - claude/CLAUDE.md
  - claude/rules/code-review-triage.md
  - claude/rules/goal-driven-execution.md
  - claude/rules/think-before-coding.md
  - claude/skills/docs-review/SKILL.md
source: |-
  [Prompting Claude Opus 5](https://platform.claude.com/docs/ja/build-with-claude/prompt-engineering/prompting-claude-opus-5)(公式ドキュメント、2026-07-27 参照時点)
```

- 完全なタスク仕様を最初に与えて実行を任せるのが最良。スタブやプレースホルダーを残さず完遂する性質がある
- コードレビューでは「重大な問題のみ報告」と指示すると文字通り報告が減る。**全件報告させて別パスでフィルタリング**する 2 パス構成が推奨
- エフォートは思考量の制御であり応答の長さは制御しない。応答を短くしたいなら明示的な簡潔さ指示を書く。長いシステムプロンプトでは末尾近くに短いリマインダーをペアで置く
- 指示されなくても自己検証するため、「最終検証ステップを含めよ」「答えを再確認せよ」等の旧世代向け指示は**削除**してよい(品質を損なわずトークン削減)
- スコープを勝手に広げがちで、サブエージェントへの委任も旧モデルより積極的。「依頼どおりのスコープで届ける。解釈が大きく分かれる時だけ確認。より良い方法があれば一言添えて依頼どおり続行」というスコープ制約と、委任条件・生成数上限・自己検証目的の委任禁止の明示が有効
- 思考無効時に内部 XML タグが出力へ混入することがある。緩和は「思考有効のまま low エフォート」。思考タグを名指しする指示は逆効果で、一般則(「内部タグを応答に含めない」)の方が効く
- 否定形の指示より肯定的な例示の方が効く

補足: 一部は `claude/CLAUDE.md` の「出力の量」「委任」に反映済み。

## 未知(unknowns)を潰すのがプロンプトの主戦場になった

```yaml
added_on: 2026-07-28
added_note: |-
  同日に一次ソースで再検証。unknowns の 4 分類とプロンプト例の原文を追記
status: 反映済み
status_detail: |-
  `claude/rules/think-before-coding.md`「混乱時の停止」に、質問は一度に一つずつ・回答で設計が変わるものを優先する原則と、参照実装を求める原則を追記(2026-08-06)
applied_to:
  - claude/rules/think-before-coding.md
source: |-
  [A field guide to Claude Fable 5: Finding your unknowns](https://claude.com/blog/a-field-guide-to-claude-fable-finding-your-unknowns)(2026-07-06)
```

- Fable は「成果物の質を縛るボトルネックが、モデルの能力ではなく**利用者が未知を明確化できるかどうか**になった最初のモデル」と位置づけられている
- 「未知(unknowns)」は 4 つに分類される: **Known Knowns**(プロンプトで伝えた内容) / **Known Unknowns**(未解決だが認識している) / **Unknown Knowns**(自明すぎて書かないが、見れば分かる) / **Unknown Unknowns**(まったく考慮していない)。未知に当たったモデルは、依頼者が何を望むかの最善の推測で決めるしかない
- **モデルに面接させる**: 問題のコンテキストを与えたうえで質問を誘導する。原文のプロンプト例は "Interview me one question at a time about anything ambiguous, prioritize questions where my answer would change the architecture"
- **参照物を渡す**: 最良の参照物はソースコード。**言語が違っていても**フォルダを指して何を見るかを伝える。原文の例は "This Rust crate in vendor/rate-limiter implements the exact backoff behavior I want. Read it and reimplement the same semantics in our TypeScript API client"。スクリーンショットより情報量が多い
