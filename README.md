# hir4ta-developer

Claude Code の個人設定一式。`~/.claude` から symlink で参照させ、複数の PC で同じ設定を使う。

## セットアップ

```bash
git clone git@github.com:iroha924/hir4ta-developer.git ~/Projects/hir4ta-developer
~/Projects/hir4ta-developer/install.sh
```

`install.sh` は `~/.claude` 配下に symlink を張る。既に実体のファイル・ディレクトリがある場合は `*.bak-<timestamp>` に退避してから張るので、既存環境で実行しても壊れない。

## 更新の流れ

**編集はリポジトリ側のパスで行う。**`~/.claude/rules/foo.md`（symlink）を編集しても symlink 経由で同じ実体が変わるので結果は同じだが、**`/rewind` が効かなくなる**（理由は下記）。

```bash
cd ~/Projects/hir4ta-developer
$EDITOR claude/rules/foo.md
git add -A && git commit -m "docs: ルールを更新" && git push
```

他の PC では `git pull` だけで反映される（symlink なので再コピーは不要）。

### なぜ symlink 側で編集しないのか

Claude Code のチェックポイント機能は、**symlink とハードリンクのパスを復元しない**。

> Checkpointing doesn't rewind symlinked or hard-linked files. … Claude Code skips any tracked path that is a symlink or hard link and shows a `Restored the code, but skipped N files` warning.
> — [Checkpointing](https://code.claude.com/docs/en/checkpointing)

このリポジトリは配布方式が丸ごと symlink なので、`~/.claude/` 側のパスで編集すると **`/rewind` の「コードを復元」がそのファイルだけ黙って素通りする**。警告は出るがスキップ件数だけで、どのファイルかは表示されない（`/debug` を有効にすれば `~/.claude/debug/<session-id>.txt` に記録される）。

リポジトリ側の実体ファイルを編集していれば通常どおり復元される。

なお subagent が行った編集も復元されない。ただし `context: fork` を**フォアグラウンド**で走らせた場合（`background: false`）は呼び出したターン内の編集なので復元対象になる。

## 構成

```
claude/
├── CLAUDE.md          グローバル指示（全プロジェクト共通）
├── settings.json      権限・プラグイン・言語設定
├── statusline.sh      ステータスライン（レート制限とコンテキスト使用量を表示）
├── agents/            サブエージェント定義
├── rules/             パス条件付きでロードされるルール
├── local-marketplace/ 自作プラグイン（symlink せず、settings.json から GitHub 経由で参照）
├── scheduled-tasks/   定期実行タスク
└── skills/            スキル
knowledge/             公式情報ウォッチが蓄積するベストプラクティス集（~/.claude/knowledge へ symlink）
```

`~/.claude` 側での対応:

| リポジトリ側 | `~/.claude` 側 |
| --- | --- |
| `claude/CLAUDE.md` 他のファイル | 同名の symlink |
| `claude/agents/` `rules/` `scheduled-tasks/` | ディレクトリごと symlink |
| `claude/skills/<name>/` | `~/.claude/skills/<name>` として**スキル個別に** symlink |
| `knowledge/`（リポジトリ直下） | `~/.claude/knowledge` として symlink。常駐ロードはされず、必要時に参照される |

`skills` だけディレクトリ単位で張らないのは、`~/.claude/skills` に外部インストールのスキルが同居するため。`hallmark`（`nutlope/hallmark` を `~/.agents/skills/` へインストールしたもの）は `.skill-lock.json` の hash 管理下にあり、ディレクトリごと置き換えると巻き込んでしまう。

`local-marketplace/` は symlink しない。`settings.json` の `extraKnownMarketplaces.local` が `source: github` でこのリポジトリ自体を指しており、Claude Code が clone して読むのでローカルのパスに依存しない。

```json
"local": {
  "source": {
    "source": "github",
    "repo": "iroha924/hir4ta-developer",
    "path": "claude/local-marketplace/.claude-plugin/marketplace.json"
  }
}
```

以前は `/Users/<ユーザー名>/.claude/local-marketplace` を直書きしていたため、別の OS・別のユーザー名の PC では解決しなかった。**プラグインを編集したら push するまで反映されない**点だけ注意（ローカルのファイルを直接読む方式ではなくなった）。

## フックを置かない方針

`PreToolUse` フックは廃止した。個人用のルールセットに対して割に合わなかった。

- 元は `--no-verify` を弾く 27 行だった。「`bash -c` 経由なら抜ける」「`eval` なら抜ける」を塞ぐうちに 669 行のシェルパーサになり、回帰テストが 232 件まで膨らんだ
- **シェル構文は実質無限なので、この方向に終端がない**。1 つ塞ぐと隣の面が開く
- そして実際に危険だったバグは全部、その複雑さ自体が原因だった。終了ステータスの取りこぼしで全チェックが無効化、文字ループが二次オーダーでタイムアウト → fail-open、`bash` 3.2 非対応で macOS では無検査。素朴な実装なら起きない
- 脅威モデルが違う。ここでコマンドを書くのは Claude であって、フックを騙そうとする攻撃者ではない。現実の失敗は「うっかり `--no-verify`」であり、それは `rules/git-commit.md` と `settings.json` の `permissions` で足りる

`CLAUDE.md` の最上位に「KISS は他のすべてのルールに優先する」と書いてある以上、その隣に 669 行のパーサを置いておくのは筋が通らない。**ウォッチ／監査ルーティンがフックの追加を提案してきた場合も、この判断を覆す新しい根拠がない限り採用しない。**

既にセットアップ済みの PC では `git pull` 後に `~/.claude/hooks` がリンク切れとして残る。`install.sh` を再実行すれば掃除される（リンク先が本リポジトリ配下の壊れた symlink のみを削除するので、外部インストールのスキルは巻き込まない）。

## Bash のサンドボックス

`settings.json` で `sandbox.enabled` を有効にしてある。Bash コマンドとその**子プロセス**の到達範囲を OS が強制する（macOS は Seatbelt、Linux / WSL2 は bubblewrap）。

```json
"sandbox": {
  "enabled": true,
  "credentials": {
    "files": [
      { "path": "~/.ssh",   "mode": "deny" },
      { "path": "~/.aws",   "mode": "deny" },
      { "path": "~/.gnupg", "mode": "deny" }
    ]
  },
  "filesystem": {
    "allowWrite": [
      "~/Library/pnpm/store", "~/Library/Caches/pnpm",
      "~/.local/share/pnpm/store", "~/.cache/pnpm",
      "~/.npm"
    ]
  },
  "network": {
    "allowedDomains": ["registry.npmjs.org", "*.npmjs.org"]
  },
  "excludedCommands": ["docker", "gh", "gcloud", "terraform", "git"]
}
```

フックを捨てた後の受け皿がこれになる。フックは「コマンド文字列を読んで意図を当てる」方式だったので、`cat` を `less` や `xxd` や `python -c` に替えられると破れた。サンドボックスは**実行後の到達範囲を縛る**ので、文字列の解析を必要としない。`permissions.deny` の限界（`Read(...)` は Bash 経由を塞がない、Bash パターンは前方一致で迂回される）は `rules/ai-agent-security.md` に書いてあるとおりで、そこを埋める層。

既定の境界は「書き込みは作業ディレクトリとセッションの一時ディレクトリのみ」「ネットワークは事前許可なし、初回に確認」。読み取りは既定で広いので、秘密ファイルは上記の `credentials.files` で明示的に塞いでいる。

### 挙動の変化: 確認プロンプトが減る

サンドボックス内で実行できた Bash コマンドは**確認なしで走る**（`autoAllowBashIfSandboxed` の既定が `true`）。境界そのものが承認の代わりになるという設計で、これが導入の主目的でもある。

ただし次は変わらず効く。

- `permissions.deny` は常に優先される
- `/` やホームディレクトリを対象にした `rm` は依然として確認を求める
- `Bash(git push *)` のような**引数まで指定した** ask ルールはサンドボックス下でも確認を求める

毎ターンの承認を減らしたくない場合は `sandbox.autoAllowBashIfSandboxed` を `false` にする（隔離は保ったまま確認だけ戻る）。

### ルーティンとの相互作用

日次・週次のルーティンは無人セッションで `git push` を実行する。当初これがサンドボックスのネットワーク層と衝突する懸念があったが、**`git` を `excludedCommands` に入れたことで解消**した（git はサンドボックス外で従来どおり動く）。

万一それでも失敗した場合は**通知に出る**（`claude-docs-watch` の手順 8 が「できなかったこと」を必ず報告する）。静かに壊れる経路ではないので、通知を読んでいれば気づける。

### 各 OS でのセットアップ

| OS | 必要なもの |
| --- | --- |
| macOS | なし（Seatbelt 内蔵） |
| Linux / WSL2 | `bubblewrap` と `socat`（`apt install bubblewrap socat` 等）。Unix ドメインソケットを塞ぐ seccomp フィルタは任意で `npm i -g @anthropic-ai/sandbox-runtime` |
| Windows ネイティブ | **非対応**。WSL2 上で動かす |

依存が足りない環境では**警告を出して非サンドボックスで実行する**（起動を止めない）ので、未整備の PC でも壊れない。`/sandbox` を開くと現在のモードと不足している依存が確認できる。

### 相性の悪いコマンド（実地で確認したもの）

導入初日に踏んだものを反映してある。原因が 3 種類あり、それぞれ対処が違う。

**TLS 検証に失敗する（Go 製 CLI）— `excludedCommands` で外す**

`gh` `gcloud` `terraform` は Seatbelt 下で証明書検証に失敗する。公式に名指しで記載がある既知の非互換で、ドメインを許可しても直らない。

```
Post "https://api.github.com/graphql": tls: failed to verify certificate
```

`curl` は通るのに `gh` だけ落ちるのが特徴。

**SSH が通らない — `excludedCommands` で外す**

サンドボックスのネットワークは HTTP/SOCKS プロキシ経由なので SSH が通らない。

```
nc: authentication method negotiation failed
```

このリポジトリは SSH で clone する前提なので、`git` を除外しないと `push` `fetch` が軒並み落ちる。**`git` を除外している理由はこれ**（公式ドキュメントに明記はなく、上のログからの推測）。

**書き込み先が作業ディレクトリの外 — `filesystem.allowWrite` で許可する**

`pnpm install` はグローバルストアに書いて `node_modules` へハードリンクするので、作業ディレクトリしか書けないサンドボックスでは失敗する。公式はこのケースについて、`excludedCommands` で丸ごと外すより **`allowWrite` でパスを許可する方を推奨**している。

**許可するのはストアとキャッシュだけにする。** pnpm のデータディレクトリを丸ごと許可してはいけない。ストアとグローバルパッケージは同じ親ディレクトリの別サブディレクトリにある。

```
pnpm store path  ->  ~/.local/share/pnpm/store/v10
pnpm root -g     ->  ~/.local/share/pnpm/global/5/node_modules
```

親（`~/.local/share/pnpm`、macOS では `~/Library/pnpm`）ごと許可すると、**global 側に置かれる PATH 上の実行シムが書き込み可能になる**。依存パッケージの postinstall がそこにバイナリを植えれば、次回以降サンドボックスの外で実行される。pnpm を箱に入れる目的そのものが無効になるので、`store` まで含めたパスを指定する。

キャッシュの既定位置は OS で違う（macOS `~/Library/Caches/pnpm` / Linux `~/.cache/pnpm`）。両方入れてある。

自分の環境の実際の位置は `pnpm store path` で確認できる。上の設定に無ければ足す。

**その他の既知**

- `jest` — `watchman` が非互換。`jest --no-watchman` で回避
- `open` `osascript` — Apple Events が既定で塞がれる（`-600` エラー）

**`excludedCommands` は実行ファイル名で書く。**glob は使わない。

```json
"excludedCommands": ["git", "docker"]     ← 正しい
"excludedCommands": ["git *", "docker *"] ← 効かない
```

公式ドキュメントの散文側には `Add \`docker *\` to excludedCommands` という記述があるが、[設定スキーマ](https://json.schemastore.org/claude-code-settings.json)の定義は `Commands that should never run in the sandbox (e.g., ["git", "docker"])` で、**両者が食い違っている**。裸の名前ならどちらの解釈でも一致するので、そちらを採る。

間違った形式で書いても**エラーは出ない**。除外したつもりのコマンドが箱の中で動き続けるだけなので、設定後に実際に `gh` などを叩いて確認すること。

**除外の代償**: `excludedCommands` に入れたコマンドは**サンドボックスの保護を一切受けない**。`git` を外したことで、`credentials.files` による `~/.ssh` の読み取り拒否も git には適用されない（SSH 認証に必要なので、これは意図した動作）。

残る保護範囲は `npm` `pnpm` `python` などの**他人のコードを実行する経路**で、元々そこが本命の脅威モデルだった。

### 無効化

挙動が合わなければ `settings.json` の `sandbox.enabled` を `false` にするだけで元に戻る。プロジェクト単位で切りたい場合は、そのプロジェクトの `.claude/settings.local.json`（git 管理外）で上書きする。

**完全な隔離境界ではない。**既定では TLS を検査しないのでドメインフロンティングは防げず、広いドメイン許可は情報流出の経路になりうる。「うっかり」と「暴走」を減らす層であって、敵対者を止める壁ではない。

## 公式情報ウォッチ（Routine による自動運用）

Claude Code on the web の Routine が 2 本、このリポジトリを最新のベストプラクティスに追従させる:

| Routine | 実行 | 役割 |
| --- | --- | --- |
| `claude-docs-watch` | 毎朝 8:00 JST | 公式ドキュメント・ブログ・リリースの新着を検出し、要約・トリアージ。rules/skills/agents に影響する知見は PR で提案 |
| `claude-docs-deep-audit` | 毎週日曜 9:00 JST | リポジトリ全体を `knowledge/` と突き合わせて監査。陳腐化検出・スコアカード更新・修正 PR |

手順書は `claude/scheduled-tasks/claude-docs-watch/SKILL.md` と `claude/scheduled-tasks/claude-docs-deep-audit/SKILL.md`。実行結果は固定 URL の Artifact ダッシュボード（URL は `claude/scheduled-tasks/claude-docs-watch/state.json` の `dashboard_url`）に集約される。巡回結果・提案 PR の結末・監査スコアの全履歴は `claude/scheduled-tasks/claude-docs-watch/history.json` に追記専用で蓄積され、ダッシュボードは月ごとの折りたたみで全履歴を表示する。

運用ルール:

- ルーティンが main へ直接 push するのは帳簿（`state.json`・`history.json`・`freshness.json`）と `knowledge/` のみ。rules/skills/agents/CLAUDE.md の変更は必ず PR 経由
- 提案 PR を**マージせず close した場合、その提案は再提出されない**（リジェクト記憶）。理由を PR コメントに残しておくと次回以降の判断材料になる

## このリポジトリに入れていないもの

| 対象 | 理由 |
| --- | --- |
| `~/.claude/project-configs/` | staging 検証用アカウントの**平文パスワード**を含む。ローカル限定 |
| `~/.claude/skills/hallmark` | 外部 OSS。`.skill-lock.json` で hash 管理されており、更新時に上書きされる |
| `~/.claude/projects/<repo>/memory/`（auto memory） | 公式に machine-local と規定されており、そもそも同期できない。下記参照 |
| `projects/` `sessions/` `history.jsonl` `shell-snapshots/` 等 | Claude Code のランタイム生成物 |

### auto memory は同期されない

Claude は会話中に気づいたこと（ビルドコマンド、デバッグの勘所、好み）を auto memory に自動保存する（デフォルト有効）。これは `~/.claude/projects/<repo>/memory/` に置かれ、**公式に machine-local と明記されている** — 同じリポジトリで作業していても PC ごとに別の内容が貯まる。

このリポジトリの目的は「複数 PC で同じ設定」なので、ここは意識的に境界を引いてある。**恒久的に共有したい知見は auto memory ではなく git 管理下**（`claude/rules/`・`claude/CLAUDE.md`・`knowledge/`）**に書く**。この振り分けは `claude/CLAUDE.md` の「知見をどこに書くか」に表で書いてあり、Claude 自身がそれを読んで判断する。

auto memory 自体は無効化していない。リポジトリ固有・マシン固有の事実はむしろそこに置くのが正しく、切ると毎回学び直すことになる。
