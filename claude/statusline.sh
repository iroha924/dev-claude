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

lines=()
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
