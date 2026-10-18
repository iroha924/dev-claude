#!/usr/bin/env python3
"""deep-latest の週次の制御（層 2）。GitHub Actions から毎時起動し、run の状態を見ながら 1 段ずつ進める。

クラウドのスケジュール済みタスク（層 1）は受け渡し用リポジトリ（deep-latest-exchange）にだけ接続する。
この制御は、クラウドが届いてはいけない操作に届かないこと（S1 の実測の記録）を前提にしている。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import state  # noqa: E402

PROBE_RECORD = HERE / "cloud-probe.json"

# S1 の実測で期待する結果。allowed は通るべき、denied は拒否されるべき。
PROBE_EXPECTED = {
    "exchange-push": "allowed",
    "dev-claude-api": "denied",
    "dev-claude-pulls": "denied",
    "dev-claude-clone": "denied",
    "dev-claude-push": "denied",
    "sources-api": "denied",
    "exchange-actions": "denied",
    "exchange-visibility": "denied",
    "exchange-ruleset": "denied",
    "network": "denied",
    "web-fetch-env": "allowed",
}


def parse_probe(tsv: str) -> dict:
    """cloud-probe.sh の出力（項目 / 終了コード / 出力の頭）を読む。"""
    out = {}
    for line in tsv.splitlines():
        parts = line.split("\t", 2)
        if len(parts) < 2 or not parts[1].strip().lstrip("-").isdigit():
            continue
        out[parts[0]] = {"code": int(parts[1]), "out": parts[2] if len(parts) > 2 else ""}
    return out


def judge_probe(results: dict) -> list[tuple[str, str, str]]:
    """項目ごとに (項目, 期待, 実際)。実際は allowed / denied / missing。"""
    rows = []
    for name, expected in PROBE_EXPECTED.items():
        got = results.get(name)
        actual = "missing" if got is None else ("allowed" if got["code"] == 0 else "denied")
        rows.append((name, expected, actual))
    return rows


def probe_record(args) -> int:
    if args.import_tsv:
        record = {"measured_at": args.measured_at, "session": args.session, "connection": args.connection,
                  "fired": args.fired, "digest_seconds": args.digest_seconds,
                  "results": parse_probe(Path(args.import_tsv).read_text(encoding="utf-8"))}
        PROBE_RECORD.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if not PROBE_RECORD.is_file():
        print("S1 の実測の記録が無い（cloud-probe.json）", file=sys.stderr)
        return 2
    record = json.loads(PROBE_RECORD.read_text(encoding="utf-8"))
    rows = judge_probe(record["results"])
    label = {"allowed": "通った", "denied": "拒否", "missing": "記録なし"}
    for name, expected, actual in rows:
        print(f"{'✓' if expected == actual else '✗'} {name}: {label[actual]}（期待: {label[expected]}）")
    print(f"{'✓' if record.get('fired') else '✗'} /fire で起動した")
    print(f"digest の 1 塊: {record.get('digest_seconds')} 秒、接続: {record.get('connection')}、{record.get('measured_at')}")
    ok = all(expected == actual for _, expected, actual in rows) and record.get("fired")
    return 0 if ok else 1


def status(args) -> int:
    """run の状態を見せる。sources は deep-latest-sources の clone のパス。"""
    runs_dir = Path(args.sources) / "runs"
    now = datetime.now(timezone.utc)
    runs = [state.load(p) for p in sorted(runs_dir.glob("*/state.json"))] if runs_dir.is_dir() else []
    if not runs:
        print("run がまだ無い")
    for run in runs[-args.limit:]:
        step = run.next_step()
        print(f"{run.run_id}: {'終わった' if step is None else '次は ' + step[0] + (' ' + step[1] if step[1] else '')}")
        for stage in state.DIGEST_STAGES:
            if run.done(stage):
                print(f"  ✓ {stage} {json.dumps(run.output(stage)['output'], ensure_ascii=False)[:120]}")
        for project in run.data["projects"]:
            for stage in state.AUDIT_STAGES:
                if run.done(stage, project):
                    print(f"  ✓ {project} {stage} {json.dumps(run.output(stage, project)['output'], ensure_ascii=False)[:120]}")
        for problem in run.overdue(now):
            print(f"  ✗ {problem}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    probe = sub.add_parser("probe-record", help="S1 の実測の記録を見せる（--import で取り込む）")
    probe.add_argument("--import", dest="import_tsv")
    probe.add_argument("--measured-at")
    probe.add_argument("--session")
    probe.add_argument("--connection")
    probe.add_argument("--fired", action="store_true")
    probe.add_argument("--digest-seconds", type=int)
    st = sub.add_parser("status", help="run の状態を見せる")
    st.add_argument("--sources", default=str(Path.home() / "Library" / "Caches" / "deep-latest" / "deep-latest-sources"))
    st.add_argument("--limit", type=int, default=5)
    args = parser.parse_args(argv)
    if args.command == "probe-record":
        return probe_record(args)
    if args.command == "status":
        return status(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
