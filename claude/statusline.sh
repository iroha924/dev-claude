#!/usr/bin/env bash
input=$(cat)

five_h=$(echo "$input" | jq -r '.rate_limits.five_hour.used_percentage // empty')
seven_d=$(echo "$input" | jq -r '.rate_limits.seven_day.used_percentage // empty')
five_h_reset=$(echo "$input" | jq -r '.rate_limits.five_hour.resets_at // empty')
seven_d_reset=$(echo "$input" | jq -r '.rate_limits.seven_day.resets_at // empty')
ctx_pct=$(echo "$input" | jq -r '.context_window.used_percentage // empty')

# Gruvbox Dark の 20 段階グラデーション（5% 刻み）
# アンカー: aqua → green → yellow → orange → purple → red
R=(142 150 159 167 176 184 197 210 224 237 250 251 252 252 253 254 232 211 231 251)
G=(192 191 190 189 188 187 187 188 188 189 189 177 165 152 140 128 131 134 104  73)
B=(124 107  90  72  55  38  40  42  43  45  47  43  38  34  29  25  90 155 104  52)

# 点字による濃度表現 — 9 段階、0〜8 ドット
BRAILLE=('⠀' '⠁' '⠃' '⠇' '⠏' '⠟' '⠿' '⡿' '⣿')

format() {
  local pct=$1 label=$2
  local reset='\033[0m' bold='\033[1m'
  local label_color='\033[38;2;168;153;132m'  # gruvbox fg4 — 暖色系のニュートラルグレー
  local used
  used=$(printf '%.0f' "$pct")
  # 負値だと添字が負になり、bash が配列を末尾から引いて色が壊れる
  [ "$used" -lt 0 ] && used=0

  local idx=$((used / 5))
  [ "$idx" -gt 19 ] && idx=19

  local level=$(( (used * 8 + 50) / 100 ))  # 四捨五入
  [ "$level" -gt 8 ] && level=8

  local color
  color=$(printf '\033[38;2;%d;%d;%dm' "${R[$idx]}" "${G[$idx]}" "${B[$idx]}")

  printf '%b%s %b%s %b%2d%%%b' "$label_color" "$label" "$color" "${BRAILLE[$level]}" "$bold" "$used" "$reset"
}

format_bar() {
  local pct=$1
  local reset='\033[0m' bold='\033[1m'
  local label_color='\033[38;2;168;153;132m'
  local frame_color='\033[38;2;124;111;100m'
  local empty_color='\033[38;2;80;73;69m'
  local used
  used=$(printf '%.0f' "$pct")
  [ "$used" -gt 100 ] && used=100
  [ "$used" -lt 0 ] && used=0

  local color='\033[38;2;203;166;247m'

  local PARTIAL=('' '▏' '▎' '▍' '▌' '▋' '▊' '▉')
  local total=$(( used * 64 / 100 ))
  [ "$total" -gt 64 ] && total=64
  local full=$(( total / 8 ))
  local partial=$(( total % 8 ))

  local bar=""
  local i empty_count
  for ((i=0; i<full; i++)); do bar+="█"; done
  if [ "$partial" -gt 0 ] && [ "$full" -lt 8 ]; then
    bar+="${PARTIAL[$partial]}"
    empty_count=$(( 8 - full - 1 ))
  else
    empty_count=$(( 8 - full ))
  fi
  local empties=""
  for ((i=0; i<empty_count; i++)); do empties+="░"; done

  printf '%bctx %b▕%b%s%b%s%b▏%b %b%d%%%b' \
    "$label_color" \
    "$frame_color" \
    "$color" "$bar" \
    "$empty_color" "$empties" \
    "$frame_color" "$reset" \
    "$bold" "$used" "$reset"
}

build_line() {
  local pct=$1 epoch=$2 label=$3
  local label_color='\033[38;2;168;153;132m' sep_color='\033[38;2;124;111;100m' reset='\033[0m'
  local left="" right=""
  if [ -n "$pct" ]; then
    left="$(format "$pct" "$label")"
  elif [ -n "$epoch" ]; then
    left=$(printf '%b%s%b' "$label_color" "$label" "$reset")
  fi
  if [ -n "$epoch" ]; then
    # date -r は BSD/macOS、-d @epoch は GNU/Linux。両対応
    local ts
    ts=$(date -r "$epoch" '+%m/%d %H:%M' 2>/dev/null) || ts=$(date -d "@$epoch" '+%m/%d %H:%M')
    right=$(printf '%b│%b ↻ %s' "$sep_color" "$reset" "$ts")
  fi
  if [ -n "$left" ] && [ -n "$right" ]; then
    printf '%b %b' "$left" "$right"
  else
    printf '%b' "$left$right"
  fi
}

line1=""
line2=""
line3=""
{ [ -n "$five_h" ] || [ -n "$five_h_reset" ]; } && line1="$(build_line "$five_h" "$five_h_reset" '5h')"
{ [ -n "$seven_d" ] || [ -n "$seven_d_reset" ]; } && line2="$(build_line "$seven_d" "$seven_d_reset" '7d')"
[ -n "$ctx_pct" ] && line3="$(format_bar "$ctx_pct")"

