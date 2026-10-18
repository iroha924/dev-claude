"""プロジェクトの結果ファイル（docs/deep-latest/<YYYY-MM-DD>-result.md）と登録（docs/deep-latest/config.json）。

結果ファイルの末尾の「## 記録（機械向け）」の JSON が、次の回の起点になる。持ち主が PR の中で書き換えてよいのは
各提案の「採否」の行だけで、書くのは棄却と延期（再確認日つき）の例外だけ。何も書かなければ決着するまで持ち越す。
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta

RESULT_DIR = "docs/deep-latest"
CONFIG_PATH = f"{RESULT_DIR}/config.json"
RESULT_NAME = re.compile(r"^docs/deep-latest/(\d{4}-\d{2}-\d{2})-result\.md$")
RECORD_HEADING = "## 記録（機械向け）"
FULL_AUDIT_DAYS = 90
CONFIG_KEYS = {"runner", "hosts", "allow", "markdown_body", "default_branch", "ci_required"}


class ResultError(Exception):
    """結果ファイルか登録の形が崩れている。その回は監査せずに止めて知らせる。"""


def parse_record(markdown: str) -> dict:
    """末尾の機械向けの JSON を読む。無い・壊れているなら ResultError。"""
    _, found, tail = markdown.rpartition(RECORD_HEADING)
    if not found:
        raise ResultError("結果ファイルに機械向けの記録が無い")
    block = re.search(r"```json\n(.*?)\n```", tail, re.S)
    if not block:
        raise ResultError("機械向けの記録に JSON のブロックが無い")
    try:
        record = json.loads(block.group(1))
    except ValueError as error:
        raise ResultError(f"機械向けの記録の JSON が読めない: {error}") from error
    for key in ("run_id", "digest_seen", "audited_commit", "full_done", "open_proposals"):
        if key not in record:
            raise ResultError(f"機械向けの記録に {key} が無い")
    return record


def render_record(record: dict) -> str:
    return f"{RECORD_HEADING}\n\n次の回の起点。手で書き換えない。\n\n```json\n{json.dumps(record, ensure_ascii=False, indent=1, sort_keys=True)}\n```\n"


def latest_result(paths: list[str]) -> str | None:
    """基準 commit の docs/deep-latest/ の中で、日付が一番新しい結果ファイルのパス。"""
    dated = sorted((m.group(1), p) for p in paths for m in [RESULT_NAME.match(p)] if m)
    return dated[-1][1] if dated else None


def proposal_key(file: str, target: str, problem: str) -> str:
    """同じ提案と見なすためのキー。対象のファイル・変更対象のキー・解決したい問題を正規化して並べる。"""
    # 日本語の文では空白に意味が無いので、空白は全部取り除いて比べる。
    norm = lambda text: re.sub(r"\s+", "", text.lower())  # noqa: E731
    return " | ".join(norm(x) for x in (file, target, problem))


DECISION = re.compile(r"^### (DL-\d{4}-\d{2}-\d{2}-\d+)\b.*?^- 採否:[ \t]*(.*?)$", re.M | re.S)


def parse_decisions(markdown: str) -> dict:
    """提案ごとの採否の行を読む。戻り値は ID → {decision: 棄却 / 延期 / None, until, reason}。"""
    out = {}
    for proposal_id, value in DECISION.findall(markdown):
        value = value.strip()
        if value.startswith("棄却"):
            out[proposal_id] = {"decision": "棄却", "reason": value[2:].lstrip("：: ").strip()}
        elif value.startswith("延期"):
            until = re.search(r"\d{4}-\d{2}-\d{2}", value)
            if not until:
                raise ResultError(f"{proposal_id} の延期に再確認日（YYYY-MM-DD）が無い")
            out[proposal_id] = {"decision": "延期", "until": until.group(0), "reason": value.split(until.group(0), 1)[1].strip(" ：:")}
        else:
            out[proposal_id] = {"decision": None}
    return out


def start_point(record: dict | None, index_rows: list[dict], today: date, hosts: list[str]) -> dict:
    """次の監査の起点。未確認の digest、全体監査が要るホスト、持ち越す提案を決める。"""
    if record is None:
        return {"full_hosts": list(hosts), "digests": [r["run_id"] for r in index_rows], "open_proposals": [], "reason": "結果ファイルが無い（初回）"}
    full_hosts = []
    for host in hosts:
        done = record["full_done"].get(host)
        if not done or today - date.fromisoformat(done) >= timedelta(days=FULL_AUDIT_DAYS):
            full_hosts.append(host)
    seen = record["digest_seen"].get("run_id")
    ids = [r["run_id"] for r in index_rows]
    if seen and seen not in ids:
        # 前回確かめた digest が索引に無いのは、索引か記録が壊れた疑い。全部を見直す。
        return {"full_hosts": list(hosts), "digests": ids, "open_proposals": record["open_proposals"], "reason": "前回の digest が索引に無い"}
    pending = ids[ids.index(seen) + 1:] if seen else ids
    return {"full_hosts": full_hosts, "digests": pending, "open_proposals": record["open_proposals"],
            "reason": "全体監査の期限" if full_hosts else "前回以降"}


def carry_proposals(previous_open: list[dict], decisions: dict, new: list[dict], today: date) -> tuple[list[dict], list[dict]]:
    """前回の未決着の提案と今回の提案をキーで合わせる。

    戻り値は (次へ持ち越す提案, 今回は出さない提案)。棄却は二度と出さない。延期は再確認日まで出さない。
    同じキーの提案は前回の ID を引き継ぐ。反映済み（implemented）か不要（obsolete）になったものは持ち越さない。
    """
    by_key = {p["key"]: p for p in previous_open}
    suppressed, carried = [], []
    for proposal in new:
        old = by_key.pop(proposal["key"], None)
        if old:
            proposal = dict(proposal, id=old["id"], first_seen=old.get("first_seen", proposal.get("first_seen")))
        decision = decisions.get(proposal["id"], {}).get("decision") or (old or {}).get("decision")
        until = decisions.get(proposal["id"], {}).get("until") or (old or {}).get("until")
        if decision == "棄却" or (decision == "延期" and until and today < date.fromisoformat(until)):
            suppressed.append(dict(proposal, decision=decision, until=until))
            carried.append(dict(proposal, decision=decision, until=until))
            continue
        if proposal.get("state") in ("implemented", "obsolete"):
            continue
        carried.append(dict(proposal, decision=None, until=None))
    for old in by_key.values():
        # 今回の提案に出なかった前回の提案も、決着するまでは落とさない（層 1 に確かめ直させる）。
        decision = decisions.get(old["id"], {}).get("decision") or old.get("decision")
        carried.append(dict(old, decision=decision, until=decisions.get(old["id"], {}).get("until") or old.get("until"), recheck=True))
    return carried, suppressed


def load_config(text: str) -> dict:
    try:
        config = json.loads(text)
    except ValueError as error:
        raise ResultError(f"config.json が読めない: {error}") from error
    missing = CONFIG_KEYS - set(config)
    if missing:
        raise ResultError(f"config.json に {', '.join(sorted(missing))} が無い")
    if config["runner"] != "claude":
        raise ResultError("runner は今は claude だけ")
    if not set(config["hosts"]) <= {"claude", "codex"} or not config["hosts"]:
        raise ResultError("hosts は claude と codex のどちらか、または両方")
    if not config["allow"] or any(not isinstance(a, str) or a.startswith(("/", "..")) for a in config["allow"]):
        raise ResultError("allow はリポジトリの中の相対の glob")
    return config


def config_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_approved(text: str, approved: str | None) -> None:
    """基準 commit の config.json が、持ち主が register で承認したものと同じか。違えば止める。"""
    if approved is None:
        raise ResultError("このリポジトリは register で承認されていない")
    if config_hash(text) != approved.strip():
        raise ResultError("config.json が承認したときから変わっている。持ち主が内容を確かめて register し直すまで止める")


def today_from(now: datetime) -> date:
    return now.date()
