#!/usr/bin/env python3
"""deep-latest を無人で回す。週次の digest を作り、登録したプロジェクトを監査して PR を作る。

  routine.py status

実行は段階（stage）ごとに ~/Library/Application Support/deep-latest/runs/<実行 ID>/state.json へ記録し、
止まったらその段階から再開する。取得した内容は実行 ID ごとに固定し、再開で取り直さない
（古い digest に新しく取得した本文を結び付けないため）。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import store  # noqa: E402

SUPPORT = Path.home() / "Library" / "Application Support" / "deep-latest"
CACHE = Path.home() / "Library" / "Caches" / "deep-latest"
RUNS = SUPPORT / "runs"
SOURCES_CLONE = CACHE / "deep-latest-sources"
DIGEST_STAGES = ("fetched", "written", "checked", "digest_published", "sources_published")


class RunState:
    """1 回の実行の段階と、段階ごとの出力。ファイルが消えたら最初からやり直す（公開は冪等にしてある）。"""

    def __init__(self, run_id: str, root: Path = RUNS) -> None:
        self.run_id = run_id
        self.dir = root / run_id
        self.path = self.dir / "state.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {"run_id": run_id, "done": {}}

    def done(self, stage: str) -> bool:
        return stage in self.data["done"]

    def output(self, stage: str):
        return self.data["done"].get(stage)

    def mark(self, stage: str, output=None) -> None:
        self.data["done"][stage] = output if output is not None else True
        self.data["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def next_stage(self, stages: tuple[str, ...]) -> str | None:
        return next((s for s in stages if not self.done(s)), None)


def publish_digest(state: RunState, clone: Path, open_pr, remote: str = store.REMOTE) -> dict:
    """digest の PR を作り、deep-latest-sources に記録する。どの段階で止まっても、続きから同じ結果になる。

    open_pr(run_id, files) は dev-claude に digest の PR を作るか、同じ実行のものが既にあれば返す（冪等）。
    既読（スナップショット）が進むのは deep-latest-sources への push が終わった後だけ。
    """
    fixed = state.output("checked")
    if not fixed:
        raise store.StoreError("検査を通った digest が無いので公開しない")
    if not state.done("digest_published"):
        state.mark("digest_published", open_pr(state.run_id, fixed["digest_files"]))
    pr = state.output("digest_published")
    if not state.done("sources_published"):
        store.sync(clone, remote)
        snapshots = json.loads((state.dir / "snapshots.json").read_text(encoding="utf-8"))
        manifest = json.loads((state.dir / "manifest.json").read_text(encoding="utf-8"))
        row = {"digest_date": fixed["date"], "digest_hash": fixed["digest_hash"], "digest_commit": pr["commit"],
               "pr_url": pr["url"], "recorded_at": datetime.now(timezone.utc).isoformat()}
        commit = store.publish(clone, state.run_id, snapshots, manifest, fixed["digest_files"], row)
        state.mark("sources_published", {"commit": commit})
    return {"pr": pr, "sources": state.output("sources_published")}


def status() -> int:
    runs = sorted(RUNS.glob("*/state.json")) if RUNS.is_dir() else []
    if not runs:
        print("実行の記録が無い")
        return 0
    for path in runs[-10:]:
        data = json.loads(path.read_text(encoding="utf-8"))
        print(f"{data['run_id']}: {', '.join(data['done'])}（{data.get('updated_at', '')}）")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    args = parser.parse_args()
    if args.command == "status":
        return status()
    return 2


if __name__ == "__main__":
    sys.exit(main())
