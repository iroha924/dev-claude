#!/usr/bin/env python3
"""下書きが外形上の契約を破っていないかだけを見る。**文章の質は測らない。**

AI 臭さの機械判定は、このリポジトリの実データで判別力が無いと確認済みである
（定型句辞書は Claude 作 58,780 字と人間編集 5,558 字の両方で 0 件、
文長の変動係数は 0.596 対 0.563・0.605 で分離しない）。だからここには
文体統計も禁止語辞書も置かない。質は SKILL.md の rubric とレビューが担う。

  python3 check_draft_constraints.py <draft> [--template <path>] [--max-chars <n>]

終了コード 1 は、見出しの欠落と字数超過だけに割り当てる。未記入マーカーと
逐語的重複は意図的なことがあるので、警告として出して終了コードを変えない。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")

# 有限の固定リストにする。山括弧や HTML コメントを「プレースホルダーらしきもの」として
# 拾い始めると、塞ぐ面に終端が無くなり、本文中の正当な表記を誤検出する。
PLACEHOLDERS = ("TODO", "TBD", "FIXME", "XXX")


def headings(text: str) -> list[str]:
    return [m.group(2) for line in text.splitlines() if (m := HEADING.match(line))]


def body_paragraphs(text: str) -> list[str]:
    """見出しと表を除いた段落。重複比較の対象をここに限る。"""
    out = []
    for block in re.split(r"\n\s*\n", text):
        lines = [ln for ln in block.strip().splitlines() if ln.strip()]
        kept = [ln for ln in lines if not HEADING.match(ln) and not ln.lstrip().startswith("|")]
        if kept:
            out.append("\n".join(kept).strip())
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("draft", type=Path)
    ap.add_argument("--template", type=Path, help="この見出しが下書きに揃っているかを見る")
    ap.add_argument("--max-chars", type=int, help="ユーザーが明示した上限のときだけ渡す")
    args = ap.parse_args()

    if not args.draft.is_file():
        print(f"下書きが無い: {args.draft}", file=sys.stderr)
        return 2
    draft = args.draft.read_text(encoding="utf-8")

    failures: list[str] = []
    warnings: list[str] = []

    if args.template:
        if not args.template.is_file():
            print(f"テンプレートが無い: {args.template}", file=sys.stderr)
            return 2
        want = headings(args.template.read_text(encoding="utf-8"))
        have = set(headings(draft))
        missing = [h for h in want if h not in have]
        if missing:
            failures.append("テンプレートの見出しが欠けている: " + " / ".join(missing))

    n_chars = len(draft)
    if args.max_chars is not None and n_chars > args.max_chars:
        failures.append(f"字数超過: {n_chars} 字 > 上限 {args.max_chars} 字")

    for marker in PLACEHOLDERS:
        for i, line in enumerate(draft.splitlines(), 1):
            if marker in line:
                warnings.append(f"{i} 行目に未記入マーカー {marker}: {line.strip()[:60]}")

    seen: dict[str, int] = {}
    for para in body_paragraphs(draft):
        seen[para] = seen.get(para, 0) + 1
    for para, n in seen.items():
        if n > 1:
            warnings.append(f"同じ段落が {n} 回: {para.splitlines()[0][:60]}")

    print(f"{args.draft}: {n_chars} 字 / 見出し {len(headings(draft))} 個")
    for w in warnings:
        print(f"  warning: {w}")
    for f in failures:
        print(f"  FAIL: {f}")
    if not failures and not warnings:
        print("  外形上の契約は満たしている（質はこのスクリプトでは測らない）")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
