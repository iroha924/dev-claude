#!/usr/bin/env python3
"""Claude Code の status line。stdin の JSON を読んで最大 4 行を返す。

行の順序は git / モデル・effort・ctx / 5h / 7d。値の無い行は丸ごと省く。

bash の実装から移した。jq を 5 回起動していた分がそのまま消えるので、
インタプリタ起動が重くなっても全体では速い（実測: 72ms -> 下記 verify で確認）。
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime

RESET = "\033[0m"
BOLD = "\033[1m"

# gruvbox fg4 — 暖色系のニュートラルグレー
C_LABEL = "\033[38;2;168;153;132m"
C_SEP = "\033[38;2;124;111;100m"

# Gruvbox Dark の 20 段階グラデーション（5% 刻み）
# アンカー: aqua -> green -> yellow -> orange -> purple -> red
R = (142, 150, 159, 167, 176, 184, 197, 210, 224, 237, 250, 251, 252, 252, 253, 254, 232, 211, 231, 251)
G = (192, 191, 190, 189, 188, 187, 187, 188, 188, 189, 189, 177, 165, 152, 140, 128, 131, 134, 104, 73)
B = (124, 107, 90, 72, 55, 38, 40, 42, 43, 45, 47, 43, 38, 34, 29, 25, 90, 155, 104, 52)

# 点字による濃度表現 — 9 段階、0〜8 ドット
BRAILLE = ("⠀", "⠁", "⠃", "⠇", "⠏", "⠟", "⠿", "⡿", "⣿")
PARTIAL = ("", "▏", "▎", "▍", "▌", "▋", "▊", "▉")


def to_pct(value) -> int | None:
    """C の printf '%.0f' と同じ丸め（round-half-to-even）に揃える。"""
    if value is None or value == "":
        return None
    try:
        return round(float(value))
    except (TypeError, ValueError):
        return None


def git(args: list[str], cwd: str | None) -> str:
    try:
        r = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=3
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def format_pct(pct: int, label: str) -> str:
    # 負値だと添字が負になり、末尾から引いて色が壊れる
    used = max(pct, 0)
    idx = min(used // 5, 19)
    level = min((used * 8 + 50) // 100, 8)  # 四捨五入
    color = f"\033[38;2;{R[idx]};{G[idx]};{B[idx]}m"
    return f"{C_LABEL}{label} {color}{BRAILLE[level]} {BOLD}{used:2d}%{RESET}"


def format_bar(pct: int) -> str:
    used = min(max(pct, 0), 100)
    color = "\033[38;2;203;166;247m"
    empty_color = "\033[38;2;80;73;69m"

    total = min(used * 64 // 100, 64)
    full, partial = divmod(total, 8)

    bar = "█" * full
    if partial > 0 and full < 8:
        bar += PARTIAL[partial]
        empty_count = 8 - full - 1
    else:
        empty_count = 8 - full
    empties = "░" * empty_count

    return (
        f"{C_LABEL}ctx {C_SEP}▕{color}{bar}{empty_color}{empties}{C_SEP}▏{RESET} "
        f"{BOLD}{used}%{RESET}"
    )


def build_line(pct: int | None, epoch, label: str) -> str:
    left = ""
    if pct is not None:
        left = format_pct(pct, label)
    elif epoch:
        left = f"{C_LABEL}{label}{RESET}"

    right = ""
    if epoch:
        try:
            ts = datetime.fromtimestamp(int(epoch)).strftime("%m/%d %H:%M")
        except (TypeError, ValueError, OSError, OverflowError):
            ts = ""
        if ts:
            right = f"{C_SEP}│{RESET} ↻ {ts}"

    if left and right:
        return f"{left} {right}"
    return left + right


def build_git(cwd: str | None) -> str:
    """ブランチ・作業ツリーの状態・上流との差・変更行数を 1 行にまとめる。

    値のないセルは丸ごと省く（build_line と同じ思想）。
    """
    c_branch = "\033[38;2;142;192;124m"   # aqua
    c_staged = "\033[38;2;184;187;38m"    # green
    c_dirty = "\033[38;2;250;189;47m"     # yellow
    c_untrack = "\033[38;2;146;131;116m"  # gray
    c_ahead = "\033[38;2;142;192;124m"    # aqua
    c_behind = "\033[38;2;254;128;25m"    # orange
    c_add = "\033[38;2;184;187;38m"
    c_del = "\033[38;2;251;73;52m"        # red
    c_wt = "\033[38;2;131;165;152m"       # blue

    porcelain = git(["status", "--porcelain=v1", "--branch"], cwd)
    if not porcelain:
        return ""

    branch = git(["branch", "--show-current"], cwd) or git(["rev-parse", "--short", "HEAD"], cwd)
    if not branch:
        return ""

    lines = porcelain.splitlines()
    head_line = lines[0] if lines else ""
    ahead = behind = 0
    for key in ("ahead ", "behind "):
        if key in head_line:
            tail = head_line.split(key, 1)[1]
            num = ""
            for ch in tail:
                if not ch.isdigit():
                    break
                num += ch
            if num:
                if key == "ahead ":
                    ahead = int(num)
                else:
                    behind = int(num)

    staged = dirty = untracked = 0
    for line in lines:
        if line.startswith("##"):
            continue
        if line.startswith("??"):
            untracked += 1
            continue
        if len(line) >= 1 and line[0] != " ":
            staged += 1
        if len(line) >= 2 and line[1] != " ":
            dirty += 1

    added = deleted = 0
    for part in git(["diff", "--shortstat", "HEAD"], cwd).split(","):
        part = part.strip()
        if "insertion" in part:
            added = int(part.split()[0])
        elif "deletion" in part:
            deleted = int(part.split()[0])

    # linked worktree なら git-dir が <repo>/.git/worktrees/<名前> を指す。メインでは一致しない
    gitdir = git(["rev-parse", "--absolute-git-dir"], cwd)
    wt = gitdir.rsplit("/", 1)[-1] if "/worktrees/" in gitdir else ""

    out = f"{C_LABEL}git {RESET}"
    if wt:
        out += f"{c_wt}wt {RESET}"
    out += f"{c_branch}{branch}{RESET}"

    def cell(parts: list[str], sep: str) -> str:
        return f" {C_SEP}│{RESET} {sep.join(parts)}" if parts else ""

    work = []
    if staged:
        work.append(f"{c_staged}stg {BOLD}{staged}{RESET}")
    if dirty:
        work.append(f"{c_dirty}mod {BOLD}{dirty}{RESET}")
    if untracked:
        work.append(f"{c_untrack}new {BOLD}{untracked}{RESET}")
    out += cell(work, "  ")

    sync = []
    if ahead:
        sync.append(f"{c_ahead}↑ {BOLD}{ahead}{RESET}")
    if behind:
        sync.append(f"{c_behind}↓ {BOLD}{behind}{RESET}")
    out += cell(sync, "  ")

    diffstat = []
    if added:
        diffstat.append(f"{c_add}+{added}{RESET}")
    if deleted:
        diffstat.append(f"{c_del}-{deleted}{RESET}")
    out += cell(diffstat, " ")

    return out


def main() -> None:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return

    limits = data.get("rate_limits") or {}
    five = limits.get("five_hour") or {}
    seven = limits.get("seven_day") or {}
    ctx = to_pct((data.get("context_window") or {}).get("used_percentage"))
    model = data.get("model") or {}
    name = model.get("display_name") or model.get("id")
    effort = (data.get("effort") or {}).get("level")
    session = ["".join(c for c in value if c.isprintable()) for value in (name, effort)
               if isinstance(value, str) and value]
    if ctx is not None:
        session.append(format_bar(ctx))

    # Claude Code が渡す作業ディレクトリで git を評価する（cwd は保証されない）
    cwd = (data.get("workspace") or {}).get("current_dir") or None

    rows = [
        build_git(cwd),
        "  ".join(session),
        build_line(to_pct(five.get("used_percentage")), five.get("resets_at"), "5h"),
        build_line(to_pct(seven.get("used_percentage")), seven.get("resets_at"), "7d"),
    ]
    sys.stdout.write("\n".join(r for r in rows if r))


if __name__ == "__main__":
    main()
