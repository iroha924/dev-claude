#!/usr/bin/env python3
"""Claude と Codex の公式アップデートを、日付付きのソースから前回の記録以降の分だけ集める。

  fetch_updates.py check [--days N] [--state PATH] > result.json
  fetch_updates.py commit result.json [--state PATH]

check は記録を書き換えない。commit は check が見た最新の値だけを書く。check と commit の間に出た項目を
見たことにしないためで、取得に失敗したソースの記録は進めない。記録が無いソースは直近 N 日（既定 7）を見る。
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

STATE = Path.home() / ".claude" / "deep-latest-seen.json"
SOURCES = [
    ("claude-code", "atom", "https://raw.githubusercontent.com/anthropics/claude-code/main/feed.xml"),
    ("claude-platform", "rss", "https://platform.claude.com/docs/en/release-notes/feed.xml"),
    ("claude-code-docs", "sitemap", "https://code.claude.com/docs/sitemap.xml"),
    ("codex", "rss", "https://learn.chatgpt.com/docs/changelog/rss.xml"),
    ("openai-news", "rss", "https://openai.com/news/rss.xml"),
]
ATOM = "{http://www.w3.org/2005/Atom}"
SITEMAP = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
# sitemap は更新されたページが多い回がある。入口として見るだけなので件数を絞る。
MAX_PAGES = 50


def parse_time(text: str) -> datetime:
    text = text.strip()
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        value = parsedate_to_datetime(text)
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def fetch(url: str) -> ET.Element:
    request = urllib.request.Request(url, headers={"User-Agent": "deep-latest"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return ET.fromstring(response.read())


def items(kind: str, root: ET.Element) -> list[dict]:
    out = []
    if kind == "atom":
        for entry in root.iter(f"{ATOM}entry"):
            link = entry.find(f"{ATOM}link")
            out.append({
                "title": (entry.findtext(f"{ATOM}title") or "").strip(),
                "date": entry.findtext(f"{ATOM}updated") or "",
                "link": link.get("href", "") if link is not None else "",
            })
    elif kind == "rss":
        for item in root.iter("item"):
            out.append({
                "title": (item.findtext("title") or "").strip(),
                "date": item.findtext("pubDate") or "",
                "link": (item.findtext("link") or "").strip(),
            })
    else:
        # 翻訳のページも同じ日時で並ぶので、英語のページだけを見る。
        for url in root.iter(f"{SITEMAP}url"):
            if "/docs/en/" not in (url.findtext(f"{SITEMAP}loc") or ""):
                continue
            out.append({
                "title": (url.findtext(f"{SITEMAP}loc") or "").strip(),
                "date": url.findtext(f"{SITEMAP}lastmod") or "",
                "link": (url.findtext(f"{SITEMAP}loc") or "").strip(),
            })
    return [i for i in out if i["date"]]


def check(days: int, state_path: Path) -> dict:
    try:
        state = json.loads(state_path.read_text())
    except (OSError, json.JSONDecodeError):
        state = {}
    fallback = datetime.now(timezone.utc) - timedelta(days=days)
    result = {"checked_at": datetime.now(timezone.utc).isoformat(), "sources": []}
    for name, kind, url in SOURCES:
        seen = state.get("sources", {}).get(name)
        since = parse_time(seen) if seen else fallback
        entry = {"name": name, "url": url, "since": since.isoformat(), "since_from": "record" if seen else f"{days} days"}
        try:
            found = items(kind, fetch(url))
        except Exception as error:  # 取得や解析の失敗はソースごとに記録し、他のソースは続ける
            entry.update(ok=False, error=f"{type(error).__name__}: {error}")
            result["sources"].append(entry)
            continue
        dated = sorted(((parse_time(i["date"]), i) for i in found), key=lambda pair: pair[0], reverse=True)
        new = [dict(i, date=d.isoformat()) for d, i in dated if d > since]
        entry.update(
            ok=True,
            newest=dated[0][0].isoformat() if dated else (seen or None),
            new_count=len(new),
            new_items=new[:MAX_PAGES],
        )
        result["sources"].append(entry)
    result["any_new"] = any(s.get("new_count") for s in result["sources"])
    result["all_ok"] = all(s["ok"] for s in result["sources"])
    return result


def commit(result_path: Path, state_path: Path) -> None:
    result = json.loads(result_path.read_text())
    try:
        state = json.loads(state_path.read_text())
    except (OSError, json.JSONDecodeError):
        state = {}
    sources = state.setdefault("sources", {})
    for source in result["sources"]:
        if source["ok"] and source.get("newest"):
            sources[source["name"]] = source["newest"]
    state["checked_at"] = result["checked_at"]
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("check")
    c.add_argument("--days", type=int, default=7)
    c.add_argument("--state", type=Path, default=STATE)
    m = sub.add_parser("commit")
    m.add_argument("result", type=Path)
    m.add_argument("--state", type=Path, default=STATE)
    args = parser.parse_args()
    if args.command == "check":
        json.dump(check(args.days, args.state), sys.stdout, ensure_ascii=False, indent=2)
        print()
    else:
        commit(args.result, args.state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