# git 行。ブランチ・作業ツリーの状態・上流との差・変更行数を 1 行にまとめる
# 値のないセルは丸ごと省く（build_line と同じ思想）
build_git() {
  local reset='\033[0m' bold='\033[1m'
  local c_label='\033[38;2;168;153;132m'   # fg4
  local c_sep='\033[38;2;124;111;100m'
  local c_branch='\033[38;2;142;192;124m'  # aqua
  local c_staged='\033[38;2;184;187;38m'   # green
  local c_dirty='\033[38;2;250;189;47m'    # yellow
  local c_untrack='\033[38;2;146;131;116m' # gray
  local c_ahead='\033[38;2;142;192;124m'   # aqua
  local c_behind='\033[38;2;254;128;25m'   # orange
  local c_add='\033[38;2;184;187;38m'
  local c_del='\033[38;2;251;73;52m'       # red
  local c_wt='\033[38;2;131;165;152m'      # blue

  local porcelain
  porcelain=$(git status --porcelain=v1 --branch 2>/dev/null) || return

  local branch staged=0 dirty=0 untracked=0 ahead=0 behind=0
  branch=$(git branch --show-current 2>/dev/null)
  [ -z "$branch" ] && branch=$(git rev-parse --short HEAD 2>/dev/null)
  [ -z "$branch" ] && return

  local head_line
  head_line=$(printf '%s\n' "$porcelain" | head -1)
  [[ "$head_line" == *"ahead "* ]] && ahead=$(sed -E 's/.*ahead ([0-9]+).*/\1/' <<<"$head_line")
  [[ "$head_line" == *"behind "* ]] && behind=$(sed -E 's/.*behind ([0-9]+).*/\1/' <<<"$head_line")

  local l
  while IFS= read -r l; do
    case "$l" in
      '##'*) ;;
      '??'*) untracked=$((untracked + 1)) ;;
      *)
        [[ "${l:0:1}" != ' ' ]] && staged=$((staged + 1))
        [[ "${l:1:1}" != ' ' ]] && dirty=$((dirty + 1))
        ;;
    esac
  done <<<"$porcelain"

  local shortstat added=0 deleted=0
  shortstat=$(git diff --shortstat HEAD 2>/dev/null)
  [[ "$shortstat" == *insertion* ]] && added=$(sed -E 's/.*[^0-9]([0-9]+) insertion.*/\1/' <<<"$shortstat")
  [[ "$shortstat" == *deletion* ]] && deleted=$(sed -E 's/.*[^0-9]([0-9]+) deletion.*/\1/' <<<"$shortstat")

  # linked worktree なら git-dir が <repo>/.git/worktrees/<名前> を指す。メインでは一致しない
  local gitdir wt=""
  gitdir=$(git rev-parse --absolute-git-dir 2>/dev/null)
  case "$gitdir" in
    */worktrees/*) wt="${gitdir##*/}" ;;
  esac

  local out
  out=$(printf '%bgit %b' "$c_label" "$reset")
  [ -n "$wt" ] && out+=$(printf '%bwt %b' "$c_wt" "$reset")
  out+=$(printf '%b%s%b' "$c_branch" "$branch" "$reset")

  local work=""
  [ "$staged" -gt 0 ] && work+=$(printf '%bstg %b%d%b  ' "$c_staged" "$bold" "$staged" "$reset")
  [ "$dirty" -gt 0 ] && work+=$(printf '%bmod %b%d%b  ' "$c_dirty" "$bold" "$dirty" "$reset")
  [ "$untracked" -gt 0 ] && work+=$(printf '%bnew %b%d%b  ' "$c_untrack" "$bold" "$untracked" "$reset")
  [ -n "$work" ] && out+=$(printf ' %b│%b %s' "$c_sep" "$reset" "${work%  }")

  local sync=""
  [ "$ahead" -gt 0 ] && sync+=$(printf '%b↑ %b%d%b  ' "$c_ahead" "$bold" "$ahead" "$reset")
  [ "$behind" -gt 0 ] && sync+=$(printf '%b↓ %b%d%b  ' "$c_behind" "$bold" "$behind" "$reset")
  [ -n "$sync" ] && out+=$(printf ' %b│%b %s' "$c_sep" "$reset" "${sync%  }")

  local diffstat=""
  [ "$added" -gt 0 ] && diffstat+=$(printf '%b+%d%b ' "$c_add" "$added" "$reset")
  [ "$deleted" -gt 0 ] && diffstat+=$(printf '%b-%d%b ' "$c_del" "$deleted" "$reset")
  [ -n "$diffstat" ] && out+=$(printf ' %b│%b %s' "$c_sep" "$reset" "${diffstat% }")

  printf '%b' "$out"
}

# Claude Code が渡す作業ディレクトリで git を評価する（cwd は保証されない）
cwd=$(echo "$input" | jq -r '.workspace.current_dir // empty')
[ -n "$cwd" ] && cd "$cwd" 2>/dev/null
line0=$(build_git)

lines=()
[ -n "$line0" ] && lines+=("$line0")
[ -n "$line3" ] && lines+=("$line3")
[ -n "$line1" ] && lines+=("$line1")
[ -n "$line2" ] && lines+=("$line2")

out=""
for i in "${!lines[@]}"; do
  if [ "$i" -eq 0 ]; then
    out="${lines[$i]}"
  else
    out="$out\n${lines[$i]}"
  fi
done
printf '%b' "$out"
