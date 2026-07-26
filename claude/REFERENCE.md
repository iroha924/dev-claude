# Claude Code リファレンス

> 最新の Claude Code ドキュメントを網羅したクイックリファレンス。
> 公式ドキュメント: https://code.claude.com/docs/en/

---

## 目次

- [公式ドキュメントリンク](#公式ドキュメントリンク)
- [ブログ・テックブログ](#ブログテックブログ)
- [CLAUDE.md](#claudemd)
- [Rules (.claude/rules/)](#rules-clauderules)
- [Settings (settings.json)](#settings-settingsjson)
- [Hooks](#hooks)
- [Skills (SKILL.md)](#skills-skillmd)
- [Subagents (.claude/agents/)](#subagents-claudeagents)
- [Permissions](#permissions)
- [MCP サーバー](#mcp-サーバー)
- [Plugins](#plugins)
- [CLI コマンド・フラグ](#cli-コマンドフラグ)
- [ビルトインコマンド](#ビルトインコマンド)
- [キーボードショートカット](#キーボードショートカット)
- [環境変数](#環境変数)
- [IDE 連携](#ide-連携)

---

## 公式ドキュメントリンク

| ページ | URL |
|--------|-----|
| Overview | https://code.claude.com/docs/en/overview |
| Quickstart | https://code.claude.com/docs/en/quickstart |
| Memory (CLAUDE.md) | https://code.claude.com/docs/en/memory |
| Settings | https://code.claude.com/docs/en/settings |
| Hooks | https://code.claude.com/docs/en/hooks |
| Hooks ガイド | https://code.claude.com/docs/en/hooks-guide |
| Skills | https://code.claude.com/docs/en/skills |
| Subagents | https://code.claude.com/docs/en/sub-agents |
| Agent Teams | https://code.claude.com/docs/en/agent-teams |
| Permissions | https://code.claude.com/docs/en/permissions |
| Permission Modes | https://code.claude.com/docs/en/permission-modes |
| MCP | https://code.claude.com/docs/en/mcp |
| Plugins | https://code.claude.com/docs/en/plugins |
| Plugins リファレンス | https://code.claude.com/docs/en/plugins-reference |
| Plugin マーケットプレイス | https://code.claude.com/docs/en/plugin-marketplaces |
| CLI リファレンス | https://code.claude.com/docs/en/cli-reference |
| ビルトインコマンド | https://code.claude.com/docs/en/commands |
| Interactive Mode | https://code.claude.com/docs/en/interactive-mode |
| 環境変数 | https://code.claude.com/docs/en/env-vars |
| Sandboxing | https://code.claude.com/docs/en/sandboxing |
| Model Config | https://code.claude.com/docs/en/model-config |
| Output Styles | https://code.claude.com/docs/en/output-styles |
| Fast Mode | https://code.claude.com/docs/en/fast-mode |
| Status Line | https://code.claude.com/docs/en/statusline |
| Keybindings | https://code.claude.com/docs/en/keybindings |
| Voice Dictation | https://code.claude.com/docs/en/voice-dictation |
| Chrome 連携 | https://code.claude.com/docs/en/chrome |
| VS Code | https://code.claude.com/docs/en/ide-integrations |
| JetBrains | https://code.claude.com/docs/en/jetbrains |
| Common Workflows | https://code.claude.com/docs/en/common-workflows |
| Headless / SDK | https://code.claude.com/docs/en/headless |
| GitHub Actions | https://code.claude.com/docs/en/github-actions |
| Remote Control | https://code.claude.com/docs/en/remote-control |
| Web Sessions | https://code.claude.com/docs/en/claude-code-on-the-web |
| Channels | https://code.claude.com/docs/en/channels |
| Monitoring & Usage | https://code.claude.com/docs/en/monitoring-usage |
| Data & Privacy | https://code.claude.com/docs/en/data-usage |
| Security | https://code.claude.com/docs/en/security |
| Troubleshooting | https://code.claude.com/docs/en/troubleshooting |
| Context Window | https://code.claude.com/docs/en/context-window |
| Checkpointing | https://code.claude.com/docs/en/checkpointing |
| Amazon Bedrock | https://code.claude.com/docs/en/amazon-bedrock |
| Google Vertex AI | https://code.claude.com/docs/en/google-vertex-ai |
| Changelog | https://code.claude.com/docs/en/changelog |
| Best Practices | https://code.claude.com/docs/en/best-practices |
| Sessions 管理 | https://code.claude.com/docs/en/sessions |
| Desktop アプリ | https://code.claude.com/docs/en/desktop |
| Code Review | https://code.claude.com/docs/en/code-review |
| Server Managed Settings | https://code.claude.com/docs/en/server-managed-settings |
| Scheduled Tasks (Web) | https://code.claude.com/docs/en/web-scheduled-tasks |
| Terminal Config | https://code.claude.com/docs/en/terminal-config |
| Tools Reference | https://code.claude.com/docs/en/tools-reference |
| Costs & Billing | https://code.claude.com/docs/en/costs |
| LLMs.txt (全ページ索引) | https://code.claude.com/docs/llms.txt |
| Docs Map | https://code.claude.com/docs/en/claude_code_docs_map |

## ブログ・テックブログ

### Anthropic 公式

| タイトル | URL |
|---------|-----|
| Claude Code 公式ページ | https://www.anthropic.com/claude-code |
| Claude Code ドキュメント | https://code.claude.com/docs/en/overview |
| Claude Code GitHub | https://github.com/anthropics/claude-code |
| Agent Skills 仕様 | https://agentskills.io |
| Anthropic ブログ | https://www.anthropic.com/blog |
| Anthropic Engineering ブログ | https://www.anthropic.com/engineering |
| Anthropic Research | https://www.anthropic.com/research |
| Claude API ドキュメント | https://docs.anthropic.com/en/docs |
| Claude Agent SDK | https://platform.claude.com/docs/en/agent-sdk/overview |
| Prompt Engineering ガイド | https://docs.anthropic.com/en/docs/build-with-claude/prompt-engineering |

### コミュニティ・リソース

| タイトル | URL |
|---------|-----|
| Claude Code Issues (バグ報告) | https://github.com/anthropics/claude-code/issues |
| Claude Code 公式プラグイン | https://github.com/anthropics/claude-plugins-official |
| Claude Code スキル例 | https://github.com/anthropics/skills |
| JSON Schema (settings.json) | https://json.schemastore.org/claude-code-settings.json |

---

## CLAUDE.md

### 配置場所と優先度

| スコープ | 配置場所 | 用途 |
|---------|---------|------|
| **Managed Policy** | macOS: `/Library/Application Support/ClaudeCode/CLAUDE.md` | 組織全体の必須ルール |
| **Project** | `./CLAUDE.md` or `./.claude/CLAUDE.md` | チーム共有のプロジェクトルール |
| **User** | `~/.claude/CLAUDE.md` | 個人のグローバル設定 |

**優先度**: Managed > Project > User（より具体的な方が優先）

### ベストプラクティス

- **200行以内** を目標に（長いと遵守率低下）
- **Markdown ヘッダー・箇条書き** で構造化
- **具体的・検証可能** な指示（「コードをきれいに書く」は NG）
- **矛盾を避ける**: CLAUDE.md と rules/ 間で同じ内容を重複させない
- **HTML コメント** `<!-- -->` はコンテキストから除外される（メンテナ用メモに使える）

### @import 構文

```markdown
@README.md でプロジェクト概要を参照
@docs/git-instructions.md
@~/.claude/my-project-instructions.md  # 個人ファイル（Git管理外）
```

- 相対パスは**含むファイルからの相対**（cwd ではない）
- 最大深度 5 段階
- 初回読み込み時に承認ダイアログ表示

### AGENTS.md との併用

```markdown
@AGENTS.md

## Claude Code 固有の設定
plan mode で `src/billing/` を変更すること。
```

### claudeMdExcludes（大規模モノレポ用）

```json
{
  "claudeMdExcludes": [
    "**/monorepo/CLAUDE.md",
    "/home/user/monorepo/other-team/.claude/rules/**"
  ]
}
```

---

## Rules (.claude/rules/)

### 基本

- `.claude/rules/` に Markdown ファイルを配置
- **1 ファイル = 1 トピック**（`testing.md`, `api-design.md` など）
- `paths` フロントマターなし → セッション開始時にロード
- `paths` フロントマターあり → マッチするファイル操作時にロード
- ユーザーレベル: `~/.claude/rules/` （全プロジェクト共通）
- シンボリックリンク対応

### Path-specific Rules

```markdown
---
paths:
  - "src/api/**/*.ts"
  - "src/**/*.{ts,tsx}"
---

# API 開発ルール

- 全エンドポイントに入力バリデーション必須
- 標準エラーレスポンス形式を使用
```

### Glob パターン

| パターン | マッチ対象 |
|---------|-----------|
| `**/*.ts` | 全ディレクトリの TypeScript ファイル |
| `src/**/*` | `src/` 配下の全ファイル |
| `*.md` | プロジェクトルートの Markdown |
| `src/components/*.tsx` | 特定ディレクトリの React コンポーネント |

---

## Settings (settings.json)

### ファイル配置と優先度

| スコープ | ファイル | 共有 |
|---------|--------|------|
| **Managed** | サーバー管理 / MDM / `managed-settings.json` | IT 管理 |
| **User** | `~/.claude/settings.json` | 個人 |
| **Project** | `.claude/settings.json` | Git 管理 |
| **Local** | `.claude/settings.local.json` | 個人（gitignore） |

**優先度**: Managed > CLI args > Local > Project > User

### 主要設定キー

```json
{
  "$schema": "https://json.schemastore.org/claude-code-settings.json"
}
```

| キー | 説明 | 例 |
|------|------|-----|
| `model` | デフォルトモデル | `"claude-sonnet-4-6"` |
| `effortLevel` | 思考レベル | `"low"` / `"medium"` / `"high"` |
| `language` | 応答言語 | `"japanese"` |
| `alwaysThinkingEnabled` | 拡張思考の常時有効化 | `true` |
| `env` | 環境変数 | `{"FOO": "bar"}` |
| `permissions.allow` | 許可ルール | `["Bash(npm run *)"]` |
| `permissions.deny` | 拒否ルール | `["Read(./.env)"]` |
| `permissions.ask` | 確認ルール | `["Bash(git push *)"]` |
| `permissions.defaultMode` | デフォルト権限モード | `"default"` / `"acceptEdits"` / `"plan"` / `"auto"` |
| `hooks` | ライフサイクルフック | [Hooks セクション参照](#hooks) |
| `statusLine` | カスタムステータスライン | `{"type": "command", "command": "..."}` |
| `attribution.commit` | コミット帰属表示 | `""` で非表示 |
| `attribution.pr` | PR 帰属表示 | `""` で非表示 |
| `includeGitInstructions` | Git 組み込み指示 | `false` で無効化 |
| `autoMemoryEnabled` | 自動メモリ | `true` / `false` |
| `autoMemoryDirectory` | メモリ保存先 | `"~/my-memory-dir"` |
| `outputStyle` | 出力スタイル | `"Explanatory"` |
| `voiceEnabled` | 音声入力 | `true` |
| `autoUpdatesChannel` | 更新チャネル | `"stable"` / `"latest"` |
| `cleanupPeriodDays` | セッション保持日数 | `30` |
| `spinnerVerbs` | スピナー動詞 | `{"mode": "append", "verbs": [...]}` |
| `spinnerTipsEnabled` | スピナーヒント | `true` / `false` |
| `prefersReducedMotion` | アニメーション軽減 | `true` |
| `respectGitignore` | @ 補完で gitignore 尊重 | `true` |
| `fileSuggestion` | カスタムファイル補完 | `{"type": "command", "command": "..."}` |
| `agent` | メインスレッドのエージェント | `"code-reviewer"` |
| `availableModels` | 選択可能モデル制限 | `["sonnet", "haiku"]` |
| `modelOverrides` | モデル ID マッピング | `{"claude-opus-4-6": "arn:aws:..."}` |
| `plansDirectory` | プランファイル保存先 | `"./plans"` |
| `fastModePerSessionOptIn` | Fast mode セッション単位 | `true` |
| `disableAllHooks` | 全フック無効化 | `true` |

### Plugin 設定

| キー | 説明 |
|------|------|
| `enabledPlugins` | 有効プラグイン |
| `extraKnownMarketplaces` | カスタムマーケットプレイス |
| `enableAllProjectMcpServers` | プロジェクト MCP 全承認 |
| `enabledMcpjsonServers` | 承認する MCP サーバー |
| `disabledMcpjsonServers` | 拒否する MCP サーバー |

### Sandbox 設定

| キー | 説明 |
|------|------|
| `sandbox.enabled` | サンドボックス有効化 |
| `sandbox.autoAllowBashIfSandboxed` | サンドボックス内 Bash 自動許可 |
| `sandbox.excludedCommands` | サンドボックス除外コマンド |
| `sandbox.filesystem.allowWrite` | 書き込み許可パス |
| `sandbox.filesystem.denyWrite` | 書き込み拒否パス |
| `sandbox.filesystem.denyRead` | 読み取り拒否パス |
| `sandbox.network.allowedDomains` | 許可ドメイン |
| `sandbox.network.allowLocalBinding` | localhost バインド許可 |

### Worktree 設定

| キー | 説明 |
|------|------|
| `worktree.symlinkDirectories` | シンボリックリンクするディレクトリ |
| `worktree.sparsePaths` | Sparse checkout パス |

### ~/.claude.json 設定（グローバル）

| キー | 説明 |
|------|------|
| `editorMode` | `"normal"` / `"vim"` |
| `showTurnDuration` | ターン所要時間表示 |
| `terminalProgressBarEnabled` | ターミナルプログレスバー |
| `autoConnectIde` | IDE 自動接続 |
| `teammateMode` | チームメイト表示モード |

---

## Hooks

### 全イベント一覧（25 イベント）

| イベント | マッチャー対象 | ブロック可能 |
|---------|--------------|------------|
| `SessionStart` | セッションソース: `startup`, `resume`, `clear`, `compact` | No |
| `SessionEnd` | 終了理由: `clear`, `resume`, `logout`, `prompt_input_exit`, `other` | No |
| `InstructionsLoaded` | ロード理由: `session_start`, `nested_traversal`, `path_glob_match`, `include`, `compact` | No |
| `UserPromptSubmit` | マッチャーなし | Yes |
| `PreToolUse` | ツール名: `Bash`, `Edit`, `mcp__*` | Yes |
| `PermissionRequest` | ツール名 | Yes |
| `PostToolUse` | ツール名 | No |
| `PostToolUseFailure` | ツール名 | No |
| `Stop` | マッチャーなし | Yes |
| `StopFailure` | エラー種別: `rate_limit`, `authentication_failed`, `billing_error`, `server_error`, `max_output_tokens`, `unknown` | No |
| `Notification` | 通知種別: `permission_prompt`, `idle_prompt`, `auth_success`, `elicitation_dialog` | No |
| `SubagentStart` | エージェント名 | No |
| `SubagentStop` | エージェント名 | Yes |
| `TaskCreated` | マッチャーなし | Yes |
| `TaskCompleted` | マッチャーなし | Yes |
| `TeammateIdle` | マッチャーなし | Yes |
| `ConfigChange` | 設定ソース: `user_settings`, `project_settings`, `local_settings`, `policy_settings`, `skills` | Yes |
| `CwdChanged` | マッチャーなし | No |
| `FileChanged` | ファイル名（basename） | No |
| `WorktreeCreate` | マッチャーなし | Yes |
| `WorktreeRemove` | マッチャーなし | No |
| `PreCompact` | トリガー: `manual`, `auto` | No |
| `PostCompact` | トリガー: `manual`, `auto` | No |
| `Elicitation` | MCP サーバー名 | Yes |
| `ElicitationResult` | MCP サーバー名 | Yes |
| `PermissionDenied` | ツール名（v2.1.88 新規）auto mode 拒否後にリトライ可能 | No |

### ハンドラータイプ（4 種類）

#### 1. command

```json
{
  "type": "command",
  "command": "path/to/script.sh",
  "async": false,
  "shell": "bash"
}
```

| フィールド | 必須 | デフォルト | 説明 |
|-----------|------|-----------|------|
| `command` | Yes | - | シェルコマンド |
| `async` | No | `false` | バックグラウンド実行 |
| `shell` | No | `"bash"` | `"bash"` or `"powershell"` |

#### 2. http

```json
{
  "type": "http",
  "url": "http://localhost:8080/hooks/pre-tool-use",
  "headers": { "Authorization": "Bearer $MY_TOKEN" },
  "allowedEnvVars": ["MY_TOKEN"]
}
```

#### 3. prompt

```json
{
  "type": "prompt",
  "prompt": "このコマンドは安全ですか？ $ARGUMENTS",
  "model": "fast-model"
}
```

#### 4. agent

```json
{
  "type": "agent",
  "prompt": "デプロイの安全性を検証してください。 $ARGUMENTS"
}
```

### 共通フィールド

| フィールド | 必須 | デフォルト | 説明 |
|-----------|------|-----------|------|
| `type` | Yes | - | ハンドラータイプ |
| `if` | No | - | 権限ルール構文フィルタ: `"Bash(rm *)"`, `"Edit(*.ts)"` |
| `timeout` | No | command: 600s, http: 30s, prompt: 30s, agent: 60s | タイムアウト秒数 |
| `statusMessage` | No | - | 実行中のスピナーメッセージ |
| `once` | No | `false` | セッション内で 1 回のみ実行 |

### 設定構造

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "./scripts/validate.sh",
            "timeout": 10,
            "statusMessage": "コマンド検証中..."
          }
        ]
      }
    ]
  }
}
```

### 終了コード

| コード | 動作 |
|-------|------|
| `0` | 成功（stdout を JSON パース） |
| `2` | ブロック（イベントにより挙動異なる） |
| その他 | 非ブロッキングエラー |

### 環境変数（フック内で利用可能）

| 変数 | 説明 |
|------|------|
| `$CLAUDE_PROJECT_DIR` | プロジェクトルート |
| `$CLAUDE_ENV_FILE` | 環境変数永続化ファイル |
| `$CLAUDE_CODE_REMOTE` | Web 版では `"true"` |
| `${CLAUDE_PLUGIN_ROOT}` | プラグインインストールディレクトリ |
| `${CLAUDE_PLUGIN_DATA}` | プラグイン永続データディレクトリ |

---

## Skills (SKILL.md)

### フロントマター全フィールド

| フィールド | 必須 | 説明 |
|-----------|------|------|
| `name` | No | スキル名（kebab-case, 1-64文字, `--` 禁止, `claude`/`anthropic` 接頭辞禁止） |
| `description` | 推奨 | WHAT + WHEN を含む。250文字で切り詰め。1024文字上限 |
| `argument-hint` | No | 引数ヒント: `[issue-number]` |
| `disable-model-invocation` | No | `true` でモデル自動起動を無効化 |
| `user-invocable` | No | `false` で `/` メニューから非表示 |
| `allowed-tools` | No | 許可ツール: `Read, Grep, Glob` |
| `model` | No | モデル指定 |
| `effort` | No | `low` / `medium` / `high` / `max` |
| `context` | No | `fork` でサブエージェント実行 |
| `agent` | No | `context: fork` 時のエージェントタイプ |
| `hooks` | No | スキル固有のフック |
| `paths` | No | 自動アクティベーション用 glob パターン |
| `shell` | No | `bash` (デフォルト) / `powershell` |

### 文字列置換

| 変数 | 説明 |
|------|------|
| `$ARGUMENTS` | 全引数 |
| `$ARGUMENTS[N]` / `$N` | N 番目の引数（0-based） |
| `${CLAUDE_SESSION_ID}` | セッション ID |
| `${CLAUDE_SKILL_DIR}` | SKILL.md のディレクトリ |
| `` !`command` `` | 動的コンテキスト注入（前処理） |

### バンドルスキル

| スキル | 用途 |
|--------|------|
| `/batch <指示>` | 大規模並列変更（worktree ごとに PR 作成） |
| `/claude-api` | Claude API リファレンスロード |
| `/debug [説明]` | デバッグログ有効化・分析 |
| `/loop [間隔] <プロンプト>` | 定期実行 |
| `/simplify [焦点]` | コード品質レビュー＋修正 |

---

## Subagents (.claude/agents/)

### フロントマター全フィールド

| フィールド | 必須 | 説明 |
|-----------|------|------|
| `name` | Yes | 一意識別子（lowercase-hyphen） |
| `description` | Yes | いつ委譲するかの説明 |
| `tools` | No | 許可ツール（省略=全継承） |
| `disallowedTools` | No | 拒否ツール |
| `model` | No | `sonnet`, `opus`, `haiku`, フル ID, `inherit` |
| `permissionMode` | No | `default`, `acceptEdits`, `dontAsk`, `bypassPermissions`, `plan` |
| `maxTurns` | No | 最大ターン数 |
| `skills` | No | プリロードするスキル |
| `mcpServers` | No | MCP サーバー（インライン定義 or 名前参照） |
| `hooks` | No | エージェント固有フック |
| `memory` | No | `user`, `project`, `local` |
| `background` | No | `true` でバックグラウンド実行 |
| `effort` | No | `low` / `medium` / `high` / `max` |
| `isolation` | No | `worktree` で git worktree 分離 |
| `initialPrompt` | No | `--agent` 時の初期プロンプト |

### ビルトインエージェント

| エージェント | モデル | ツール | 用途 |
|-------------|--------|-------|------|
| **Explore** | Haiku | 読み取り専用 | コードベース検索・分析 |
| **Plan** | 継承 | 読み取り専用 | プランモードのリサーチ |
| **general-purpose** | 継承 | 全ツール | 複雑なマルチステップタスク |
| **Bash** | 継承 | - | ターミナルコマンド |
| **statusline-setup** | Sonnet | - | ステータスライン設定 |
| **Claude Code Guide** | Haiku | - | Claude Code に関する質問 |

---

## Permissions

### 権限モード

| モード | 説明 |
|-------|------|
| `default` | 標準（初回使用時に確認） |
| `acceptEdits` | ファイル編集を自動承認 |
| `plan` | 分析のみ（変更不可） |
| `auto` | AI 分類器による自動判定（リサーチプレビュー） |
| `dontAsk` | 事前許可されたツールのみ |
| `bypassPermissions` | 確認スキップ（危険） |

### ルール構文

| ルール | マッチ対象 |
|-------|-----------|
| `Bash` | 全 Bash コマンド |
| `Bash(npm run *)` | `npm run` で始まるコマンド |
| `Read(./.env)` | .env ファイルの読み取り |
| `Edit(/src/**/*.ts)` | src 配下の TS ファイル編集 |
| `WebFetch(domain:example.com)` | ドメイン指定の WebFetch |
| `mcp__server__tool` | 特定 MCP ツール |
| `Agent(Explore)` | Explore エージェント |
| `Skill(deploy *)` | deploy スキル |

### Read/Edit パスプレフィックス

| プレフィックス | 意味 | 例 |
|--------------|------|-----|
| `//path` | 絶対パス | `Read(//Users/alice/secrets/**)` |
| `~/path` | ホームディレクトリ | `Read(~/Documents/*.pdf)` |
| `/path` | プロジェクトルート相対 | `Edit(/src/**/*.ts)` |
| `path` / `./path` | カレントディレクトリ相対 | `Read(*.env)` |

---

## MCP サーバー

### 設定ファイル

| スコープ | ファイル |
|---------|--------|
| User | `~/.claude.json` |
| Project | `.mcp.json` |
| Managed | `managed-mcp.json` |

### 設定例

```json
{
  "mcpServers": {
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp/"
    },
    "local-tool": {
      "type": "stdio",
      "command": "npx",
      "args": ["-y", "@tool/mcp-server"]
    }
  }
}
```

### トランスポート種別

| 種別 | 説明 |
|------|------|
| `stdio` | ローカルプロセス（stdin/stdout） |
| `http` | HTTP ストリーミング |
| `sse` | Server-Sent Events |
| `ws` | WebSocket |

---

## Plugins

### ディレクトリ構造

```
my-plugin/
├── .claude-plugin/
│   └── plugin.json       # マニフェスト
├── skills/               # スキル
├── agents/               # エージェント
├── commands/             # コマンド
├── hooks/
│   └── hooks.json        # フック
├── .mcp.json             # MCP サーバー
├── .lsp.json             # LSP サーバー
└── settings.json         # デフォルト設定
```

### CLI コマンド

```bash
claude plugin install code-review@claude-plugins-official
claude plugin list
claude plugin remove <plugin-name>
```

---

## CLI コマンド・フラグ

### 主要コマンド

| コマンド | 説明 |
|---------|------|
| `claude` | インタラクティブセッション開始 |
| `claude "query"` | 初期プロンプト付きセッション |
| `claude -p "query"` | SDK モード（非対話） |
| `claude -c` | 直近の会話を再開 |
| `claude -r "name"` | セッション名/ID で再開 |
| `claude update` | 最新版に更新 |
| `claude agents` | エージェント一覧 |
| `claude mcp` | MCP サーバー管理 |
| `claude auto-mode defaults` | Auto モードのデフォルトルール表示 |

### 主要フラグ

| フラグ | 説明 |
|-------|------|
| `--model` | モデル指定 (`sonnet`, `opus`, フル ID) |
| `--effort` | 思考レベル (`low`/`medium`/`high`/`max`) |
| `--permission-mode` | 権限モード |
| `--agent` | セッション全体をエージェントとして実行 |
| `--add-dir` | 追加ワーキングディレクトリ |
| `--worktree`, `-w` | Git worktree で分離実行 |
| `--tmux` | worktree 用 tmux セッション |
| `--bare` | 最小モード（高速起動） |
| `--mcp-config` | MCP 設定ファイル指定 |
| `--tools` | 使用可能ツール制限 |
| `--allowedTools` | 許可ツール追加 |
| `--disallowedTools` | 拒否ツール |
| `--system-prompt` | システムプロンプト置換 |
| `--append-system-prompt` | システムプロンプト追記 |
| `--json-schema` | 構造化出力スキーマ |
| `--max-turns` | 最大ターン数 |
| `--max-budget-usd` | 最大予算 |
| `--remote` | Web セッション作成 |
| `--remote-control` | リモートコントロール有効化 |
| `--chrome` | Chrome 連携有効化 |
| `--debug` | デバッグモード |
| `--verbose` | 詳細ログ |

---

## ビルトインコマンド

| コマンド | 説明 |
|---------|------|
| `/clear` | 会話履歴クリア（`/reset`, `/new`） |
| `/compact [指示]` | コンテキスト圧縮 |
| `/config` | 設定画面（`/settings`） |
| `/context` | コンテキスト使用量可視化 |
| `/copy [N]` | 応答をクリップボードにコピー |
| `/diff` | インタラクティブ diff ビューア |
| `/effort` | 思考レベル設定 |
| `/export` | 会話エクスポート |
| `/fast` | Fast mode トグル |
| `/help` | ヘルプ |
| `/hooks` | フック設定表示 |
| `/init` | CLAUDE.md 自動生成 |
| `/memory` | メモリファイル管理 |
| `/model` | モデル切替 |
| `/permissions` | 権限管理 |
| `/plan` | プランモード開始 |
| `/plugin` | プラグイン管理 |
| `/pr-comments` | PR コメント取得 |
| `/release-notes` | リリースノート |
| `/resume` | セッション再開 |
| `/rewind` | コード/会話の巻き戻し（`/checkpoint`） |
| `/sandbox` | サンドボックストグル |
| `/schedule` | スケジュールタスク |
| `/security-review` | セキュリティレビュー |
| `/skills` | スキル一覧 |
| `/stats` | 使用統計 |
| `/status` | ステータス情報 |
| `/statusline` | ステータスライン設定 |
| `/tasks` | バックグラウンドタスク管理 |
| `/theme` | テーマ変更 |
| `/vim` | Vim モードトグル |
| `/voice` | 音声入力トグル |
| `/agents` | エージェント管理 |
| `/btw` | サイドクエスチョン |
| `/color` | プロンプトバーの色変更 |
| `/branch` | 会話分岐（`/fork`） |
| `/add-dir` | ディレクトリ追加 |
| `/rename` | セッション名変更 |
| `/insights` | セッション分析レポート |
| `/keybindings` | キーバインド設定 |
| `/mcp` | MCP サーバー管理 |
| `/desktop` | デスクトップアプリで続行 |
| `/doctor` | インストール診断 |

---

## キーボードショートカット

### 一般操作

| ショートカット | 説明 |
|--------------|------|
| `Ctrl+C` | 入力/生成キャンセル |
| `Ctrl+D` | セッション終了 |
| `Ctrl+G` / `Ctrl+X Ctrl+E` | テキストエディタで編集 |
| `Ctrl+L` | 画面クリア |
| `Ctrl+O` | 詳細出力トグル |
| `Ctrl+R` | 履歴検索 |
| `Ctrl+V` / `Cmd+V` | 画像ペースト |
| `Ctrl+B` | タスクをバックグラウンドに |
| `Ctrl+T` | タスクリストトグル |
| `Shift+Tab` / `Alt+M` | 権限モード切替 |
| `Option+P` / `Alt+P` | モデル切替 |
| `Option+T` / `Alt+T` | 拡張思考トグル |
| `Option+O` / `Alt+O` | Fast mode トグル |
| `Esc` + `Esc` | 巻き戻し/サマリー |

### マルチライン入力

| 方法 | ショートカット |
|------|--------------|
| エスケープ | `\` + `Enter` |
| macOS | `Option+Enter` |
| Shift+Enter | iTerm2, WezTerm, Ghostty, Kitty |
| 制御文字 | `Ctrl+J` |

### クイックコマンド

| 入力 | 説明 |
|------|------|
| `/` | コマンド/スキル |
| `!` | Bash モード |
| `@` | ファイルパス補完 |

---

## 環境変数

### 主要変数

| 変数 | 説明 |
|------|------|
| `ANTHROPIC_API_KEY` | API キー |
| `ANTHROPIC_MODEL` | モデル指定 |
| `CLAUDE_CODE_USE_BEDROCK=1` | Bedrock 使用 |
| `CLAUDE_CODE_USE_VERTEX=1` | Vertex AI 使用 |
| `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` | 自動メモリ無効化 |
| `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` | バックグラウンドタスク無効化 |
| `CLAUDE_CODE_ENABLE_TELEMETRY=1` | テレメトリ有効化 |
| `CLAUDE_CODE_SIMPLE=1` | シンプルモード（`--bare` 相当） |
| `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` | 自動圧縮閾値（%） |
| `CLAUDE_CODE_NEW_INIT=true` | `/init` のインタラクティブモード |
| `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1` | 追加ディレクトリの CLAUDE.md 読み込み |
| `SLASH_COMMAND_TOOL_CHAR_BUDGET` | スキル説明文の文字予算 |
| `CLAUDE_CODE_SUBAGENT_MODEL` | サブエージェントモデル上書き |
| `CLAUDE_CODE_TASK_LIST_ID` | タスクリスト ID |
| `CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION` | プロンプト提案 |
| `CLAUDE_CODE_NO_FLICKER=1` | フリッカーフリーレンダリング（v2.1.88） |
| `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` | サブプロセスの認証情報除去 |
| `CLAUDE_CODE_MCP_SERVER_NAME` | MCP サーバー名環境変数 |
| `CLAUDE_CODE_MCP_SERVER_URL` | MCP サーバー URL 環境変数 |
| `CLAUDE_STREAM_IDLE_TIMEOUT_MS` | ストリーミングタイムアウト (デフォルト: 90000ms) |
| `MAX_THINKING_TOKENS` | 拡張思考トークン予算 |
| `MAX_MCP_OUTPUT_TOKENS` | MCP ツール応答上限 (デフォルト: 25000) |
| `MCP_TIMEOUT` | MCP サーバー起動タイムアウト |
| `MCP_TOOL_TIMEOUT` | MCP ツール実行タイムアウト |
| `CLAUDE_CODE_SCROLL_SPEED` | マウスホイールスクロール速度 (1-20) |
| `DISABLE_AUTOUPDATER` | 自動更新無効化 |
| `DISABLE_PROMPT_CACHING` | プロンプトキャッシュ無効化 |
| `ENABLE_TOOL_SEARCH` | MCP ツール検索モード (auto/true/false) |

---

## IDE 連携

### VS Code

- **拡張機能**: `anthropic.claude-code`
- **要件**: VS Code 1.98.0+
- **インストール**: Extensions → "Claude Code" 検索
- **ショートカット**:
  - `Cmd+Esc`: エディタ ↔ Claude フォーカス切替
  - `Cmd+Shift+Esc`: 新規タブ
  - `Option+K`: @メンション挿入
  - `Cmd+N`: 新規会話
- **URI ハンドラ**: `vscode://anthropic.claude-code/open?prompt=...`
- **設定**:
  - `claudeCode.initialPermissionMode`: デフォルト権限モード
  - `claudeCode.useTerminal`: ターミナルモード
  - `claudeCode.selectedModel`: モデル
  - `claudeCode.autosave`: 自動保存

### JetBrains

- IntelliJ IDEA, WebStorm, PyCharm 等対応
- Plugin Marketplace からインストール
- 公式ドキュメント: https://code.claude.com/docs/en/jetbrains

### Chrome 連携

- Chrome 拡張: `Claude in Chrome`
- `@browser` で操作指示
- ログイン状態共有
- `claude --chrome` / `--no-chrome` で制御

---

## モデル一覧（2025-2026）

| モデル | ID | エイリアス |
|-------|-----|----------|
| Claude Opus 4.6 | `claude-opus-4-6` | `opus` |
| Claude Sonnet 4.6 | `claude-sonnet-4-6` | `sonnet` |
| Claude Haiku 4.5 | `claude-haiku-4-5-20251001` | `haiku` |

---

*最終更新: 2026-03-31*
*公式ドキュメント: https://code.claude.com/docs/en/*
