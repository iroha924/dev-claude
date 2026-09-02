#!/usr/bin/env bash
# ~/.claude から本リポジトリの claude/ 配下へ symlink を張る。
# 新しい PC では clone 後にこれを 1 回叩けばよい。何度実行しても安全。
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$REPO/claude"
DST="$HOME/.claude"

mkdir -p "$DST/skills"

link() {
  local src="$1" dst="$2"
  if [ -L "$dst" ]; then
    rm "$dst"
  elif [ -e "$dst" ]; then
    local bak="$dst.bak-$(date +%Y%m%d%H%M%S)"
    mv "$dst" "$bak"
    echo "  退避 : ${dst#"$HOME"/} -> ${bak##*/}"
  fi
  ln -s "$src" "$dst"
  echo "  link : ${dst#"$HOME"/}"
}

echo "リンク先: $SRC"

for name in CLAUDE.md settings.json statusline.sh agents rules; do
  link "$SRC/$name" "$DST/$name"
done

# scheduled-tasks/ は張らない。週次ルーティンは GitHub Actions で走り、
# .github/actions/run-routine/action.yml が SKILL.md を .claude/skills/ へ写すので、
# ローカルの ~/.claude 側は経路に入らない。手元で流すときは SKILL.md を直接読ませる。

# skills はディレクトリ単位ではなくスキル個別に張る。
# ~/.claude/skills には Skills CLI（npx skills）で入れた外部スキルが同居するため、
# ディレクトリごと置き換えるとそれを巻き込んでしまう。
for d in "$SRC"/skills/*/; do
  link "${d%/}" "$DST/skills/$(basename "$d")"
done

# Codex 側。共通ルールの AGENTS.md と review エージェントだけを配る。
# config.toml は配らない — Codex 自身が marketplaces の last_updated などを
# 書き換えるので、symlink にすると git が常に汚れる。
CODEX_DST="$HOME/.codex"
if [ -d "$CODEX_DST" ]; then
  echo "リンク先: $REPO/AGENTS.md, $REPO/codex"
  link "$REPO/AGENTS.md" "$CODEX_DST/AGENTS.md"
  link "$REPO/codex/agents" "$CODEX_DST/agents"
else
  echo "  skip : ~/.codex が無いので Codex 分は張らない"
fi

# zellij の develop レイアウトと起動コマンド。
# zellij 本体は各 PC で `brew install zellij`（未導入ならスキップする）。
if command -v zellij >/dev/null 2>&1; then
  mkdir -p "$HOME/.config/zellij/layouts" "$HOME/.local/bin"
  mkdir -p "$HOME/.config/zellij/themes" "$HOME/.config/zellij/plugins"
  link "$REPO/zellij/config.kdl" "$HOME/.config/zellij/config.kdl"
  link "$REPO/zellij/develop.kdl" "$HOME/.config/zellij/layouts/develop.kdl"
  link "$REPO/zellij/themes/gruvbox-develop.kdl" "$HOME/.config/zellij/themes/gruvbox-develop.kdl"

  # zjstatus（上下バー）。組み込みの tab-bar / status-bar には配置指定が無く中央寄せできない。
  # wasm は 4MB あるのでリポジトリへは入れず、版を固定して取得し hash で検証する。
  ZJSTATUS_VERSION="v0.25.0"
  ZJSTATUS_SHA256="282ceab219e56e1908c9fac33907241fe6c3e1ef7d85faab3e5f438cef87b8fe"
  ZJSTATUS_WASM="$HOME/.config/zellij/plugins/zjstatus.wasm"
  if [ ! -f "$ZJSTATUS_WASM" ] || [ "$(shasum -a 256 "$ZJSTATUS_WASM" | cut -d" " -f1)" != "$ZJSTATUS_SHA256" ]; then
    echo "  取得 : zjstatus $ZJSTATUS_VERSION"
    curl -fsSL -o "$ZJSTATUS_WASM.tmp" \
      "https://github.com/dj95/zjstatus/releases/download/$ZJSTATUS_VERSION/zjstatus.wasm"
    if [ "$(shasum -a 256 "$ZJSTATUS_WASM.tmp" | cut -d" " -f1)" != "$ZJSTATUS_SHA256" ]; then
      rm -f "$ZJSTATUS_WASM.tmp"
      echo "  ERROR: zjstatus の hash が一致しない。取得を中止した" >&2
      exit 1
    fi
    mv "$ZJSTATUS_WASM.tmp" "$ZJSTATUS_WASM"
  fi
  link "$REPO/bin/develop" "$HOME/.local/bin/develop"
else
  echo "  skip : zellij が無いので develop レイアウトは張らない"
fi

chmod +x "$SRC/statusline.sh" "$REPO/bin/develop" 2>/dev/null || true

# リポジトリから消えたものを指す壊れた symlink を掃除する。
# git は ~/.claude を触らないので、リポジトリ側でファイルを消しても矢印だけが残る。
# リンク先が $REPO 配下のものだけを対象にする（hallmark など外部インストールの
# リンクを巻き込まないため）。
for l in "$DST"/* "$DST"/skills/*; do
  [ -L "$l" ] && [ ! -e "$l" ] || continue
  case "$(readlink "$l")" in
    "$REPO"/*) rm "$l"; echo "  削除 : ${l#"$HOME"/} (リンク先が存在しない)" ;;
  esac
done

echo "完了。Claude Code を再起動すると反映される。"
