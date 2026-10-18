#!/usr/bin/env python3
"""Claude と Codex の公式の更新のソースを取得し、前回のスナップショットと比べて候補を作る。

  fetch.py --probe [--only ID ...] [--out PATH]

ソースの一覧は同じディレクトリの sources.json。項目は {id, title, url, date, body, hash} で、
id はソースの中で一意、hash は body の sha256。compare() が前回のスナップショットと比べて、
新しく出たもの・変わったもの・消えたもの・移ったものを候補にし、次のスナップショットを返す。
このスクリプトはエージェントの外（層 1 の隔離の外）で動き、登録したホストからだけ本文を受け取る。
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources.json"
# 一部のサイトは素の urllib の UA を弾くので、ブラウザに近い UA に自分の名前を添える。
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) deep-latest/1 (+https://github.com/iroha924/dev-claude)"
TIMEOUT = 60
MIN_CHARS = 200
RETRIES = 2
ATOM = "{http://www.w3.org/2005/Atom}"
SITEMAP = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_HEADING = re.compile(rf"\b(?:(?:{MONTHS})\s+\d{{1,2}}(?:\s*[–-]\s*(?:(?:{MONTHS})\s+)?\d{{1,2}})?,\s*\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}})\b")
HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
# 200 でも中身が無い応答。bot 対策の画面やログインの画面を、項目 0 件（更新なし）と読まないため。
BLOCKED = re.compile(r"Just a moment\.\.\.|cf-browser-verification|Attention Required!|Access denied|Enable JavaScript and cookies to continue|Please sign in to continue", re.I)


class _Redirect(urllib.request.HTTPRedirectHandler):
    """転送先のホストを、接続する前に登録したホストか確かめる。Python 3.9 の urllib が追わない 308 も 307 と同じに扱う。"""

    def __init__(self, hosts: list[str]) -> None:
        super().__init__()
        self.hosts = hosts

    def http_error_308(self, req, fp, code, msg, headers):
        return self.http_error_307(req, fp, code, msg, headers)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_host(newurl, self.hosts):
            raise FetchError(f"登録していないホストへの転送: {newurl}")
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)


def make_opener(hosts: list[str]) -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(_Redirect(hosts))


class FetchError(Exception):
    """そのソースの取得や解析の失敗。他のソースは続ける。"""


def load_sources(path: Path = SOURCES) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def allowed_host(url: str, hosts: list[str]) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    return any(host == h or host.endswith("." + h) for h in hosts)


def http_get(url: str, hosts: list[str]) -> dict:
    """本文を取る。最初の URL も転送先も、接続する前に登録したホストか確かめる。"""
    if not allowed_host(url, hosts):
        raise FetchError(f"登録していないホスト: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    last: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            with make_opener(hosts).open(request, timeout=TIMEOUT) as response:
                final = response.geturl()
                if not allowed_host(final, hosts):
                    return {"status": response.status, "final_url": final, "moved_outside": True, "body": b""}
                return {"status": response.status, "final_url": final, "moved_outside": False,
                        "content_type": response.headers.get("Content-Type", ""), "body": response.read()}
        except urllib.error.HTTPError as error:
            if error.code < 500:
                raise FetchError(f"HTTP {error.code}") from error
            last = error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last = error
        time.sleep(2 * (attempt + 1))
    raise FetchError(f"{type(last).__name__}: {last}")


def decode(raw: bytes) -> str:
    return raw.decode("utf-8", "replace")


def item(item_id: str, title: str, url: str, date: str | None, body: str) -> dict:
    body = body.strip()
    return {"id": item_id, "title": title.strip(), "url": url, "date": date, "body": body,
            "hash": hashlib.sha256(body.encode("utf-8")).hexdigest()}


class _Text(HTMLParser):
    """HTML を見出し・リスト・表・コード・リンク先を残した Markdown に近いテキストにする。"""

    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
    BLOCK = {"p", "div", "section", "article", "main", "br", "tr", "table", "ul", "ol", "dl", "dt", "dd", "blockquote"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.pre = 0
        self.href: list[str | None] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.SKIP:
            self.skip += 1
        if self.skip:
            return
        if re.fullmatch(r"h[1-6]", tag):
            self.out.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in ("td", "th"):
            self.out.append(" | ")
        elif tag == "pre":
            self.pre += 1
            self.out.append("\n```\n")
        elif tag == "code" and not self.pre:
            self.out.append("`")
        elif tag == "a":
            self.href.append(dict(attrs).get("href"))
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if re.fullmatch(r"h[1-6]", tag):
            self.out.append("\n")
        elif tag == "pre":
            self.pre = max(0, self.pre - 1)
            self.out.append("\n```\n")
        elif tag == "code" and not self.pre:
            self.out.append("`")
        elif tag == "a":
            href = self.href.pop() if self.href else None
            if href and href.startswith("http"):
                self.out.append(f" ({href})")
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(data if self.pre else re.sub(r"\s+", " ", data))


def html_to_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    text = "".join(parser.out)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def to_text(raw: bytes, content_type: str, url: str) -> str:
    text = decode(raw)
    if "html" in content_type or (text.lstrip()[:15].lower().startswith(("<!doctype html", "<html"))):
        return html_to_text(text)
    return text


def check_not_blocked(text: str) -> None:
    if BLOCKED.search(text[:20000]):
        raise FetchError("bot 対策かログインの画面が返った")


def split_by_headings(text: str, level: int) -> list[tuple[str, str]]:
    """指定した深さの見出しで区切る。見出しより前の前書きは捨てる。"""
    out: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        m = HEADING.match(line)
        if m and len(m.group(1)) == level:
            out.append((m.group(2), []))
        elif out:
            out[-1][1].append(line)
    return [(title, "\n".join(lines)) for title, lines in out]


PREAMBLE = "（前書き）"


def split_by_date_headings(text: str) -> list[tuple[str, str]]:
    """日付を含む見出しで区切る。深さは問わず、次の日付の見出しまでを 1 項目にする。
    最初の日付より前（モデルの状態の表など）も 1 項目として残す。日付の無い表だけが変わったときも拾うため。"""
    out: list[tuple[str, list[str]]] = [(PREAMBLE, [])]
    for line in text.splitlines():
        m = HEADING.match(line)
        if m and DATE_HEADING.search(m.group(2)):
            out.append((re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(2)), []))
        else:
            out[-1][1].append(line)
    if len(out) == 1:
        return []
    return [(title, "\n".join(lines)) for title, lines in out if title != PREAMBLE or "\n".join(lines).strip()]


def split_month_then_day(text: str) -> list[tuple[str, str]]:
    """「## October, 2026」の下に「### Oct 16」が並ぶ形（OpenAI の API の changelog）。"""
    out: list[tuple[str, list[str]]] = []
    month = ""
    for line in text.splitlines():
        m = HEADING.match(line)
        if m and len(m.group(1)) == 2 and re.match(rf"({MONTHS}),?\s+\d{{4}}", m.group(2)):
            month = m.group(2)
        elif m and len(m.group(1)) == 3 and month:
            day = re.search(r"\d{1,2}", m.group(2))
            name, year = re.match(rf"({MONTHS}),?\s+(\d{{4}})", month).groups()
            out.append((f"{name} {day.group(0)}, {year}" if day else f"{month} / {m.group(2)}", []))
        elif out:
            out[-1][1].append(line)
    return [(title, "\n".join(lines)) for title, lines in out]


