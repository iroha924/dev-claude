"""週次の digest の検査と HTML の描画。

層 1 は digest.json（機能ごとの項目と、候補の扱い）だけを出す。ここで形と網羅を機械で確かめ、
dev-com の session-report と同じデザインのテンプレートに埋め込んで index.html を書く。層 1 に HTML を書かせないのは、
Web から取った文章がマークアップやスクリプトとして混ざる経路を作らないため。
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "digest_template.html"
DATA_MARK = "__DEEP_LATEST_DATA__"
VENDOR_MARK = "__DEEP_LATEST_VENDOR__"
# npm の公式の tarball と照らして同じだと確かめた（2026-10-18）。markdown-it 14.3.2（MIT）、DOMPurify 3.4.16（MPL-2.0 か Apache-2.0）
VENDOR_FILES = ("markdown-it.min.js", "purify.min.js")
SURFACES = {
    "anthropic-news": "Anthropic の発表", "claude-apps": "claude.ai のアプリ", "claude-code": "Claude Code", "claude-api": "Claude API",
    "codex": "Codex", "chatgpt": "ChatGPT", "openai-dev": "OpenAI の開発者向け", "sdk-and-specs": "SDK と仕様",
}
STATES = ("発表", "先行資料", "プレビュー", "正式提供", "廃止")
EXAMPLE_KINDS = ("公式の例の引用", "公式の仕様から組み立てた例", "推測")
DISPOSITIONS = ("feature", "merged", "excluded", "unprocessed")
MAX_BYTES = 5 * 1024 * 1024


class DigestError(Exception):
    """digest.json が形か網羅の検査に通らない。公開しない。"""


def validate(digest: dict, candidate_ids: list[str], hosts: list[str], third_party: list[str] = (), bodyless: list[str] = ()) -> list[str]:
    """形と網羅を確かめ、違反の一覧を返す（空なら通る）。意味の正しさ（読み落とし）までは見ない。

    third_party は第三者のまとめのホスト。その出典だけの機能と廃止は通さない（公式の確認待ちとして持ち越す）。
    bodyless は本文を取れなかった新しいページの候補。読まずに対象外や機能にさせず、持ち越させる。"""
    errors: list[str] = []
    if not isinstance(digest, dict):
        return ["digest.json がオブジェクトでない"]
    shapes = {"date": str, "highlights": list, "features": list, "deprecations": list, "new_channels": list, "dispositions": dict}
    for key, kind in shapes.items():
        if not isinstance(digest.get(key), kind):
            errors.append(f"{key} が無いか、{kind.__name__} でない")
    if errors:
        return errors
    if not all(isinstance(x, str) for x in digest["highlights"]):
        errors.append("highlights は文字列の配列")
    for name in ("features", "deprecations", "new_channels"):
        if not all(isinstance(x, dict) for x in digest[name]):
            errors.append(f"{name} はオブジェクトの配列")
    if not all(isinstance(x, dict) for x in digest["dispositions"].values()):
        errors.append("dispositions の値はオブジェクト")
    if errors:
        return errors
    for n, channel in enumerate(digest["new_channels"]):
        if not str(channel.get("url", "")).startswith("https://") or not isinstance(channel.get("reason"), str):
            errors.append(f"new_channels[{n}] の url は https、reason は文字列")
    feature_ids = set()
    # 1 つの候補（リリースノートの 1 日分の節など）が複数の機能の根拠になってよい。候補 → 機能の集合。
    listed: dict[str, set] = {}
    for n, feature in enumerate(digest["features"]):
        where = f"features[{n}]"
        wrong = [key for key, kind in (("title", str), ("what", str), ("conditions", str), ("audience", str), ("examples", list),
                                        ("sources", list), ("candidates", list)) if not isinstance(feature.get(key), kind)]
        errors.extend(f"{where} の {key} の型が違う" for key in wrong)
        if not wrong:
            for key, ok in (("examples", lambda x: isinstance(x, dict) and isinstance(x.get("kind"), str) and isinstance(x.get("body"), str)),
                            ("sources", lambda x: isinstance(x, dict) and isinstance(x.get("url"), str)),
                            ("candidates", lambda x: isinstance(x, str))):
                if not all(ok(x) for x in feature[key]):
                    wrong.append(key)
                    errors.append(f"{where} の {key} の中身の型が違う")
        if wrong:
            # この機能だけを飛ばす。ほかの機能の検査と、候補の対応の検査は続ける（違反を連鎖させない）。
            feature_ids.add(feature.get("id"))
            continue
        for cid in feature["candidates"]:
            listed.setdefault(cid, set()).add(feature.get("id"))
        for key in ("id", "surface", "title", "state", "audience", "conditions", "what", "examples", "sources", "candidates"):
            if not feature.get(key) and key not in ("examples", "conditions"):
                errors.append(f"{where} の {key} が空")
        if feature.get("id") in feature_ids:
            errors.append(f"{where} の id が重なっている: {feature.get('id')}")
        feature_ids.add(feature.get("id"))
        if feature.get("surface") not in SURFACES:
            errors.append(f"{where} の surface が知らない値: {feature.get('surface')}")
        if feature.get("state") not in STATES:
            errors.append(f"{where} の state が知らない値: {feature.get('state')}")
        for example in feature.get("examples", []):
            if example.get("kind") not in EXAMPLE_KINDS or not example.get("body"):
                errors.append(f"{where} の例の kind か body が正しくない")
        for source in feature.get("sources", []):
            if not _registered(source.get("url", ""), hosts):
                errors.append(f"{where} の出典が登録していないホスト: {source.get('url')}")
        if feature["sources"] and all(_registered(source["url"], third_party) for source in feature["sources"]):
            errors.append(f"{where} の出典が第三者のまとめだけ（公式で確かめるまで unprocessed で持ち越す）")
        importance = feature.get("importance", 0)
        if isinstance(importance, bool) or not isinstance(importance, int) or not 0 <= importance <= 5:
            errors.append(f"{where} の importance は 1〜5 の整数")
        for cid in feature.get("candidates", []):
            if cid not in candidate_ids:
                errors.append(f"{where} が知らない候補を指している: {cid}")
    for n, item in enumerate(digest["deprecations"]):
        for key in ("title", "surface", "detail", "sources"):
            if not item.get(key):
                errors.append(f"deprecations[{n}] の {key} が空")
        if not isinstance(item.get("sources"), list):
            errors.append(f"deprecations[{n}] の sources が配列でない")
            continue
        for source in item["sources"]:
            if not isinstance(source, dict) or not isinstance(source.get("url"), str) or not _registered(source["url"], hosts):
                errors.append(f"deprecations[{n}] の出典が登録していないホストか https でない: {source}")
        if item["sources"] and all(isinstance(x, dict) and _registered(str(x.get("url")), third_party) for x in item["sources"]):
            errors.append(f"deprecations[{n}] の出典が第三者のまとめだけ")
    dispositions = digest["dispositions"]
    missing = [cid for cid in candidate_ids if cid not in dispositions]
    if missing:
        errors.append(f"扱いの無い候補が {len(missing)} 件: {', '.join(missing[:5])}")
    for cid, disposition in dispositions.items():
        if cid not in candidate_ids:
            errors.append(f"候補に無い ID の扱い: {cid}")
            continue
        kind = disposition.get("as")
        pointed = disposition.get("feature")
        if isinstance(pointed, list) and not all(isinstance(x, str) for x in pointed):
            errors.append(f"{cid} の feature の配列に文字列でないものがある")
            continue
        pointed = set(pointed) if isinstance(pointed, list) else {pointed} if isinstance(pointed, str) else set()
        if kind not in DISPOSITIONS:
            errors.append(f"{cid} の扱いが知らない値: {kind}")
        elif kind in ("feature", "merged") and (not pointed or not pointed <= feature_ids):
            errors.append(f"{cid} が指す機能が無い: {sorted(pointed - feature_ids) or '空'}")
        elif kind in ("feature", "merged") and listed.get(cid, set()) != pointed:
            errors.append(f"{cid} が指す機能 {sorted(pointed)} と、{cid} を candidates に持つ機能 {sorted(listed.get(cid, set()))} が合わない")
        elif kind in ("excluded", "unprocessed") and cid in listed:
            errors.append(f"{cid} は {kind} なのに {sorted(listed[cid])} の candidates にある")
        elif kind in ("excluded", "unprocessed") and not disposition.get("reason"):
            errors.append(f"{cid} の {kind} に理由が無い")
        if cid in bodyless and kind != "unprocessed":
            errors.append(f"{cid} は本文を取れていないので unprocessed にする（{kind} にした）")
    if len(json.dumps(digest, ensure_ascii=False).encode("utf-8")) > MAX_BYTES:
        errors.append("digest.json が 5 MB を超える")
    return errors


def _registered(url: str, hosts: list[str]) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    return urllib.parse.urlsplit(url).scheme == "https" and any(host == h or host.endswith("." + h) for h in hosts)


def view(digest: dict, stats: list[dict], run_id: str, coverage_notes: dict) -> dict:
    """テンプレートに渡すデータ。取得の表と件数は層 1 の申告ではなく、取得の記録から作る。"""
    counts = {kind: sum(1 for d in digest["dispositions"].values() if d.get("as") == kind) for kind in DISPOSITIONS}
    return {
        "meta": {"date": digest["date"], "run_id": run_id, "surfaces": SURFACES, "surface_order": list(SURFACES), "states": list(STATES), "counts": counts,
                 "sources_total": len(stats), "sources_failed": sum(1 for s in stats if not s.get("ok"))},
        "highlights": digest["highlights"],
        "features": digest["features"],
        "deprecations": digest["deprecations"],
        "new_channels": digest["new_channels"],
        "unprocessed": [{"id": cid, "reason": d.get("reason", "")} for cid, d in digest["dispositions"].items() if d.get("as") == "unprocessed"],
        "sources": [dict(s, note=coverage_notes.get(s.get("source"), "")) for s in stats],
        "cannot_capture": ["段階的な配信やアカウントごとの機能の切り替え", "メールだけの告知（廃止の通知など）", "公開の Web に載らない変更"],
    }


def embed_json(data: dict) -> str:
    """<script type="application/json"> に入れる。HTML として読まれうる文字を \\u の形に逃がす。"""
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    for ch, esc in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), (" ", "\\u2028"), (" ", "\\u2029")):
        text = text.replace(ch, esc)
    return text


def vendor_js() -> str:
    parts = [(HERE / "vendor" / name).read_text(encoding="utf-8").replace("<!--", "<\\!--") for name in VENDOR_FILES]
    js = "\n;\n".join(parts)
    if re.search(r"(?i)</script", js):
        raise DigestError("同梱のライブラリに </script がある。埋め込めない")
    return js


def render_html(data: dict, template: Path = TEMPLATE) -> str:
    text = template.read_text(encoding="utf-8")
    if text.count(DATA_MARK) != 1 or text.count(VENDOR_MARK) != 1:
        raise DigestError(f"テンプレートの {DATA_MARK} か {VENDOR_MARK} が 1 つではない")
    return text.replace(VENDOR_MARK, vendor_js()).replace(DATA_MARK, embed_json(data))


def digest_hash(files: dict) -> str:
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(name.encode("utf-8") + b"\0" + files[name].encode("utf-8") + b"\0")
    return h.hexdigest()
