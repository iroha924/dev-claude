#!/usr/bin/env python3
"""Claude と Codex の公式の更新のソースを取得し、比べられる形の項目に揃える。

  fetch.py --probe [--only ID ...] [--out PATH]

ソースの一覧は同じディレクトリの sources.json。項目は {id, title, url, date, body, hash} で、
id はソースの中で一意、hash は body の sha256。前回との比較と候補づくりは別の段で行う。
このスクリプトはエージェントの外（層 1 の隔離の外）で動き、登録したホストからだけ本文を受け取る。
"""

from __future__ import annotations

import argparse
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
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources.json"
# 一部のサイトは素の urllib の UA を弾くので、ブラウザに近い UA に自分の名前を添える。
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) deep-latest/1 (+https://github.com/iroha924/dev-claude)"
TIMEOUT = 60
RETRIES = 2
ATOM = "{http://www.w3.org/2005/Atom}"
SITEMAP = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_HEADING = re.compile(rf"\b(?:(?:{MONTHS})\s+\d{{1,2}}(?:\s*[–-]\s*(?:(?:{MONTHS})\s+)?\d{{1,2}})?,\s*\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}})\b")
HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
# 200 でも中身が無い応答。bot 対策の画面やログインの画面を、項目 0 件（更新なし）と読まないため。
BLOCKED = re.compile(r"Just a moment\.\.\.|cf-browser-verification|Attention Required!|Access denied|Enable JavaScript and cookies to continue|Please sign in to continue", re.I)


class _Redirect308(urllib.request.HTTPRedirectHandler):
    """Python 3.9 の urllib は 308 の転送を追わないので、307 と同じに扱う。"""

    def http_error_308(self, req, fp, code, msg, headers):
        return self.http_error_307(req, fp, code, msg, headers)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if code == 308:
            code = 307
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(_Redirect308)


class FetchError(Exception):
    """そのソースの取得や解析の失敗。他のソースは続ける。"""


def load_sources(path: Path = SOURCES) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def allowed_host(url: str, hosts: list[str]) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    return any(host == h or host.endswith("." + h) for h in hosts)


def http_get(url: str, hosts: list[str]) -> dict:
    """本文を取る。登録していないホストへ転送されたら本文を捨てて移転として返す。"""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    last: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            with OPENER.open(request, timeout=TIMEOUT) as response:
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


def split_by_date_headings(text: str) -> list[tuple[str, str]]:
    """日付を含む見出しで区切る。深さは問わず、次の日付の見出しまでを 1 項目にする。"""
    out: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        m = HEADING.match(line)
        if m and DATE_HEADING.search(m.group(2)):
            out.append((re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(2)), []))
        elif out:
            out[-1][1].append(line)
    return [(title, "\n".join(lines)) for title, lines in out]


def split_month_then_day(text: str) -> list[tuple[str, str]]:
    """「## October, 2026」の下に「### Oct 16」が並ぶ形（OpenAI の API の changelog）。"""
    out: list[tuple[str, list[str]]] = []
    month = ""
    for line in text.splitlines():
        m = HEADING.match(line)
        if m and len(m.group(1)) == 2 and re.match(rf"({MONTHS}),?\s+\d{{4}}", m.group(2)):
            month = m.group(2)
        elif m and len(m.group(1)) == 3 and month:
            out.append((f"{month} / {m.group(2)}", []))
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
    seen: dict[str, int] = {}
    out = []
    for key, value in pairs:
        n = seen.get(key, 0)
        seen[key] = n + 1
        out.append((key if n == 0 else f"{key} #{n + 1}", value))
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
        for block in re.split(r"\n---\ntitle: ", text)[1:]:
            head, _, body = block.partition("\n---\n")
            url = re.search(r"^url: (\S+)", head, re.M)
            title = head.splitlines()[0]
            if url:
                pages.append((url.group(1), title, body))
    elif style == "hr-title":
        for block in re.split(r"\n---\n", text):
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


def gh_releases(repo: str, pages: int) -> list[dict]:
    """GitHub の REST でリリースを新しい順にページ送りで取る。Atom は数日分しか入らないため。"""
    out = []
    for page in range(1, pages + 1):
        batch = gh_api(f"repos/{repo}/releases?per_page={PER_PAGE}&page={page}")
        out.extend(batch)
        if len(batch) < PER_PAGE:
            break
    return out


def fetch_source(source: dict, hosts: list[str]) -> dict:
    kind = source["kind"]
    url = source.get("url", "")
    entry = {"id": source["id"], "kind": kind, "url": url, "ok": False, "items": []}
    try:
        if kind == "github-releases":
            releases = gh_releases(source["repo"], source.get("pages", 10))
            entry["items"] = [
                item(r["tag_name"], r.get("name") or r["tag_name"], r.get("html_url", ""), r.get("published_at"),
                     ("[prerelease]\n" if r.get("prerelease") else "") + (r.get("body") or ""))
                for r in releases if not r.get("draft")
            ]
            entry["pages_limit_reached"] = len(releases) >= PER_PAGE * source.get("pages", 10)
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
            entry["items"] = [item(p, p, url, None, v) for p, v in flatten_json(json.loads(text))]
        else:
            raise FetchError(f"知らない種類: {kind}")
        if not entry["items"]:
            raise FetchError("項目が 0 件（形式が変わったか、空の応答）")
        entry["ok"] = True
    except FetchError as error:
        entry["error"] = str(error)
    except (ValueError, KeyError, subprocess.TimeoutExpired) as error:  # 解析の失敗もそのソースの失敗にする
        entry["error"] = f"{type(error).__name__}: {error}"
    return entry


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
