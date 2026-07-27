---
name: project-overview
description: いま居る git repo のキャッチアップ資料(タブ切り替え式 overview HTML)を、現在のコードベースから再生成する。実装後や他人の変更を pull した後、資料が古くなったときに /project-overview で実行する。個人用のオンデマンド再生成(差分追跡 UI は持たない)。特定プロジェクトに依存しない。
disable-model-invocation: true
context: fork
background: false
agent: general-purpose
effort: high
allowed-tools: Bash(git *) Bash(date *) Read Glob Grep Write Edit Agent
---

# Project Overview 再生成 (オンデマンド再生成方針)

いま居る git repo の直下にある「キャッチアップ資料 HTML」(タブ切り替え式)を、現在のコードに合わせて作り直す**汎用** skill。対象 repo は起動時の作業ディレクトリで決まり、特定プロジェクトに依存しない。変更履歴 UI は持たない — 履歴の源は `git log`。

## 実行モデル（重要 — この skill は fork 実行）

`context: fork` で**独立したサブエージェント**(`agent: general-purpose`)として走る。

- **会話履歴は引き継がれない。** この手順書と対象 repo だけで自己完結する。外部の文脈に依存した記述をしない。
- 調査中のツール出力(git log・大量の Read)は**メイン会話に出ない**。最終的な「更新内容の要約」だけが親に返る → メイン文脈を汚さないのが fork を使う理由。
- `general-purpose` なので、対象 repo に `CLAUDE.md` があればロードされる。

## 方針の前提

- この資料は**個人用**のキャッチアップ。共有したくない場合は対象 repo で gitignore する(`.git/info/exclude` か `.gitignore`)。
- 陳腐化を差分検知しようとしない。「古そうなら作り直す」だけ。
- 裏付け強度バッジを維持: `事実`(コード/doc で直接確認) / `推測`(断片からの合成・未確認) / `要注意`(誤解しやすい・文書間の食い違い)。確証のないものを事実として書かない。

## 手順

### 0. 対象 HTML を特定
1. repo ルートを確定: `git rev-parse --show-toplevel`。
2. 対象ファイル = ルート直下の `overview.html`。無ければルート直下で唯一の `*-overview.html`(例: `onetag-overview.html`)。
   - 見つからない → 「初回生成」(下記)へ。
   - `*-overview.html` が複数あって曖昧 → その旨を報告して**停止**(勝手に選ばない)。

### 1. 陳腐化の規模を把握（既存 HTML がある時）
1. HTML の hero にある「基準コミット: `<SHA>`」を読む(前回生成時点)。
2. `git rev-parse --short HEAD` で現在の HEAD を取得。
3. `git log <前回SHA>..HEAD --oneline` で前回からの変更を把握(資料に関係する領域に絞る)。
   - 差分が無い／資料に無関係な変更だけなら、「更新不要」と報告して**終了**。
   - hero に SHA が無い／`git cat-file -e <前回SHA>` が失敗する(rebase・force-push で履歴から消えた)場合は、差分ベースを諦め**全面的に作り直す**(fork は人に聞けないので勝手に止まらない)。

### 2. 最新情報を調査
repo の構成を掴んでから、変更のあった領域を **fork 内で直接**調査する(Read / Grep / Glob)。

- 構成の掴み方: ルートの `package.json` / `README`、monorepo なら `apps/*` `packages/*`、単一パッケージなら `src/`、ドキュメントは `docs/` `.claude/docs/`。
- diff が触れた領域を重点に、実装・設定・doc を読んで「何がどう変わったか」を確定する。
- 各主張は「事実はファイルパス付き、確証がなければ推測と明記、構造化」を守る。
- 差分が**多領域かつ大規模**なときに限り、`general-purpose` サブエージェントを並列 spawn して分担してよい。通常は直接調査で十分 — 無駄な多段委譲はしない(KISS)。

### 3. HTML を再生成
- 既存 HTML の**タブ構成・CSS・スタイル・Mermaid の使い方・バッジ運用を維持**し、内容だけ最新化する(ゼロから作り直さない)。
- 調査で判明した誤り・陳腐化を修正。ジュニアにも分かるよう専門用語は初出で補足し、用語集タブも更新。
- Mermaid はタブ切り替え時に遅延レンダリングされる実装を維持。

### 4. メタ情報を更新
- hero の「生成日 / 基準コミット」を今回値に更新。
  - 日付: `date +%Y-%m-%d`
  - SHA: `git rev-parse --short HEAD`

### 5. 仕上げ
- 更新した主な箇所・更新後の基準コミット・生成日を親に**簡潔に報告**する(fork の戻り値はこの要約のみ)。ブラウザ確認は親側で `open <対象HTML>` を案内する。

## 初回生成（対象 HTML が無い時）
既存が無ければ、同じ規約で 1 枚の**自己完結 HTML** を新規作成する:
- 単一 HTML ファイル(CSS / JS 埋め込み)、上部にタブ切り替え、hero に「生成日 / 基準コミット(現在の HEAD short SHA)」。
- タブ構成は repo の実態から決める(例: 概要 / アーキテクチャ / 主要コンポーネント / 重要フロー / 用語集)。過不足なく。
- `事実` / `推測` / `要注意` バッジを使う。Mermaid で図を描き、タブ切り替え時に遅延レンダリング。
- ファイル名は `overview.html`(repo ルート直下)。作成後、共有不要なら gitignore を促す。

## やらないこと
- 変更履歴 UI の実装 / diff → 資料箇所 の逐次差分追跡(git log が履歴の源。二重管理しない)。
- 特定プロジェクト固有パスのハードコード(対象 repo から動的に構成を掴む)。
- 専用サブエージェント定義(`.claude/agents/`)。fork で隔離目的は達成済み。YAGNI。
