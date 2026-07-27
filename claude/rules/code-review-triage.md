# コードレビューのトリアージ

他者 (人 / AI) からのレビューを受け取った時の triage 原則。CI 上の AI レビュー (Gemini / GPT / Claude 等) も同様。

## 全 finding を漏れなく読む

- レビュー結果に `<details>` 折り畳み / `Individual observations (N)` / `Show more` のような **隠れたセクション**がある場合、必ず展開して全部読む
- 「Critical / High だけ見る」「最初の数件で判断する」「Consensus だけ対応する」は禁止
- 件数 (N) を確認 → 全件読み終えるまで triage 完了とみなさない
- status comment + inline comment + 個別 thread の **すべて** を fetch して横断確認 (1 channel だけ見ない)

## INVALID 判定は再現で実証

- 「INVALID」と判定する前に、その指摘が起きる条件を**実際にローカルで再現**して挙動を確認
- 「後段の validation が catch するから無害」「公式 doc 通り書いてある」のような defense は edge case (DNS failure / 空 body / network hang / locale 違い / 大きい input ...) を見落とす
- 再現できない、または実 I/O で確認できないなら **判定を保留して user に確認**を仰ぐ
- 「自分が正しいはず」で押し切らない

## 繰り返される false positive

- AI レビューワーが同じ false positive を 2 回以上指摘する場合、PR コメントで明示的に反論を残す (training cutoff / 実証ログ / 一次ソース URL を引用)
- 無視するだけだと、reviewer が更新された次回 / 別 reviewer が同じ指摘を繰り返す
- ただし「cyclic だから無視」も危険: そもそも私の判定が誤っている可能性を毎回再評価する

## 関連

- 検証手段に関する深堀は `rules/ci-discipline.md` (CI 検証可能性 / retry budget)
- 評価の誠実性は `~/.claude/CLAUDE.md` 「評価・分析の誠実性」
