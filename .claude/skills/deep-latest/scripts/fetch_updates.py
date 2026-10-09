#!/usr/bin/env python3
"""Claude と Codex の公式アップデートを、日付付きのソースから前回の記録以降の分だけ集める。

  fetch_updates.py check [--days N] [--state PATH] > result.json
  fetch_updates.py commit result.json [--state PATH] [--hold SOURCE ...]

check は記録を書き換えない。commit は check が見た最新の値だけを書く。check と commit の間に出た項目を
見たことにしないためで、取得に失敗したソースと --hold で指定したソースの記録は進めない。
記録が無いソースは直近 N 日（既定 7）を見る。日時を持たない Codex CLI のタグは、大きい順に 5 件を見る。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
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
    # CLI のリリースノートは上の changelog に載らない。GitHub の API は 1000 件より先を返さない（2026-09-27 に超えていた）ので
    # タグを列挙し、見たタグの一覧（seen_tags）に無い正式タグを出す。タグは日時を持たない。
    ("codex-cli", "git-tags", "https://github.com/openai/codex"),
]
RELEASE_TAG = re.compile(r"refs/tags/(rust-v(\d+)\.(\d+)\.(\d+))$")
FIRST_RUN_TAGS = 5
ATOM = "{http://www.w3.org/2005/Atom}"
SITEMAP = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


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


def release_tags(repo: str) -> list[tuple[list[int], str]]:
    listed = subprocess.run(
        ["git", "ls-remote", "--refs", "--tags", repo, "rust-v*"], capture_output=True, text=True, timeout=60,
    )
    if listed.returncode != 0:
        raise RuntimeError(listed.stderr.strip() or f"git ls-remote が {listed.returncode} で終わった")
    tags = []
    for line in listed.stdout.splitlines():
        match = RELEASE_TAG.search(line)
        if match:
            tags.append(([int(n) for n in match.groups()[1:]], match.group(1)))
    if not tags:
        raise RuntimeError("正式バージョンのタグが 1 つも無い")
    return tags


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


def load_state(state_path: Path) -> dict:
    try:
        state = json.loads(state_path.read_text())
    except (OSError, ValueError):  # ValueError は壊れた JSON と UTF-8 の両方
        return {}
    return state if isinstance(state, dict) and isinstance(state.get("sources"), dict) else {}


def load_seen(state: dict, name: str) -> tuple[datetime, set[str]] | None:
    """記録の形が崩れていれば None を返し、呼び出し側は直近 N 日に戻る。"""
    record = state.get("sources", {}).get(name)
    try:
        return parse_time(record["newest"]), set(record.get("links_at_newest", []))
    except (TypeError, KeyError, ValueError, AttributeError):
        return None


def check(days: int, state_path: Path) -> dict:
    state = load_state(state_path)
    fallback = datetime.now(timezone.utc) - timedelta(days=days)
    result = {"checked_at": datetime.now(timezone.utc).isoformat(), "sources": []}
    for name, kind, url in SOURCES:
        if kind == "git-tags":
            result["sources"].append(tag_entry(name, url, state))
            continue
        seen = load_seen(state, name)
        since, seen_links = seen if seen else (fallback, set())
        entry = {"name": name, "url": url, "since": since.isoformat(), "since_from": "record" if seen else f"{days} days"}
        try:
            found = items(kind, fetch(url))
        except Exception as error:  # 取得や解析の失敗はソースごとに記録し、他のソースは続ける
            entry.update(ok=False, error=f"{type(error).__name__}: {error}")
            result["sources"].append(entry)
            continue
        dated = sorted(((parse_time(i["date"]), i) for i in found), key=lambda pair: pair[0], reverse=True)
        # 同じ日時で後から増えた項目を落とさないよう、記録と同じ日時の項目はリンクで見分ける。
        new = [dict(i, date=d.isoformat()) for d, i in dated if d > since or (d == since and i["link"] not in seen_links)]
        newest = dated[0][0] if dated else (since if seen else None)
        entry.update(
            ok=True,
            newest=newest.isoformat() if newest else None,
            # 最新の日時が記録と同じなら、一度消えて戻った項目を再報告しないよう既知のリンクを残す。
            links_at_newest=sorted({i["link"] for d, i in dated if d == newest} | (seen_links if newest == since else set())),
            new_count=len(new),
            new_items=new,
        )
        result["sources"].append(entry)
    result["any_new"] = any(s.get("new_count") for s in result["sources"])
    result["all_ok"] = all(s["ok"] for s in result["sources"])
    return result


def load_seen_tags(state: dict, name: str) -> set[str] | None:
    """記録の形が崩れていれば None を返し、呼び出し側は初回の見方に戻る。"""
    record = state.get("sources", {}).get(name)
    tags = record.get("seen_tags") if isinstance(record, dict) else None
    return set(tags) if isinstance(tags, list) and all(isinstance(t, str) for t in tags) else None


def tag_entry(name: str, url: str, state: dict) -> dict:
    """正式タグを大きい順に並べ、記録に無いものを出す。記録が無ければ大きい順に FIRST_RUN_TAGS 件。"""
    seen = load_seen_tags(state, name)
    entry = {"name": name, "url": url, "since": None,
             "since_from": "record" if seen is not None else f"記録なし（大きい順に {FIRST_RUN_TAGS} 件）"}
    try:
        tags = [tag for _, tag in sorted(release_tags(url), reverse=True)]
    except Exception as error:
        entry.update(ok=False, error=f"{type(error).__name__}: {error}")
        return entry
    new = [t for t in tags if t not in seen] if seen is not None else tags[:FIRST_RUN_TAGS]
    entry.update(
        ok=True, newest=None, links_at_newest=[], tags=tags, new_count=len(new),
        new_items=[{"title": t, "date": None, "link": f"{url}/releases/tag/{t}"} for t in new],
    )
    return entry


def commit(result_path: Path, state_path: Path, hold: list[str] | tuple[str, ...] = ()) -> None:
    result = json.loads(result_path.read_text())
    state = load_state(state_path) or {"sources": {}}
    sources = state["sources"]
    for source in result["sources"]:
        if not source["ok"] or source["name"] in hold:
            continue
        if "tags" in source:
            # check が見た一覧と既読の和。commit の時点で取り直さず、消えて戻ったタグも既読のまま残す。
            seen = load_seen_tags(state, source["name"]) or set()
            sources[source["name"]] = {"seen_tags": sorted(seen | set(source["tags"]))}
        elif source.get("newest"):
            sources[source["name"]] = {"newest": source["newest"], "links_at_newest": source["links_at_newest"]}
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
    m.add_argument("--hold", action="append", default=[], help="記録を進めないソース（ノートを読み切れなかったときなど）")
    args = parser.parse_args()
    if args.command == "check":
        json.dump(check(args.days, args.state), sys.stdout, ensure_ascii=False, indent=2)
        print()
    else:
        commit(args.result, args.state, args.hold)
    return 0


if __name__ == "__main__":
    sys.exit(main())
