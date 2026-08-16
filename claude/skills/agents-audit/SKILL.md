---
name: agents-audit
description: >
  .claude/agents/*.mdファイルの正確性とセキュリティを監査する。必須フィールド
  （name, description）、ツール制限（背景実行で取り上げられるツールへの依存、
  空集合への解決）、モデルとeffortの有効性、bypassPermissions警告、
  委譲判断に足るdescription品質、YAML構文を検証。プロジェクト
  (.claude/agents/) とユーザー (~/.claude/agents/) の両方をチェック。エージェント
  作成時、セキュリティ監査時、エージェント委譲の失敗デバッグに使用。スキルレビュー
  には使わない（/skill-auditを使用）。フックには使わない（/hooks-auditを使用）。
when_to_use: >
  「エージェント定義を見て」「サブエージェントがうまく呼ばれない」「agents/ をチェック」と言われたとき。.claude/agents/ 配下の .mdを追加・編集した直後。委譲が期待通りに起きないときの原因切り分け。
argument-hint: "[agents-dir or file] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch(domain:code.claude.com)
disallowed-tools: Edit, Write, NotebookEdit
context: fork
---

# /agents-audit — カスタムエージェント監査ツール

## フェーズ0: 知識更新（必ず最初に実行）

1. **WebFetch** `https://code.claude.com/docs/en/sub-agents`プロンプト:
   「サブエージェントのフロントマターフィールドの表を全項目そのまま抽出（必須・任意・
   既定値）、nameフォーマットと`:`の制約、**Available toolsの節（全サブエージェントから
   除去されるツールと、背景実行時に残る組み込みツールの正確な一覧）**、モデルの選択肢、
   effort、permissionMode値、bypassPermissionsの影響、前景と背景の違い、
   **プラグイン由来のエージェントで無視されるフィールド**、スコープの優先順位、
   ファイル監視と再起動が要る条件、descriptionの書き方を抽出」

2. 取得したルールをベースライン [references/checklist.md](references/checklist.md) とマージ。
   取得ドキュメントにチェックリストにない新ルールがあれば**新しい方を使用**し、レポートに
   「今回の実行で新たに適用したルール」として列挙する。

   **フィールドは追加され続ける。** checklistの「フロントマターの全フィールド」表と
   突き合わせ、監査対象のエージェントが使っていないフィールドを「未活用フィールド」として
   列挙する（使えるのに使っていないものは能動的に探さないと見つからない）。

## フェーズ1: エージェント検出

**まず`$ARGUMENTS`を解析する。**空でなければそれが対象パスであり、既定スキャンは行わない。

- `$ARGUMENTS`がパス → そのファイル/ディレクトリだけを監査
- `--all` → スキャン: `.claude/agents/`, `claude/agents/`, `~/.claude/agents/`
- 引数なし → `.claude/agents/`と`claude/agents/`のうち存在する方

※ `claude/`（ドットなし）も見るのは、設定の実体を`claude/`に置いて`~/.claude/`からsymlinkする
構成があるため。片側だけだと、呼び出し元が明示パスを渡し損ねた実行が黙って0件で終わる。

**0件だったら「問題なし」と結論しない。** 実行環境にそのパスが無いだけの可能性がある。
実測（2026-08-06の週次監査）: `claude-docs-deep-audit`がGitHub Actionsから`--all`で呼び、
`install.sh`を実行していない環境には`~/.claude/agents/`も`.claude/agents/`も無いため、
**0件ヒットで静かに空振りした**。

0件のときは次を必ずレポートに書く。

```
対象 0 件。スキャンしたパス: <実際に見たパス>
これは「エージェントが健全」ではなく「対象が見つからなかった」を意味する。
明示的にパスを渡して再実行すること。
```

## フェーズ2: 各エージェントの評価

[references/checklist.md](references/checklist.md) を読み込み、**全項目を評価する**。

| 群 | 項目 | 何を見るか |
|---|---|---|
| 必須 | R1-R4 | `name` / `description` / YAML。**`name`に`:`が入るとロードされない** |
| description | DQ1-DQ4 | いつ委譲するかが読み取れるか、"use proactively" の要否 |
| ツール | T1-T8 | 最小権限、MCPフルネーム、**空集合に解決されないか**、`Skill`と`skills`の混同 |
| モデル・実行形態 | MP1-MP7 | `model` / `effort` / `permissionMode` / `background` / `isolation` |
| スコープ | — | managed > project > userの優先順位、同名衝突 |
| セキュリティ | S1-S3 | `bypassPermissions`、シークレット、`hooks`の内容 |

**表は最低ラインであって探索の範囲ではない。** 項目に無い欠陥を見つけたら、それも出す。
実測では、項目表を持たない素のClaudeのほうが「仕込んでいない欠陥」を多く拾った
（`~/.claude/knowledge/agent-design.md`「監査スキルは検出力で勝てない」）。このskillの
価値は全項目をN/A込みで出す網羅性の側にあるので、**表を埋めることを目的にしない**。

### 最も見落とされるもの: ツールが消える3経路

**同じ定義が実行形態で違うツールに解決される。**書いたのに効かず、エラーも出ない。

| 経路 | 何が起きるか |
|---|---|
| **背景実行で削られる** | サブエージェントは既定で背景実行。`LSP`や`Task*`系は`tools`に書いても取り上げられる |
| **常に除去される** | `AskUserQuestion` `EndConversation` `EnterPlanMode` `ScheduleWakeup` `TaskOutput` `WaitForMcpServers` `Workflow`は前景にしても戻らない |
| **プラグイン由来で無視される** | `hooks` `mcpServers` `permissionMode`はプラグインから読まれると無視される |

3つともchecklistに正確な一覧と条件がある。**削られた結果`tools`が空集合になると起動に失敗する**（T7）。

### 未活用フィールドの検出

公式のフロントマターは16フィールドある（`prompt`はプログラマティック定義用で、ファイル定義では本文がこれに当たるため対象外）。checklistの一覧と突き合わせ、使っていないものを列挙する。特に次は見落とされやすい。

| フィールド | 何ができるか |
|---|---|
| `skills` | **Skillをプリロードする正しい手段。**`tools: Skill`とは別物 |
| `memory` | サブエージェント自身のauto memory（親のものは継承されない） |
| `disallowedTools` | 継承リストから個別に除去する |
| `isolation` | `worktree`で独立した作業ツリーを与える |
| `initialPrompt` | 起動時の最初のプロンプト |

## フェーズ3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 点数の重み付けは呼び出し元
（`claude-docs-deep-audit`のスコアカード）が持っており、ここで別の重みを持つと同じ指摘に
2つの点数が付く。出し終えたら`claude/rules/code-review-triage.md`の基準で「直す」と
「見送り（理由付き）」に分ける。

```
## エージェント監査: .claude/agents/

**エージェント数: {N}** | **指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**

| エージェント | モデル | ツール | 問題 |
|-------------|--------|-------|------|
| explorer | haiku | Read, Glob, Grep | OK |
| deployer | sonnet | ALL (継承) | [HIGH] T1: ツール制限なし |

### 直す
1. [CRITICAL] S1 (file:line) — <何が壊れるか>

### 見送り
1. [MEDIUM] DQ2 — <棄却理由>

### 今回の実行で新たに適用したルール
### 未活用フィールド
### この監査で測れないこと
```

**この6節はすべて必須。**末尾の3節はフェーズ4で中身を定める。

## 使用例

ユーザー: `/agents-audit`

**フェーズ4の3節まで含めた形が完成形。** ここを省くと、このskill固有の価値が出ない。

```
## エージェント監査: .claude/agents/

**エージェント数: 3** | **指摘: CRITICAL 1 / HIGH 1 / MEDIUM 0 / LOW 0**

**CRITICAL: admin が bypassPermissions: true**

| エージェント | モデル | 問題 |
|-------------|--------|------|
| explorer | haiku | OK |
| reviewer | sonnet | [MEDIUM] DQ2: 「コードを見る」だけで、どの状況で呼ぶかが読み取れない |
| admin | opus | [CRITICAL] S1: bypassPermissions: true |

（全項目の評価表 — N/A 込みで R1-R4 / DQ1-DQ4 / T1-T8 / MP1-MP7 / S1-S3 を出す）

### 今回の実行で新たに適用したルール

- `skills` フィールドの記述が公式に追加されていた（checklist に無し）

### 未活用フィールド

- `memory`: 3 体とも未使用。reviewer は履歴を持つと精度が上がる可能性
- `isolation`: 未使用。並列で書き換えないので現状で妥当

### この監査で測れないこと

静的監査のみ。委譲が起きるか、起きた後に働くかは未検証。
```

## フェーズ4: 自己申告

レポートの末尾に次の3節を必ず付ける。どれも**このskill固有の価値**であって、
素のClaudeによるレビューでは出てこない。

### 今回の実行で新たに適用したルール

フェーズ0で取得した公式ドキュメントに、[references/checklist.md](references/checklist.md)
へ載っていない項目があれば列挙する。無ければ「なし」と書く。

**フロントマターのフィールドは追加され続ける。** 新しいフィールドはこの節でしか見えない。

### 未活用フィールド

監査対象が使っていない公式フィールドを列挙する。`skills` / `memory` / `disallowedTools` /
`isolation` / `initialPrompt`は特に見落とされやすい。

### この監査で測れないこと

**静的監査のみ。委譲が起きるか、起きた後に働くかは未検証。**

| 測れない | 測るには |
|---|---|
| 委譲されるべき場面で委譲されるか | 該当する依頼を実際に投げて観察する |
| 委譲後に手順どおり働くか | transcriptを読む |
| `tools`が実行時に何に解決されるか | 実際に起動して使えたツールを見る（背景・前景で変わる） |

## トラブルシューティング

- **エージェントがロードされない**: `---`で開閉するYAMLに`name`と`description`があるか。**ファイル名は`name`と一致していなくてよい**（"The filename doesn't have to match"）。同一性は`name`だけで決まる。**`name`に`:`が入っているとロードされず、デバッグログにエラーが出るだけ**（v2.1.218より前は受け入れられていた）
- **新しく作ったのに反映されない**: ディレクトリの監視は**セッション開始時に存在したディレクトリだけ**をカバーする。そのスコープで最初のagentファイルを作った直後は**再起動が要る**。`--disable-slash-commands`で起動したセッションはそもそも監視しない
- **起動に失敗する**: `tools`に列挙したどれもツールに解決されていない可能性。背景実行で削られた結果ゼロになる場合を含む（checklist「ツールが消える3経路」）
- **プラグインのagentでhooksが効かない**: 仕様。プラグイン由来では`hooks` `mcpServers` `permissionMode`が無視される。必要なら`.claude/agents/`へコピーする
- **メイン会話のルールが効いていない**: サブエージェントは**フルのClaude Codeシステムプロンプトを受け取らない**。本文と作業ディレクトリなどの基本情報だけ
- **WebFetch失敗**: [references/checklist.md](references/checklist.md) 単体で評価し、レポートに「一次ソース未取得」と明記する

## このskillを直したとき

[evals/how-to-run.md](evals/how-to-run.md) の手順で回す。`evals/fixtures/broken-agents/`に
欠陥を仕込んである（内訳は [evals/evals.json](evals/evals.json)）。

**公式ドキュメントに新しいフィールドや制約が入ったときは、fixtureを先に足してから
checklistを直す。** fixtureの無い項目は、次の版で黙って落ちても気付けない。
