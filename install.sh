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

for name in CLAUDE.md settings.json statusline.sh agents hooks rules; do
  link "$SRC/$name" "$DST/$name"
done

# scheduled-tasks/ は張らない。週次ルーティンは GitHub Actions で走り、
# .github/actions/run-routine/action.yml が SKILL.md を .claude/skills/ へ写すので、
# ローカルの ~/.claude 側は経路に入らない。手元で流すときは SKILL.md を直接読ませる。

# knowledge/ はリポジトリ直下（claude/ の外）。公式情報ウォッチが蓄積する
# ベストプラクティス集を、どの PC のセッションからも参照できるようにする。
link "$REPO/knowledge" "$DST/knowledge"

# skills はディレクトリ単位ではなくスキル個別に張る。
# ~/.claude/skills には外部インストールのスキル（hallmark -> ~/.agents/...）が
# 同居するため、ディレクトリごと置き換えるとそれを巻き込んでしまう。
for d in "$SRC"/skills/*/; do
  link "${d%/}" "$DST/skills/$(basename "$d")"
done

chmod +x "$SRC/statusline.sh" 2>/dev/null || true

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