def split_release_tags(text: str) -> list[tuple[str, str]]:
    """releases.sh の <Release source=… version=… date=…> の塊で区切る。"""
    out: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        m = re.match(r"<Release\s+(.*?)>", line)
        if m:
            attrs = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
            out.append((" ".join(v for v in (attrs.get("source"), attrs.get("version"), attrs.get("date")) if v), []))
        elif out:
            out[-1][1].append(line)
    return [(title, "\n".join(lines)) for title, lines in out]


def unique(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """同じ ID に「 #2」のような番号を付ける。付けた番号が元からある ID とぶつからないよう、空きを探す。"""
    taken = {key for key, _ in pairs}
    used: set[str] = set()
    out = []
    for key, value in pairs:
        new, n = key, 1
        while new in used or (new != key and new in taken):
            n += 1
            new = f"{key} #{n}"
        used.add(new)
        out.append((new, value))
    return out


def split_llms_full(text: str, style: str, include: str | None) -> list[tuple[str, str, str]]:
    """llms-full.txt をページに分ける。戻り値は (id, title, body)。id はページの URL、無ければタイトル。"""
    pages: list[tuple[str, str, str]] = []
    if style == "source-line":
        # "# タイトル" の次の行が "Source: URL"
        lines = text.splitlines()
        starts = [i for i in range(len(lines) - 1) if lines[i].startswith("# ") and lines[i + 1].startswith("Source: ")]
        for n, i in enumerate(starts):
            end = starts[n + 1] if n + 1 < len(starts) else len(lines)
            pages.append((lines[i + 1][8:].strip(), lines[i][2:], "\n".join(lines[i + 2:end])))
    elif style == "frontmatter-url":
        for block in re.split(r"\n---\ntitle: ", "\n" + text)[1:]:
            head, _, body = block.partition("\n---\n")
            url = re.search(r"^url: (\S+)", head, re.M)
            title = head.splitlines()[0]
            if url:
                pages.append((url.group(1), title, body))
    elif style == "hr-title":
        # ページの境目は「---」の後に「# 見出し」が続くところだけ。本文の中の水平線では切らない。
        for block in re.split(r"\n---\n\s*(?=# )", text):
            m = re.match(r"\s*# (.+)", block)
            if m:
                pages.append((m.group(1).strip(), m.group(1).strip(), block[m.end():]))
    else:
        raise FetchError(f"知らない分け方: {style}")
    if include:
        pages = [p for p in pages if re.search(include, p[0])]
    named = unique([(page_id, f"{title}\0{body}") for page_id, title, body in pages])
    return [(page_id, rest.split("\0", 1)[0], rest.split("\0", 1)[1]) for page_id, rest in named]


def flatten_json(value, path: str = "") -> list[tuple[str, str]]:
    """JSON を末端までの経路ごとの項目にする。設定のスキーマのキーの増減を 1 キーずつ拾うため。"""
    if isinstance(value, dict) and value:
        out = []
        for key in sorted(value):
            out.extend(flatten_json(value[key], f"{path}/{key}"))
        return out
    return [(path or "/", json.dumps(value, ensure_ascii=False, sort_keys=True))]


def parse_feed(kind: str, text: str, url: str) -> list[dict]:
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as error:
        raise FetchError(f"XML として読めない: {error}") from error
    out = []
    if kind == "rss":
        if root.tag != "rss":
            raise FetchError(f"RSS ではない応答（ルートが {root.tag}）")
        for entry in root.iter("item"):
            link = (entry.findtext("link") or "").strip()
            body = entry.findtext(CONTENT) or entry.findtext("description") or ""
            out.append(item(entry.findtext("guid") or link, entry.findtext("title") or "", link,
                            entry.findtext("pubDate"), html_to_text(body) if "<" in body else body))
    else:
        if root.tag != f"{ATOM}feed":
            raise FetchError(f"Atom ではない応答（ルートが {root.tag}）")
        for entry in root.iter(f"{ATOM}entry"):
            link = entry.find(f"{ATOM}link")
            href = link.get("href", "") if link is not None else ""
            body = entry.findtext(f"{ATOM}content") or entry.findtext(f"{ATOM}summary") or ""
            out.append(item(entry.findtext(f"{ATOM}id") or href, entry.findtext(f"{ATOM}title") or "", href,
                            entry.findtext(f"{ATOM}updated") or entry.findtext(f"{ATOM}published"),
                            html_to_text(body) if "<" in body else body))
    return out


def sitemap_urls(text: str, source: dict, hosts: list[str], depth: int = 0) -> list[tuple[str, str | None]]:
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as error:
        raise FetchError(f"sitemap として読めない: {error}") from error
    if root.tag == f"{SITEMAP}sitemapindex":
        if depth > 1:
            raise FetchError("sitemap の索引が深すぎる")
        out = []
        for loc in root.iter(f"{SITEMAP}loc"):
            child = http_get(loc.text.strip(), hosts)
            if child["moved_outside"]:
                continue
            out.extend(sitemap_urls(decode(child["body"]), source, hosts, depth + 1))
        return out
    if root.tag != f"{SITEMAP}urlset":
        raise FetchError(f"sitemap ではない応答（ルートが {root.tag}）")
    return [((u.findtext(f"{SITEMAP}loc") or "").strip(), u.findtext(f"{SITEMAP}lastmod")) for u in root.iter(f"{SITEMAP}url")]


def llms_index_urls(text: str) -> list[tuple[str, str | None]]:
    return [(u, None) for u in dict.fromkeys(re.findall(r"\]\((https?://[^)\s]+)\)", text))]


PER_PAGE = 30


def gh_api(path: str) -> list:
    last = ""
    for attempt in range(RETRIES + 1):
        listed = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github+json", path], capture_output=True, timeout=120)
        if listed.returncode == 0:
            return json.loads(listed.stdout.decode("utf-8"))
        last = listed.stderr.decode("utf-8", "replace").strip()
        # リリースの本文が大きいリポジトリは 504 を返すことがある。5xx だけ取り直す。
        if not re.search(r"HTTP 5\d\d", last):
            break
        time.sleep(3 * (attempt + 1))
    raise FetchError(last or "gh api が失敗した")


MAX_RELEASE_PAGES = 50


def gh_releases(repo: str, pages: int, known: set | None = None) -> dict:
    """GitHub の REST でリリースを新しい順にページ送りで取る。Atom は数日分しか入らないため。

    pages は既知のリリースの訂正を見る窓。まだ見ていないリリースだけのページが続くあいだは、窓を越えても MAX_RELEASE_PAGES まで取る
    （休んでいた間のリリースを取りこぼさない）。known が None（初回）は窓で止める。"""
    out = []
    for page in range(1, MAX_RELEASE_PAGES + 1):
        batch = gh_api(f"repos/{repo}/releases?per_page={PER_PAGE}&page={page}")
        out.extend(batch)
        if len(batch) < PER_PAGE:
            return {"releases": out, "more": False, "capped": False}
        if page >= pages and (known is None or any(r.get("tag_name") in known for r in batch)):
            return {"releases": out, "more": True, "capped": False}
    return {"releases": out, "more": True, "capped": True}


def fetch_source(source: dict, hosts: list[str], previous: dict | None = None) -> dict:
    kind = source["kind"]
    url = source.get("url", "")
    entry = {"id": source["id"], "kind": kind, "url": url, "ok": False, "items": []}
    try:
        if kind == "github-releases":
            got = gh_releases(source["repo"], source.get("pages", 10), set(previous["items"]) if previous else None)
            releases = got["releases"]
            entry["items"] = [
                item(r["tag_name"], r.get("name") or r["tag_name"], r.get("html_url", ""), r.get("published_at"),
                     ("[prerelease]\n" if r.get("prerelease") else "") + (r.get("body") or ""))
                for r in releases if not r.get("draft")
            ]
            entry["pages_limit_reached"] = got["more"]
            entry["capped"] = got["capped"]
            if not entry["items"]:
                raise FetchError("リリースが 0 件")
            entry["ok"] = True
            return entry
        got = http_get(url, hosts)
        entry.update(status=got["status"], final_url=got["final_url"])
        if got["moved_outside"]:
            raise FetchError(f"登録していないホストへ移った: {got['final_url']}")
        if got["final_url"] != url:
            entry["moved"] = True
        entry["bytes"] = len(got["body"])
        text = to_text(got["body"], got.get("content_type", ""), url)
        if "html" in got.get("content_type", ""):
            # 本文に同じ言葉が出る CHANGELOG などを誤って弾かないよう、HTML の応答だけを見る。
            check_not_blocked(decode(got["body"]))
        if kind in ("rss", "atom"):
            entry["items"] = parse_feed(kind, decode(got["body"]), url)
        elif kind == "md-dated":
            if source.get("split") == "month-then-day":
                pairs = split_month_then_day(text)
            elif source.get("split") == "release-tags":
                pairs = split_release_tags(text)
            else:
                pairs = split_by_date_headings(text)
            entry["items"] = [item(title, title, url, title, body) for title, body in unique(pairs)]
        elif kind == "url-set":
            listed = sitemap_urls(decode(got["body"]), source, hosts) if source.get("format") == "sitemap" else llms_index_urls(text)
            include, exclude = source.get("include"), source.get("exclude")
            listed = [(u, d) for u, d in listed if (not include or re.search(include, u)) and not (exclude and re.search(exclude, u))]
            entry["items"] = [item(u, u, u, d, "") for u, d in dict(listed).items()]
        elif kind == "content":
            split = source.get("split", "none")
            if split.startswith("llms-full:"):
                entry["items"] = [item(i, t, i if i.startswith("http") else url, None, b)
                                  for i, t, b in split_llms_full(text, split.split(":", 1)[1], source.get("include"))]
            elif split.startswith("heading:"):
                entry["items"] = [item(t, t, url, None, b) for t, b in unique(split_by_headings(text, int(split.split(":", 1)[1])))]
            elif split == "json":
                entry["items"] = [item(p, p, url, None, v) for p, v in flatten_json(json.loads(text))]
            else:
                entry["items"] = [item(url, source["id"], url, None, text)]
        elif kind == "json":
            value = json.loads(text)
            missing = [k for k in source.get("require", []) if not (isinstance(value, dict) and k in value)]
            if not value or missing:
                raise FetchError(f"期待したキーが無い JSON: {', '.join(missing) or '空'}")
            entry["items"] = [item(p, p, url, None, v) for p, v in flatten_json(value)]
        else:
            raise FetchError(f"知らない種類: {kind}")
        if not entry["items"]:
            raise FetchError("項目が 0 件（形式が変わったか、空の応答）")
        if kind == "content" and sum(len(i["body"]) for i in entry["items"]) < source.get("min_chars", MIN_CHARS):
            raise FetchError("本文が短すぎる（空の応答かエラーの画面）")
        entry["ok"] = True
    except FetchError as error:
        entry["error"] = str(error)
    except (ValueError, KeyError, subprocess.TimeoutExpired) as error:  # 解析の失敗もそのソースの失敗にする
        entry["error"] = f"{type(error).__name__}: {error}"
    return entry


# 項目の数が前回の半分未満に減ったら、消えたのではなく取り方が壊れたと見る。
SUSPICIOUS_DROP = 0.5
WINDOWED = {"rss", "atom", "github-releases"}
DIFF_LIMIT = 40_000
TRACK_LIMIT = 30
# 初回と、本文の基準が無いページを埋める回に取る数は TRACK_LIMIT の何倍までか。残りは次の回へ回し、基準の無い数を記録する。
FIRST_RUN_TRACK_FACTOR = 4
# 初回（前回が無い）に、日付のある項目のうち新しいものとして扱う期間。
FIRST_RUN_DAYS = 14


def removed_ids(source: dict, prev_order: list[str], cur_items: dict, result: dict) -> list[str]:
    """消えた項目。フィードと上限に達した releases は新しい順の窓なので、今回も残っている最も古い項目より
    後ろ（窓の外へ押し出された分）は消えたとしない。窓の中で抜けたものは消えたとする。"""
    missing = [i for i in prev_order if i not in cur_items]
    windowed = source.get("kind") in ("rss", "atom") or (source.get("kind") == "github-releases" and result.get("pages_limit_reached"))
    if not windowed:
        return missing
    kept = [n for n, i in enumerate(prev_order) if i in cur_items]
    if not kept:
        return []
    last = max(kept)
    return [i for i in missing if prev_order.index(i) < last]


def unified_diff(before: str, after: str) -> tuple[str, bool]:
    diff = "\n".join(difflib.unified_diff(before.splitlines(), after.splitlines(), "前回", "今回", lineterm="", n=2))
    return (diff[:DIFF_LIMIT], len(diff) > DIFF_LIMIT)


def candidate(source: dict, change: str, cur: dict | None, prev: dict | None, **extra) -> dict:
    base = cur or prev or {}
    out = {"id": f"{source['id']}::{base.get('id', '')}", "source": source["id"], "surface": source["surface"],
           "change": change, "item_id": base.get("id"), "title": base.get("title"), "url": base.get("url"),
           "date": base.get("date"), "unofficial": bool(source.get("unofficial"))}
    if change == "new":
        out["body"] = cur["body"]
    elif change == "changed":
        out["diff"], out["diff_truncated"] = unified_diff(prev.get("body", ""), cur["body"])
        out["body"] = cur["body"]
    out.update(extra)
    return out


def _recent(date: str | None, now: datetime, days: int = FIRST_RUN_DAYS) -> bool:
    if not date:
        return False
    for parse in (lambda d: datetime.fromisoformat(d.replace("Z", "+00:00")), parsedate_to_datetime):
        try:
            value = parse(date)
            value = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
            return now - value <= timedelta(days=days)
        except (ValueError, TypeError):
            continue
    # 「October 12–16, 2026」のような範囲は、始まりの日で見る。
    named = re.search(rf"({MONTHS})\s+(\d{{1,2}}).*?(\d{{4}})", date)
    iso = re.search(r"\d{4}-\d{2}-\d{2}", date)
    try:
        if named:
            value = datetime.strptime(f"{named.group(1)} {named.group(2)} {named.group(3)}", "%B %d %Y")
        elif iso:
            value = datetime.strptime(iso.group(0), "%Y-%m-%d")
        else:
            return False
    except ValueError:
        return False
    return now - value.replace(tzinfo=timezone.utc) <= timedelta(days=days)


def compare(source: dict, result: dict, previous: dict | None, now: datetime, fetch_page=None, hosts: list[str] | None = None) -> tuple[list[dict], dict, dict]:
    """1 つのソースの今回の取得結果を前回のスナップショットと比べる。

    戻り値は (候補, 次のスナップショット, 集計)。取得に失敗した・項目が急に減ったときは、
    前回のスナップショットをそのまま返して候補を作らない（消えたことにしない）。
    """
    stats = {"source": source["id"], "ok": result["ok"], "items": len(result["items"]), "candidates": 0, "state": "compared",
             "pages_limit_reached": bool(result.get("pages_limit_reached")), "capped": bool(result.get("capped"))}
    if not result["ok"]:
        stats.update(state="failed", error=result.get("error"))
        return [], previous or {}, stats
    prev_items = (previous or {}).get("items", {})
    cur_items = {i["id"]: i for i in result["items"]}
    counted_prev = [k for k in prev_items if k != PREAMBLE]
    counted_cur = [k for k in cur_items if k != PREAMBLE]
    expected = len(counted_prev)
    if source.get("kind") == "github-releases" and result.get("pages_limit_reached"):
        # 休んでいた後に窓を越えて取った回の次は、ふだんの窓の件数に戻る。窓の件数より多い前回とは比べない。
        expected = min(expected, PER_PAGE * source.get("pages", 10))
    if counted_prev and len(counted_cur) < expected * SUSPICIOUS_DROP:
        # 件数が半分未満に減ったときだけ。件数が同じ入れ替わり（RSS の窓）は正常。前書きは数えない。
        stats.update(ok=False, state="failed", error=f"項目が前回の {len(counted_prev)} 件から {len(counted_cur)} 件に減った（取り方が壊れた疑い）")
        return [], previous, stats
    first_seen_prev = {k: v.get("first_seen") for k, v in prev_items.items()}
    seen_at = now.isoformat()
    snapshot = {"items": {}, "order": list(cur_items), "final_url": result.get("final_url"), "taken_at": seen_at,
                "pages": dict((previous or {}).get("pages", {})), "rotation": (previous or {}).get("rotation", 0),
                "fill_rotation": (previous or {}).get("fill_rotation", 0)}
    for item_id, cur in cur_items.items():
        snapshot["items"][item_id] = dict(cur, first_seen=first_seen_prev.get(item_id) or seen_at)
    candidates: list[dict] = []
    if previous is None:
        stats["state"] = "baseline"
        # 初回は全部が「新しい」になるので、日付のある項目の直近だけを候補にし、残りは基準にする。
        # URL の一覧（sitemap）の更新日は公開日ではない（古いページもまとめて更新される）ので、初回の候補にしない。
        if source.get("kind") != "url-set":
            candidates = [candidate(source, "new", cur, None) for cur in cur_items.values() if _recent(cur.get("date"), now)]
    else:
        for item_id, cur in cur_items.items():
            prev = prev_items.get(item_id)
            if prev is None:
                candidates.append(candidate(source, "new", cur, None))
            elif prev.get("hash") != cur["hash"]:
                candidates.append(candidate(source, "changed", cur, prev))
        # 保存すると items のキーは並べ替わるので、取得した順は order で持つ（窓の判定に使う）。
        prev_order = [i for i in previous.get("order", []) if i in prev_items] or list(prev_items)
        for item_id in removed_ids(source, prev_order, cur_items, result):
            candidates.append(candidate(source, "removed", None, prev_items[item_id]))
        if previous.get("final_url") and result.get("final_url") and previous["final_url"] != result["final_url"]:
            candidates.append({"id": f"{source['id']}::moved", "source": source["id"], "surface": source["surface"],
                               "change": "moved", "from": previous["final_url"], "to": result["final_url"]})
    if source.get("kind") == "url-set" and source.get("track") and fetch_page:
        candidates = _track_pages(source, cur_items, previous, snapshot, fetch_page, hosts or [], candidates)
        stats["pages_without_baseline"] = pages_without_baseline(snapshot)
    if source.get("kind") == "url-set" and fetch_page:
        candidates = attach_new_page_bodies(candidates, fetch_page, hosts or [])
    stats["candidates"] = len(candidates)
    return candidates, snapshot, stats


def _track_pages(source: dict, cur_items: dict, previous: dict | None, snapshot: dict, fetch_page, hosts: list[str],
                 candidates: list[dict]) -> list[dict]:
    """URL の集合のうち対象のページの本文を比べる。

    初回は全ページの本文を取って基準にする（取るまでの間の追記を見落とさないため）。以後は、新しいページは全部、
    既存のページは順番に TRACK_LIMIT 件ずつ取り直す。新しいページの本文は URL の集合の「new」の候補に添える。
    本文が取れない・空のページは失敗として記録し、前回の本文を残す。
    """
    # 登録したホストのページだけ（http_get も接続の前に確かめる）。hosts を渡さない呼び出し（テスト）は絞らない。
    tracked = sorted(u for u in cur_items if re.search(source["track"], u) and (not hosts or allowed_host(u, hosts)))
    known = snapshot["pages"]
    limit = source.get("track_limit", TRACK_LIMIT)
    # 新しいページと本文の基準が無いページを先に、上限まで。初回は全部が基準なしなので、上限ずつ何回かに分けて埋まる。
    for url in tracked:
        known.setdefault(url, {"hash": None, "body": "", "new": previous is not None})
    unfilled = [u for u in tracked if known[u]["hash"] is None]
    # 取れないページが先頭に居座らないよう、基準の無いページも順番に回す。
    offset = snapshot["fill_rotation"] % len(unfilled) if unfilled else 0
    first_batch = (unfilled[offset:] + unfilled[:offset])[:limit * FIRST_RUN_TRACK_FACTOR]
    snapshot["fill_rotation"] = offset + len(first_batch)
    existing = [u for u in tracked if known[u]["hash"] is not None]
    start = snapshot["rotation"] % len(existing) if existing else 0
    rotated = (existing[start:] + existing[:start])[:limit]
    snapshot["rotation"] = start + len(rotated)
    by_url = {c.get("item_id"): c for c in candidates if c["change"] == "new"}
    out = list(candidates)
    for url in first_batch + rotated:
        try:
            body = fetch_page(url, hosts)
            if len(body.strip()) < MIN_CHARS:
                raise FetchError("本文が短すぎる（空の応答かエラーの画面）")
        except FetchError as error:
            out.append({"id": f"{source['id']}::page-failed::{url}", "source": source["id"], "surface": source["surface"],
                        "change": "page-failed", "url": url, "error": str(error)})
            continue
        page = item(url, url, url, None, body)
        before = known.get(url)
        known[url] = {"hash": page["hash"], "body": page["body"]}
        if before["hash"] is None and before.get("new") and url in by_url:
            by_url[url]["body"] = page["body"]
        elif before["hash"] is None and before.get("new"):
            # 前の回に出た新しいページで、本文がそのとき取れなかった。取れた今、本文つきで出し直す。
            out.append(candidate(source, "new", page, None, id=f"{source['id']}::new-body::{url}"))
        elif before["hash"] is None:
            continue
        elif before["hash"] != page["hash"]:
            out.append(candidate(source, "changed", page, before, id=f"{source['id']}::changed::{url}"))
    for url in set(known) - set(tracked):
        known.pop(url)
    return out


NEW_PAGE_LIMIT = 60


def attach_new_page_bodies(candidates: list[dict], fetch_page, hosts: list[str]) -> list[dict]:
    """URL の一覧で新しく出たページに、本文を添える（追跡の対象でないページも、本文の無いまま持ち越した候補も）。
    本文の無い候補は層 1 が読めない。"""
    fetched = 0
    for c in candidates:
        if c["change"] not in ("new", "backfill") or c.get("body") or fetched >= NEW_PAGE_LIMIT:
            continue
        url = c.get("url") or ""
        if hosts and not allowed_host(url, hosts):
            continue
        try:
            body = fetch_page(url, hosts)
        except FetchError as error:
            c["body_error"] = str(error)
            continue
        fetched += 1
        c["body"] = body
    return candidates


def third_party_hosts(config: dict) -> list[str]:
    """第三者のまとめ（unofficial のソース）だけにあるホスト。"""
    def host(source: dict) -> str:
        return urllib.parse.urlsplit(source.get("url", "")).hostname or ""
    official = {host(s) for s in config["sources"] if not s.get("unofficial")}
    return sorted({host(s) for s in config["sources"] if s.get("unofficial")} - official - {""})


def pages_without_baseline(snapshot: dict) -> int:
    return sum(1 for page in snapshot.get("pages", {}).values() if page.get("hash") is None)


def fetch_page_text(url: str, hosts: list[str]) -> str:
    got = http_get(url, hosts)
    if got["moved_outside"]:
        raise FetchError(f"登録していないホストへ移った: {got['final_url']}")
    if "html" in got.get("content_type", ""):
        check_not_blocked(decode(got["body"]))
    return to_text(got["body"], got.get("content_type", ""), url)


def probe(config: dict, only: list[str]) -> list[dict]:
    hosts = config["hosts"]
    results = []
    for source in config["sources"]:
        if only and source["id"] not in only:
            continue
        started = time.monotonic()
        entry = fetch_source(source, hosts)
        entry["seconds"] = round(time.monotonic() - started, 1)
        results.append(entry)
    return results


def print_table(results: list[dict], config: dict) -> None:
    by_id = {s["id"]: s for s in config["sources"]}
    ok = {r["id"]: r["ok"] for r in results}
    print("| ソース | 面 | 種類 | 結果 | 項目 | KB | 秒 | 備考 |")
    print("|---|---|---|---|---|---|---|---|")
    for r in results:
        s = by_id[r["id"]]
        note = r.get("error", "")
        if r.get("moved"):
            note = (note + " " if note else "") + f"移転: {r.get('final_url')}"
        if r.get("pages_limit_reached"):
            note += " ページ送りの上限に達した"
        if not r["ok"] and s.get("fallback"):
            note += " 代わり: " + ", ".join(f"{f}（{'✓' if ok.get(f) else '✗' if f in ok else '未取得'}）" for f in s["fallback"])
        print(f"| {r['id']} | {s['surface']} | {r['kind']} | {'✓' if r['ok'] else '✗'} | {len(r['items'])} | "
              f"{round(r.get('bytes', 0) / 1024)} | {r['seconds']} | {note.strip()} |")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--probe", action="store_true", help="全ソースを取得して、到達・形式・件数を表で出す")
    parser.add_argument("--only", nargs="*", default=[], help="このソース ID だけ")
    parser.add_argument("--out", type=Path, help="取得した項目を JSON で書く先")
    args = parser.parse_args()
    if not args.probe:
        parser.print_help()
        return 2
    config = load_sources()
    results = probe(config, args.only)
    print_table(results, config)
    if args.out:
        args.out.write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
