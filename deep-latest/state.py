"""週次の制御の run の状態。deep-latest-sources の runs/<run_id>/state.json に置き、制御用 App だけが main を更新する。

1 回の制御の起動で 1 段だけ進め、どこで止まっても次の起動が続きから同じ結果にする。
クラウドの起動（/fire）には冪等キーが無いので、試行（attempt）を起動の前に記録し、採用する出力を 1 つに固定する。
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

DIGEST_STAGES = ("fetched", "input_fixed", "digest_fired", "digest_output", "digest_checked", "digest_published", "sources_recorded")
AUDIT_STAGES = ("audit_fired", "audit_output", "audit_checked", "audit_published")
# 1 つの段の試行の上限（最初の起動と、再送 2 回）
MAX_ATTEMPTS = 3
# 起動した（または起動したか分からない）試行の出力を待つ時間。過ぎたら次の試行を起動してよい
ATTEMPT_WAIT = timedelta(hours=2)
# 段ごとの期限（run を作ってから）。過ぎたら issue で知らせる
DEADLINES = {"sources_recorded": timedelta(hours=12), "audit_published": timedelta(hours=24)}


class StateError(Exception):
    """状態の記録と合わない操作（上限を超えた起動、採用済みの出力の差し替えなど）。"""


def _iso(now: datetime) -> str:
    return now.isoformat()


class Run:
    def __init__(self, data: dict) -> None:
        self.data = data
        data.setdefault("done", {})
        data.setdefault("projects", {})
        data.setdefault("attempts", [])
        data.setdefault("prs", [])

    @classmethod
    def new(cls, run_id: str, projects: list[str], now: datetime) -> "Run":
        return cls({"run_id": run_id, "created_at": _iso(now), "done": {}, "projects": {p: {"done": {}} for p in projects},
                    "project_order": list(projects), "attempts": [], "prs": []})

    @property
    def run_id(self) -> str:
        return self.data["run_id"]

    def _done(self, project: str | None) -> dict:
        return self.data["done"] if project is None else self.data["projects"][project]["done"]

    def done(self, stage: str, project: str | None = None) -> bool:
        return stage in self._done(project)

    def output(self, stage: str, project: str | None = None):
        return self._done(project).get(stage)

    def mark(self, stage: str, output, now: datetime, project: str | None = None) -> None:
        if self.done(stage, project):
            raise StateError(f"{self.run_id}: {stage} はもう終わっている")
        self._done(project)[stage] = {"at": _iso(now), "output": output}

    def forget(self, stages: tuple[str, ...], project: str | None = None) -> None:
        for stage in stages:
            self._done(project).pop(stage, None)

    def restart(self) -> None:
        """取得からやり直す。試行は世代を改めて退避し（ID とブランチ名が前の世代と重ならない）、前の世代の採用は使わない。"""
        self.forget(DIGEST_STAGES)
        self.data.setdefault("old_attempts", []).extend(self.data["attempts"])
        self.data["attempts"] = []
        self.data["generation"] = self.data.get("generation", 0) + 1

    def restart_project(self, project: str) -> None:
        """そのプロジェクトの監査を最初からやり直す（対象の main が動いた）。試行は世代を改めて退避する。"""
        self.forget(AUDIT_STAGES, project)
        mine = [a for a in self.data["attempts"] if a["project"] == project]
        self.data.setdefault("old_attempts", []).extend(mine)
        self.data["attempts"] = [a for a in self.data["attempts"] if a["project"] != project]
        entry = self.data["projects"][project]
        entry["generation"] = entry.get("generation", 0) + 1
        entry.pop("base", None)

    def complete(self) -> bool:
        return self.done("sources_recorded") and all(self.done("audit_published", p) for p in self.data["projects"])

    def next_step(self) -> tuple[str, str | None] | None:
        """次に進める段（段, プロジェクト）。全部終わっていれば None。digest の段を先に、監査はプロジェクトの順に。"""
        for stage in DIGEST_STAGES:
            if not self.done(stage):
                return stage, None
        for project in self.project_order():
            for stage in AUDIT_STAGES:
                if not self.done(stage, project):
                    return stage, project
        return None

    def project_order(self) -> list[str]:
        """保存すると projects の辞書のキーは並べ替わるので、順は project_order で持つ。"""
        order = self.data.get("project_order") or []
        return order + [p for p in self.data["projects"] if p not in order]

    # ---- 試行

    def attempts(self, stage: str, project: str | None) -> list[dict]:
        return [a for a in self.data["attempts"] if a["stage"] == stage and a["project"] == project]

    def may_fire(self, stage: str, project: str | None, now: datetime) -> bool:
        """新しい試行を起動してよいか。待っている試行があるか、上限に達していれば False。"""
        tries = self.attempts(stage, project)
        if len(tries) >= MAX_ATTEMPTS:
            return False
        # pending は起動の結果を書く前に止まった試行。起動したかもしれないので、起動不明と同じく待つ。
        waiting = [a for a in tries if a["status"] in ("pending", "fired", "unknown")
                   and now - datetime.fromisoformat(a["fired_at"]) < ATTEMPT_WAIT]
        return not waiting

    def new_attempt(self, stage: str, project: str | None, now: datetime) -> str:
        """起動の前に試行を記録する（起動の応答を失っても、同じ試行を二度起動しない）。"""
        if not self.may_fire(stage, project, now):
            raise StateError(f"{self.run_id}: {stage} {project or ''} の試行は待ちか上限")
        generation = self.data.get("generation", 0) if project is None else self.data["projects"][project].get("generation", 0)
        attempt_id = f"{'g%d' % generation if generation else ''}a{len(self.attempts(stage, project)) + 1}"
        self.data["attempts"].append({"stage": stage, "project": project, "attempt_id": attempt_id, "fired_at": _iso(now),
                                      "status": "pending", "output_sha": None})
        return attempt_id

    def _attempt(self, stage: str, project: str | None, attempt_id: str) -> dict:
        for a in self.attempts(stage, project):
            if a["attempt_id"] == attempt_id:
                return a
        raise StateError(f"{self.run_id}: 記録に無い試行 {stage} {project or ''} {attempt_id}")

    def fired(self, stage: str, project: str | None, attempt_id: str, ok: bool | None) -> None:
        """起動の結果。ok が None は応答が分からない（起動したかもしれない）。"""
        self._attempt(stage, project, attempt_id)["status"] = "fired" if ok else ("unknown" if ok is None else "failed")

    def adopt(self, stage: str, project: str | None, attempt_id: str, sha: str) -> bool:
        """検査を通った出力を採用する。もう採用したものがあれば、ほかの試行の出力は使わない（False）。"""
        attempt = self._attempt(stage, project, attempt_id)
        if any(a["output_sha"] for a in self.attempts(stage, project)):
            return False
        attempt["output_sha"] = sha
        return True

    def adopted(self, stage: str, project: str | None) -> dict | None:
        return next((a for a in self.attempts(stage, project) if a["output_sha"]), None)

    def exhausted(self, stage: str, project: str | None, now: datetime) -> bool:
        """上限まで起動し、どれも出力を出さずに待ちの時間を過ぎた。"""
        tries = self.attempts(stage, project)
        return (len(tries) >= MAX_ATTEMPTS and not self.adopted(stage, project)
                and all(now - datetime.fromisoformat(a["fired_at"]) >= ATTEMPT_WAIT for a in tries))

    # ---- 比べ直し

    def needs_rebase(self, snapshots_tree: str) -> bool:
        """入力を固定したときの snapshots/ の tree SHA と、今の値が違うか（ほかの run が既読を進めた）。"""
        fixed = self.output("input_fixed")
        return bool(fixed) and fixed["output"].get("snapshots_tree") != snapshots_tree

    # ---- 制御が作った PR

    def record_pr(self, repo: str, number: int, bot_id: int, branch: str, sha: str) -> None:
        self.data["prs"].append({"repo": repo, "number": number, "bot_id": bot_id, "branch": branch, "sha": sha})

    def own_pr(self, repo: str, number: int, bot_id: int, branch: str, head_sha: str) -> dict | None:
        """記録と、番号・作った主体・ブランチ・検査済みの SHA の全部が合う PR だけを、制御の PR として扱う。"""
        key = (repo, number, bot_id, branch, head_sha)
        return next((p for p in self.data["prs"] if (p["repo"], p["number"], p["bot_id"], p["branch"], p["sha"]) == key), None)

    # ---- 期限

    def overdue(self, now: datetime) -> list[str]:
        created = datetime.fromisoformat(self.data["created_at"])
        out = []
        if not self.done("sources_recorded") and now - created > DEADLINES["sources_recorded"]:
            out.append(f"digest が {DEADLINES['sources_recorded']} を過ぎても記録まで届いていない（次: {self.next_step()}）")
        late = [p for p in self.project_order() if not self.done("audit_published", p)]
        if late and now - created > DEADLINES["audit_published"]:
            out.append(f"監査が {DEADLINES['audit_published']} を過ぎても PR まで届いていない: {', '.join(late)}")
        return out


def issue_body(run: Run, problems: list[str]) -> str:
    """期限の超過を知らせる issue の本文。クラウドの出力は載せない（決まった文面と状態だけ）。"""
    lines = [f"deep-latest の run `{run.run_id}` が期限を過ぎた。", ""] + [f"- {p}" for p in problems]
    lines += ["", "状態は deep-latest-sources の `runs/" + run.run_id + "/state.json`。`python3 control.py status` でも見られる。"]
    return "\n".join(lines) + "\n"


def load(path: Path) -> Run:
    return Run(json.loads(path.read_text(encoding="utf-8")))


def save(run: Run, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run.data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def pending(runs_dir: Path) -> list[Run]:
    """終わっていない run を古い順に。"""
    runs = [load(p) for p in sorted(runs_dir.glob("*/state.json"))] if runs_dir.is_dir() else []
    # closed は試行が上限まで通らずに閉じた run（候補は次の run が持ち越す）。
    return sorted((r for r in runs if not r.complete() and not r.data.get("closed")), key=lambda r: (r.data["created_at"], r.run_id))
