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

for name in CLAUDE.md REFERENCE.md settings.json statusline.sh agents rules hooks scheduled-tasks; do
  link "$SRC/$name" "$DST/$name"
done

# knowledge/ はリポジトリ直下（claude/ の外）。公式情報ウォッチが蓄積する
# ベストプラクティス集を、どの PC のセッションからも参照できるようにする。
link "$REPO/knowledge" "$DST/knowledge"

# skills はディレクトリ単位ではなくスキル個別に張る。
# ~/.claude/skills には外部インストールのスキル（hallmark -> ~/.agents/...）が
# 同居するため、ディレクトリごと置き換えるとそれを巻き込んでしまう。
for d in "$SRC"/skills/*/; do
  link "${d%/}" "$DST/skills/$(basename "$d")"
done

chmod +x "$SRC/statusline.sh" "$SRC"/hooks/*.sh 2>/dev/null || true

echo "完了。Claude Code を再起動すると反映される。"
