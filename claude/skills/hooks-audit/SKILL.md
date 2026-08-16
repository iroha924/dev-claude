---
name: hooks-audit
description: >
  フック設定の正確性とセキュリティを監査する。イベント名（有効イベント一覧と照合）、
  ハンドラータイプ（command/http/prompt/agent）、タイプ別必須フィールド、タイム
  アウト範囲、マッチャー正規表現コンパイル、async制限、セキュリティ（コマンド内
  シークレット禁止、HTTPはallowedEnvVars使用）を検証。プロジェクトとユーザーの
  フックをチェック。フック編集時、フック失敗のデバッグ時、セキュリティ監査に使用。
  CLAUDE.mdレビューには使わない（/claude-md-auditを使用）。コードレビューには
  使わない。
when_to_use: >
  「フック設定を見て」「フックが動かない」「hooksの設定が正しいか」と言われたとき。settings.jsonのhooksを編集した直後。
argument-hint: "[hooks.json path]"
allowed-tools: Read, Glob, Grep, Bash(jq *), WebFetch(domain:code.claude.com)
disallowed-tools: Edit, Write, NotebookEdit
context: fork
---

# /hooks-audit — フック設定監査ツール

## フェーズ0: 知識更新（必ず最初に実行）

1. **WebFetch** `https://code.claude.com/docs/en/hooks`プロンプト:
   「有効イベント名の完全な一覧、ハンドラータイプと必須フィールド、**exit code 2が効く
   イベントと効かないイベントの区別**、timeoutの既定値（type別・イベント別）、
   **matcherの2種類の評価方式と、イベントごとのmatcher対象フィールド**、
   async / asyncRewakeの制限、セキュリティ（allowedEnvVars / allowedHttpHookUrls /
   allowManagedHooksOnly）、定義できる場所とマージ動作、出力の制約を抽出」

2. 取得したルールをベースライン [references/checklist.md](references/checklist.md) とマージ。
   チェックリストに無い項目があれば**新しい方を使用**し、レポートに「今回の実行で新たに
   適用したルール」として列挙する。

   **イベントは追加され続ける。**取得した一覧とchecklistのEV1表を件数と名前の両方で
   突き合わせ、差分があれば列挙する。**件数を本文に書き写さない** — 書いた瞬間に陳腐化し、
   次の実行が誤った基準値と比較することになる。数えるのは常にEV1の表そのもの。

## フェーズ1: フック検出

**まず`$ARGUMENTS`を解析する。**空でなければそれが対象パスであり、既定スキャンは行わない。

- `$ARGUMENTS`が空でない → そのファイル/ディレクトリだけを読み込み、既定スキャンはしない
- `$ARGUMENTS`が空 → スキャン:
  - `.claude/settings.json`（hooksセクション）
  - `.claude/settings.local.json`（hooksセクション）
  - `claude/settings.json`（hooksセクション）
  - `~/.claude/settings.json`（hooksセクション）
  - プラグインフック
  - **スキルとサブエージェントのフロントマター`hooks`** — `.claude/skills/*/SKILL.md`と`.claude/agents/*.md`（`claude/`側の同等パスとユーザーレベルの同等パスも）。**スキルのフックは呼び出された時点で登録され、以降そのセッションが終わるまで走り続ける**（スキル自身のターンより後のターンでも発火する）。終了時に片付けられるのはサブエージェントのフックだけ。settings.jsonだけを見ると丸ごと見落とす

`settings.json`のフックはサブエージェントの内部でも発火する（`PreToolUse` / `PostToolUse`はサブエージェントのツール呼び出しに対しても走る）。「メイン会話でしか動かない」前提で評価しないこと。

**ハンドラーが1つも見つからなかったら、監査結果を出さない。**「指摘0件」は健全な設定と
区別が付かない。探索したパスを全て列挙したうえで「対象が見つからなかった」と報告する
（実測: 既定スキャン先が存在しない実行環境で、空振りが「問題なし」として通過した）。

## フェーズ2: 評価

[references/checklist.md](references/checklist.md) を読み込み、**全項目を評価する**。

| 群 | 項目 | 何を見るか |
|---|---|---|
| イベント | EV1-EV2 | EV1の一覧と照合。**無い名前をINVALIDと断定しない** |
| ハンドラー | H1-H7 | type別の必須フィールド、`once` / `if`の適用範囲 |
| **exit code** | **EC1-EC3** | **ブロック目的のhookが、ブロックできるイベントに置かれているか** |
| matcher | M1-M6 | 2種類の評価方式、部分一致、イベントごとの対象フィールド |
| timeout | T1-T3 | type別・イベント別の既定、`SessionEnd`の予算 |
| async | A1-A2 | `command`専用、ブロックとの併用 |
| セキュリティ | SC1-SC5 | シークレット、`allowedEnvVars`、プラグインの`${user_config.*}` |

**表は最低ラインであって探索の範囲ではない。** 項目に無い欠陥を見つけたら、それも出す。
実測では、項目表を持たない素のClaudeのほうが「仕込んでいない欠陥」を多く拾った
（`~/.claude/knowledge/agent-design.md`）。このskillの価値は全項目をN/A込みで出す
網羅性の側にあるので、**表を埋めることを目的にしない**。

### 最も見落とされるもの

