"""候補のバージョン、持ち越し、廃止の引き継ぎ、移行の回の補完。制御（control.py）が取得の後に使う。

候補の ID は fetch.compare の「ソース::項目」に、本文の hash の頭 12 桁を足した「ソース::項目::hash」にする。
同じ項目の本文が後で変わったら別の候補になり、古いバージョンを未処理のまま新しいもので上書きしない。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fetch  # noqa: E402

BACKFILL_DAYS = 45


def versioned(candidate: dict) -> dict:
    """本文（無ければ候補そのもの）の hash の頭 12 桁を ID に足す。二度足さない。"""
    if candidate.get("version"):
        return candidate
    material = candidate.get("body") or candidate.get("diff") or json.dumps(candidate, ensure_ascii=False, sort_keys=True)
    version = hashlib.sha256(material.encode("utf-8")).hexdigest()[:12]
    return dict(candidate, id=f"{candidate['id']}::{version}", version=version)


def carry(current: list[dict], *carried_lists: list[dict]) -> list[dict]:
    """前の run で読み切れなかった候補と、検査まで届かなかった run の候補を、今回の候補の前に戻す。ID が同じものは 1 つにする。"""
    seen = {c["id"] for c in current}
    out = []
    for carried in carried_lists:
        for c in carried:
            c = versioned(c)
            if c["id"] not in seen:
                seen.add(c["id"])
                out.append(dict(c, carried=True))
    return out + current


def previous_deprecations(digest: dict | None, date_text: str) -> list[dict]:
    """前の digest の廃止のうち、期限がまだ来ていないもの。元のページが変わらなければ候補に出ないので、期限まで毎週引き継ぐ。"""
    out = []
    today = datetime.strptime(date_text, "%Y-%m-%d").date()
    for item in (digest or {}).get("deprecations", []):
        try:
            deadline = datetime.strptime(str(item.get("deadline") or "")[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if deadline >= today:
            out.append(dict(item, carried=True))
    return out


def add_carried_deprecations(current: list[dict], previous: list[dict]) -> list[dict]:
    """前の週の廃止を足す。同じ廃止かは面と題名の組で見る（題名は製品をまたいで重なる）。"""
    seen = {(d.get("surface"), d.get("title")) for d in current}
    return current + [d for d in previous if (d.get("surface"), d.get("title")) not in seen]


def backfill(source: dict, snapshot: dict, now: datetime, fetch_page, hosts: list[str], days: int = BACKFILL_DAYS,
             previous: dict | None = None) -> list[dict]:
    """移行の回だけ使う。既読の基準に入っていて候補に出なかった項目のうち、直近の可能性があるものを「補完」の候補にする。

    - 日付つきの項目（フィード・リリースノート・releases）: 直近 days 日のもの
    - 本文を追跡するページ: 本文をまだ取っていないものと、lastmod が直近 days 日のもの。本文を取って添え、snapshot にも基準として入れる
    - 追跡しないページ: lastmod が直近 days 日のもの

    lastmod は公開日ではなく、日付の無い一覧もあるので、本当に直近の発表かは層 1 が本文の日付で決める（手順書に書く）。
    本文を取っていないかは、同じ回の比較（fetch.compare）が基準を埋める前の snapshot（previous）で見る。
    """
    items = snapshot.get("items", {})
    out = []
    if source.get("kind") != "url-set":
        for item in items.values():
            if fetch._recent(item.get("date"), now, days):
                out.append(fetch.candidate(source, "backfill", None, item, id=f"{source['id']}::backfill::{item['id']}", body=item.get("body", "")))
        return out
    pages = snapshot.setdefault("pages", {})
    before = (previous if previous is not None else snapshot).get("pages", {})
    track = source.get("track")
    for url, item in items.items():
        if hosts and not fetch.allowed_host(url, hosts):
            continue
        tracked = bool(track and re.search(track, url))
        unread = tracked and (before.get(url) or {}).get("hash") is None
        if not (unread or fetch._recent(item.get("date"), now, days)):
            continue
        body = (pages.get(url) or {}).get("body") or ""
        if not body:
            try:
                body = fetch_page(url, hosts)
                if len(body.strip()) < fetch.MIN_CHARS:
                    raise fetch.FetchError("本文が短すぎる（空の応答かエラーの画面）")
            except fetch.FetchError as error:
                out.append(fetch.candidate(source, "backfill", None, item, id=f"{source['id']}::backfill::{url}", body_error=str(error)))
                continue
            if tracked:
                page = fetch.item(url, url, url, None, body)
                pages[url] = {"hash": page["hash"], "body": page["body"]}
        out.append(fetch.candidate(source, "backfill", None, item, id=f"{source['id']}::backfill::{url}", body=body))
    return out


def load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
