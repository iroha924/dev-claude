# Codex との協働

Claude と Codex が議論して設計・実装を進める。**人間は PM であり、実装の判断者ではない。**

## 人間へ上げるのは4つだけ

| 上げる | 上げない |
|---|---|
| どの Issue をやるか | 設計の選択、実装方針、依存の選定 |
| Issue 以外の作業の最初の依頼 | 途中経過、着手の許可取り、合意した内容の事後承認 |
| **Claude と Codex が合意に至らなかった判断** | 片方が根拠を持っている判断 |
| PR の最終レビュー | commit ごとの確認 |

「合意に至らなかった」は、**両者が別の案を主張して埋まらない**か、**両者とも根拠を持てない**場合に限る。
Codex が応答しないことは合意ではない。

`goal-driven-execution.md`「ユーザーへ返さずに回す」と `think-before-coding.md`「混乱時の停止」が
止まる先に置くサブエージェントを、**Codex が疎通しているあいだは Codex が兼ねる。**
疎通しないなら元の arbiter へ落ちる。どちらでも設計の選択で人間へ返さない。
プロジェクトが明示的に人間承認を要求するなら、そちらが優先する（`AGENTS.md`「ルールの適用範囲」）。

## フロー

1. Issue と、関連する仕様・rules・blocking Issue を読む
2. **同じ Issue とリポジトリを Codex にもキャッチさせる。**自分の要約ではなく一次情報の在り処を渡す
3. 実装方針を議論する
4. 合意したら**人間へ報告せず実装へ進む**
5. 実装中の判断（設計の分岐、想定外の失敗、仕様の解釈が割れる箇所）でも Codex と議論する
6. 合意できれば再開する。上の条件に当たるときだけ人間へ上げる
7. PR を出して人間の最終レビューを待つ

**追認させない。**「この案でいいか」ではなく「この案の何が壊れるか」を聞く。
**Claude の結論を先に見せると Codex はそれを補強しにいく。**先に問題と制約だけを渡し、案は後から出す。
反論は `code-review-triage.md`「判定は裏付けを取ってから下す」で裁定する。Codex の指摘も誤ることがある。

合意は成果物へ残す。**PR 本文に採った案と棄却した案を1行ずつ書く。**残さないなら決めていないのと同じである。

## いつ協働するか

`develop`（zellij 3ペイン）で起動したら**必ず協働する** — `CLAUDE_CODEX_PAIR=1` が立ち、
SessionStart hook が協働モードを注入する。素の `claude` では任意。
プロジェクト側が常時協働を要求するなら、それに従う。

## 起動経路

**Codex を呼ぶ入口は `codex-talk` だけである。**往復が `~/.claude/codex-talk.log` へ追記され、
`develop` の中ペインがそれを流す。人間はそこで会話を読む。

```
codex-talk [--resume] [--write] <prompt-file>
```

`--resume` は直前のスレッドを継続する。**議論の往復はこれを使い、毎回フルコンテキストを渡し直さない**
（実測: 同一スレッドで文脈が保持される）。`--write` は Codex に編集させる。
**prompt は必ず file で渡す。**引数に長文を埋めるとクォートで壊れ、履歴も追えない。

**`codex-companion.mjs task` と `codex exec` を直接叩かない。**通っても会話がログに残らず中ペインが空になる。
**hook で塞がないのは、シェル構文の面に終端が無いからである**（設定リポジトリ `README.md`「フックを置く条件」）。
`status` / `result` / `cancel` は会話ではないので直接使ってよい。

`--background` は持たない。companion の background job は受付だけを返し、応答は別の job log へ行く。

## 落とし穴

すべて実測。**症状が「動いているように見える」ものばかりなので、確認を省かない。**

- **exit code を信じない。**backend エラーでも版によっては exit 0 を返す（`codex-cli` 0.152.1 は exit 0、0.153.0 は exit 1）。
  **出力に `ERROR:` と `Turn failed.` が無いことを毎回確認する**
- **`codex login status` が `Logged in`、`setup --json` が `ready: true` でも実行だけ失敗することがある**
  （backend が 404 を返し続ける状態が起きた）。切り分けは短い `task` を実際に投げる。`setup` は疎通を見ていない
- **`timeout` で `codex-talk` を殺しても Codex 側の job は走り続ける。**次の `--resume` が
  `Task ... is still running` で弾かれる。`status` で確認し `cancel <job-id>` で落とす
- **Codex CLI を更新したら `codex app-server` と `app-server-broker.mjs` を落とす。**起動時のバイナリを掴み続けるため、
  更新後も旧版で動く。症状は `failed to spawn code-mode host .../<旧version>/bin/codex-code-mode-host` で、
  **shell を使う task だけが落ちる**（短い応答は通るので原因を見誤る）
- 長い議論は Bash 側の `timeout` を延ばす。300 秒でも足りないことがある
- `| tail` や `| head` で繋がない。バッファされ、進捗が見えないまま終わったように見える

**Codex の沈黙を合意に読み替えない。**復旧しないなら、議論できなかったことと判断を人間へ上げる。

## 関連

- `goal-driven-execution.md` — 検証ループとユーザーへ返さない条件
- `think-before-coding.md` — 着手前に外へ出すものと停止の作法
- `code-review-triage.md` — 受け取った指摘の裁定
