#!/usr/bin/env python3
"""ルールを削った結果、壊していないことを確認する。

削減で最も起きやすい事故は「他のファイルが節名で参照している見出しを消す」こと。
参照は grep で解決しているので、消した瞬間に無言で切れる。ここを機械的に潰す。

usage:
  verify.py --base REF          # REF と現在を比較して検証
  verify.py --base REF --json
"""
from __future__ import annotations

import argparse
import glob as globmod
import json
import os
import re
import subprocess
import sys

CJK = re.compile(r"[　-〿぀-ゟ゠-ヿ一-鿿＀-￯]")
HEADING = re.compile(r"^#{2,6} (.+?)\s*$", re.M)


def tokens(text: str) -> int:
    cjk = len(CJK.findall(text))
    return round(cjk * 1.0 + (len(text) - cjk) / 3.7)


def sh(*args: str) -> str:
    r = subprocess.run(args, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def find_rules_dir(explicit: str | None) -> str | None:
    if explicit:
        return explicit if os.path.isdir(explicit) else None
    for d in (".claude/rules", "claude/rules"):
        if os.path.isdir(d):
            return d
    return None


def collect_section_refs(rules_dir: str) -> set[tuple[str, str]]:
    """他のファイルが「rules/x.md の {節名}」の形で参照している節を集める。

    参照元の場所は仮定しない。リポジトリ全体を対象に、ルールファイル名の直後に
    続く語句を節名の候補として拾う。ノイズは混じるが、拾い漏らすより安全側。
    """
    refs: set[tuple[str, str]] = set()
    base = os.path.basename(rules_dir.rstrip("/"))
    for path in sh("git", "ls-files").split("\n"):
        if not path or not path.endswith((".md", ".yaml", ".yml", ".json")):
            continue
        if path.startswith(rules_dir):
            continue  # ルール同士の相互参照は別枠（削る側も同じ PR で直せる）
        try:
            text = open(path, encoding="utf-8").read()
        except (OSError, UnicodeDecodeError):
            continue
        for m in re.finditer(rf"{re.escape(base)}/([\w.-]+\.md)`?\s*([^\n|)\]]*)", text):
            name, rest = m.group(1), m.group(2).strip()
            rest = rest.strip("`」』\"' 　")
            if rest and 2 <= len(rest) <= 60 and not rest.startswith(("-", "—", "を", "は", "の")):
                refs.add((name, rest))
    return refs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="比較元の git ref")
    ap.add_argument("--dir")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    rules_dir = find_rules_dir(args.dir)
    if not rules_dir:
        print("ルールディレクトリが見つからない", file=sys.stderr)
        return 1

    refs = collect_section_refs(rules_dir)
    problems, rows = [], []
    tb = ta = lb = la = 0

    # ref が解決しないまま進むと、before が全て空になり「削除なし」と読めてしまう
    if subprocess.run(["git", "rev-parse", "--verify", "--end-of-options",
                       f"{args.base}^{{commit}}"], capture_output=True).returncode != 0:
        print(f"--base が解決しない: {args.base}", file=sys.stderr)
        return 1

    names = sorted(set(
        [os.path.basename(p) for p in globmod.glob(f"{rules_dir}/*.md")]
        + [n for n in sh("git", "ls-tree", "--name-only", "--end-of-options",
                         f"{args.base}:{rules_dir}").split() if n.endswith(".md")]
    ))

    for name in names:
        path = f"{rules_dir}/{name}"
        before = sh("git", "show", "--end-of-options", f"{args.base}:{path}")
        after = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        if not before and not after:
            continue

        t_b, t_a = tokens(before), tokens(after)
        l_b = len(before.split("\n")) if before else 0
        l_a = len(after.split("\n")) if after else 0
        tb += t_b; ta += t_a; lb += l_b; la += l_a

        if before and not after:
            for rname, sec in refs:
                if rname == name:
                    problems.append(f"{name}: 削除したが参照が残っている -> 「{sec}」")
            rows.append((name, l_b, 0, t_b, 0, "削除"))
            continue

        lost = set(HEADING.findall(before)) - set(HEADING.findall(after))
        for sec in lost:
            if (name, sec) in refs:
                problems.append(f"{name}: 参照されている節を削除 -> 「{sec}」")

        if after.count("\n```") % 2 != 0:
            problems.append(f"{name}: コードフェンスが閉じていない")

        m = re.match(r"^---\n(.*?)\n---\n", after, re.S)
        if m:
            try:
                import yaml
                yaml.safe_load(m.group(1))
            except ImportError:
                pass
            except Exception as e:
                problems.append(f"{name}: frontmatter が YAML として不正 "
                                f"-> paths が無効化され常時ロードに落ちる ({str(e)[:40]})")

        if t_b != t_a:
            rows.append((name, l_b, l_a, t_b, t_a, f"-{len(lost)} 節" if lost else ""))

    if args.json:
        print(json.dumps({"problems": problems, "rows": rows,
                          "total": {"lines_before": lb, "lines_after": la,
                                    "tokens_before": tb, "tokens_after": ta}},
                         ensure_ascii=False, indent=2))
        return 1 if problems else 0

    if rows:
        print(f"{'file':<30}{'行 b':>7}{'行 a':>7}{'tok b':>9}{'tok a':>9}  備考")
        for n, l_b, l_a, t_b, t_a, note in sorted(rows, key=lambda r: r[3] - r[4], reverse=True):
            print(f"{n:<30}{l_b:>7,}{l_a:>7,}{t_b:>9,}{t_a:>9,}  {note}")
    print(f"\n合計: {lb:,} 行 {tb:,} tok -> {la:,} 行 {ta:,} tok "
          f"({ta - tb:+,} tok, {(ta - tb) / tb * 100:+.1f}%)" if tb else "")
    print(f"節名で参照されている箇所: {len(refs)} 件")

    if problems:
        print(f"\n問題 {len(problems)} 件")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("\n検証 OK: 参照されている節の削除なし / コードフェンス対応 / frontmatter 有効")
    return 0


if __name__ == "__main__":
    sys.exit(main())