| 見落とし | なぜ起きるか |
|---|---|
| **ブロックできないイベントにブロック目的のhook** | `PostToolUse`はツール実行後。`StopFailure`は出力もexit codeも完全に無視される |
| **matcherが正規表現に化ける** | 英数字・`_`・`-`・space・`,`・`\|` **以外**の文字が1つでも入ると正規表現になる。しかもアンカーが無いので部分一致する |
| **matcherの対象がツール名ではない** | `SessionStart`は開始理由、`SubagentStart`はagent type、`ConfigChange`は設定ソース |
| **`allowedEnvVars`に列挙し忘れ** | HTTP hookのヘッダーの`$VAR`は、列挙しないと**空文字列に置換される** |
| **`async`とブロックの併用** | 背景実行はブロックしない |

## フェーズ3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 点数の重み付けは呼び出し元
（`claude-docs-deep-audit`のスコアカード）が持っており、ここで別の重みを持つと同じ指摘に
2つの点数が付く。出し終えたら`claude/rules/code-review-triage.md`の基準で「直す」と
「見送り（理由付き）」に分ける。

**定義元の列を必ず出す。**設定ファイル間はmergeされて1回だけ実行されるが、plugin / skill
由来の同一ハンドラーは独立して実行される。どこで定義されたかが分からないと、この違いを
報告できない。

```
## フック監査: {path}

**イベント数: {N}** | **ハンドラー数: {N}** | **指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**

| イベント | 定義元 | タイプ | タイムアウト | マッチャー | 問題 |
|---------|-------|--------|-----------|----------|------|
| PreToolUse | .claude/settings.json | command | 10s | Edit | OK |
| Stop | plugin:foo | prompt | 30s | — | SC4: JSON レスポンスが不確実 |

### 直す
1. [CRITICAL] SC1 (行 N) — <何が壊れるか>

### 見送り
1. [LOW] T1 — <棄却理由>
```

## 使用例

ユーザー: `/hooks-audit`

```
## フック監査: .claude/settings.json

**イベント数: 4** | **ハンドラー数: 5** | **指摘: CRITICAL 0 / HIGH 2 / MEDIUM 1 / LOW 0**

| イベント | 定義元 | タイプ | タイムアウト | 問題 |
|---------|-------|--------|-----------|------|
| SessionStart | .claude/settings.json | command | 5s | OK |
| PostToolUse | .claude/settings.json | command | 30s | [HIGH] EC2: exit 2 でブロックする意図だが PostToolUse はツール実行後 |
| Stop | .claude/settings.json | prompt | 30s | [HIGH] A2: `async: true` でブロックできない |
| SessionEnd | .claude/settings.json | command | 10s | [MEDIUM] T1: 予算引き上げは効くが 10s は session 終了を待たせる |

### 直す
1. [HIGH] EC2: PostToolUse の exit 2 — ツールは既に実行済みで、止めたい操作が止まらない
2. [HIGH] A2: Stop の `async: true` — 背景実行はブロックしないので会話が続かない

### 見送り
1. [MEDIUM] T1: SessionEnd 10s — `timeout` 明示で予算は最大60秒まで上がるので設定として不正ではない。終了の体感が遅くなるだけ
```

**上のSessionEndは欠陥ではない。**`timeout`を明示すると予算が引き上がる（T2）ため、
10sの明示は仕様どおり。ここをHIGHで報告したら偽陽性。

## フェーズ4: 自己申告

レポートの末尾に次の2節を必ず付ける。

### 今回の実行で新たに適用したルール

フェーズ0で取得した公式ドキュメントに、[references/checklist.md](references/checklist.md)
へ載っていない項目があれば列挙する。無ければ「なし」と書く。

**イベントは追加され続ける。**取得した一覧とEV1の表を突き合わせ、EV1に無い名前と
EV1にしか無い名前の両方を挙げる。この節が機能しないと一覧が静かに陳腐化する。

### この監査で測れないこと

**設定の静的検査のみ。発火するか、ブロックが効くかは未検証。**

| 測れない | 測るには |
|---|---|
| 発火するか | `/hooks`で登録状態を見る。実際にイベントを起こす |
| matcherが当たるか | 対象のツール／理由で実際に発火させる |
| ブロックが効くか | exit 2を返させて操作が止まるか観察する |
| JSONがパースされるか | debug logを見る |

## トラブルシューティング

- **JSONパースエラー**: まず`jq . < hooks.json`でJSON構文を検証
- **イベント名が見つからない**: 大文字小文字を確認 — イベントはPascalCase
- **WebFetch失敗**: 埋め込みイベントリスト（EV1）にフォールバックする。ただしEV1は**書いた時点のスナップショット**であって公式の現行仕様ではない。イベントは追加され続けるので、EV1に載っていない名前を **INVALIDと断定しない** — 「EV1に無いが一次ソース未確認」として報告し、判断をユーザーに委ねる。断定してよいのは公式ドキュメントを取得できたときだけ

## このskillを直したとき

[evals/how-to-run.md](evals/how-to-run.md) の手順で回す。`evals/fixtures/broken-hooks.json`に
CRITICAL 5 / HIGH 5 / MEDIUM 2の計12件を仕込んである（内訳は [evals/evals.json](evals/evals.json)）。

**公式にイベントやフィールドが追加されたときは、fixtureを先に足してからchecklistを直す。**
fixtureの無い項目は、次の版で黙って落ちても気付けない。
