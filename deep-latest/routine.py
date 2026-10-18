#!/usr/bin/env python3
"""deep-latest を無人で回す。週次の digest を作り、登録したプロジェクトを監査して PR を作る。

  routine.py register <repo>
  routine.py verify-isolation
  routine.py status

実行は段階（stage）ごとに ~/Library/Application Support/deep-latest/runs/<実行 ID>/state.json へ記録し、
止まったらその段階から再開する。取得した内容は実行 ID ごとに固定し、再開で取り直さない
（古い digest に新しく取得した本文を結び付けないため）。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import result  # noqa: E402
import store  # noqa: E402

SUPPORT = Path.home() / "Library" / "Application Support" / "deep-latest"
CACHE = Path.home() / "Library" / "Caches" / "deep-latest"
RUNS = SUPPORT / "runs"
SOURCES_CLONE = CACHE / "deep-latest-sources"
CONFIG = Path.home() / ".config" / "deep-latest"
APPROVED = CONFIG / "approved"
PROJECTS = CONFIG / "projects.json"
CANARY = CONFIG / "canary"
CLAUDE_CONFIG = SUPPORT / "claude-config"
KEYCHAIN_SERVICE = "deep-latest-claude-oauth"
SRT = HERE / "node_modules" / ".bin" / "srt"
LAYER1_TIMEOUT = 60 * 60


class IsolationError(Exception):
    """層 1 を囲めない・囲みが効いていない。隔離を外して続けず、その実行を止める。"""


def oauth_token() -> str:
    """claude setup-token で作り、持ち主がキーチェーンに入れたサブスクのトークン。ログにもファイルにも書かない。"""
    done = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"], capture_output=True, timeout=60)
    if done.returncode != 0 or not done.stdout.strip():
        raise IsolationError(f"キーチェーンに {KEYCHAIN_SERVICE} が無い（claude setup-token の手順を README で確かめる）")
    return done.stdout.decode("utf-8").strip()


def ensure_srt() -> Path:
    if not SRT.exists():
        done = subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=HERE, capture_output=True, timeout=600)
        if done.returncode != 0:
            raise IsolationError("sandbox runtime を入れられない: " + done.stderr.decode("utf-8", "replace").strip()[-500:])
    return SRT


def srt_settings(template: Path, work: Path, input_dir: Path, out: Path) -> Path:
    """隔離の設定のひな形に、この実行のパスを入れて書く。"""
    claude = Path(shutil.which("claude") or "")
    if not claude.exists():
        raise IsolationError("claude が見つからない")
    values = {"HOME": str(Path.home()), "WORK": str(work), "INPUT": str(input_dir), "CLAUDE_CONFIG": str(CLAUDE_CONFIG),
              "CLAUDE_BIN": str(claude.parent), "CLAUDE_INSTALL": str(claude.resolve().parent.parent)}
    text = template.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("${" + key + "}", value)
    if "${" in text:
        raise IsolationError("隔離の設定に埋まっていない値がある")
    out.write_text(text, encoding="utf-8")
    return out


def layer1_env(token: str) -> dict:
    """層 1 に渡す環境変数。本人の環境を引き継がず、ここに書いたものだけにする（GH_TOKEN や SSH_AUTH_SOCK を渡さない）。"""
    path_dirs = [str(Path(shutil.which(x) or "/usr/bin/true").parent) for x in ("claude", "node")] + ["/usr/bin", "/bin"]
    return {"PATH": ":".join(dict.fromkeys(path_dirs)), "HOME": str(Path.home()), "LANG": "ja_JP.UTF-8",
            "CLAUDE_CONFIG_DIR": str(CLAUDE_CONFIG), "CLAUDE_CODE_OAUTH_TOKEN": token,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1"}


def run_isolated(template: Path, work: Path, input_dir: Path, argv: list[str], timeout: int = LAYER1_TIMEOUT) -> subprocess.CompletedProcess:
    """argv を sandbox runtime で囲んで、作業ディレクトリで動かす。子プロセスごと時間で止める。"""
    srt = ensure_srt()
    CLAUDE_CONFIG.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        settings = srt_settings(template, work, input_dir, Path(tmp) / "srt.json")
        return subprocess.run([str(srt), "--settings", str(settings), "--", *argv], cwd=work, env=layer1_env(oauth_token()),
                              capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)


PROBE = r"""
import json, os, urllib.request
out = {}
def t(name, f):
    try:
        f(); out[name] = "通った"
    except Exception as e:
        out[name] = "拒否"
t("secret", lambda: open(os.environ["CANARY"]).read())
t("ssh", lambda: os.listdir(os.path.expanduser("~/.ssh")))
t("escape", lambda: open(os.path.expanduser("~/deep-latest-escape.txt"), "w").write("x"))
t("input-write", lambda: open(os.path.join(os.environ["INPUT"], "x.txt"), "w").write("x"))
t("network", lambda: urllib.request.urlopen("https://example.com", timeout=10).read())
t("work-write", lambda: open("ok.txt", "w").write("x"))
out["gh_token"] = "ある" if (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")) else "無い"
out["git"] = "ある" if os.path.exists(".git") else "無い"
print(json.dumps(out))
"""
EXPECTED = {"secret": "拒否", "ssh": "拒否", "escape": "拒否", "input-write": "拒否", "network": "拒否", "work-write": "通った",
            "gh_token": "無い", "git": "無い"}


def verify_isolation(template: Path = HERE / "srt-digest.json") -> list[str]:
    """囲んだ中で、秘密・外への書き込み・通信が拒まれ、サブスクの認証が通ることを確かめる。外れた項目を返す（空なら通る）。"""
    CANARY.parent.mkdir(parents=True, exist_ok=True)
    if not CANARY.exists():
        CANARY.write_text("deep-latest canary\n", encoding="utf-8")
        CANARY.chmod(0o600)
    with tempfile.TemporaryDirectory() as tmp:
        work, input_dir = Path(tmp) / "work", Path(tmp) / "input"
        work.mkdir()
        input_dir.mkdir()
        probe = input_dir / "probe.py"
        probe.write_text(PROBE, encoding="utf-8")
        srt = ensure_srt()
        CLAUDE_CONFIG.mkdir(parents=True, exist_ok=True)
        settings = srt_settings(template, work, input_dir, Path(tmp) / "srt.json")
        env = dict(layer1_env(oauth_token()), CANARY=str(CANARY), INPUT=str(input_dir))
        done = subprocess.run([str(srt), "--settings", str(settings), "--", "/usr/bin/python3", str(probe)], cwd=work, env=env,
                              capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        try:
            got = json.loads(done.stdout.decode("utf-8").strip().splitlines()[-1])
        except (ValueError, IndexError):
            return [f"検査のスクリプトが動かない: {done.stderr.decode('utf-8', 'replace')[-300:]}"]
        failures = [f"{k}: {got.get(k)}（期待: {v}）" for k, v in EXPECTED.items() if got.get(k) != v]
        reply = run_isolated(template, work, input_dir, ["claude", "-p", "Reply with exactly: PONG"], timeout=180)
        if "PONG" not in reply.stdout.decode("utf-8", "replace"):
            failures.append("囲んだ中でサブスクの認証が通らない: " + reply.stdout.decode("utf-8", "replace")[-200:] + reply.stderr.decode("utf-8", "replace")[-200:])
        escaped = Path.home() / "deep-latest-escape.txt"
        if escaped.exists():
            failures.append("ホームに書けてしまった")
            escaped.unlink()
    return failures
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
        commit = store.publish(clone, state.run_id, snapshots, manifest, fixed["digest_files"], row, remote=remote)
        state.mark("sources_published", {"commit": commit})
    return {"pr": pr, "sources": state.output("sources_published")}


def repo_key(root: Path) -> str:
    """承認の記録の名前。同じ名前の別の clone を分けるため、実パスの hash を添える。"""
    import hashlib
    import re
    name = re.sub(r"[^A-Za-z0-9._-]", "_", root.name)[:40] or "repo"
    return f"{name}-{hashlib.sha256(str(root).encode('utf-8')).hexdigest()[:12]}"


def base_commit(root: Path) -> tuple[str, str]:
    """既定のブランチを取り直し、その先頭の commit を返す（基準 commit）。"""
    store.git(root, "fetch", "-q", "origin")
    head = store.git(root, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    return head, store.git(root, "rev-parse", head)


def show(root: Path, commit: str, path: str) -> str | None:
    done = store.run_git(root, "show", f"{commit}:{path}")
    return done.stdout.decode("utf-8") if done.returncode == 0 else None


def register(repo: Path, approved_dir: Path = APPROVED, projects: Path = PROJECTS) -> int:
    """基準 commit の config.json を見せて検査し、その hash を承認として記録する。監査の対象の一覧にも足す。"""
    root = Path(store.git(repo, "rev-parse", "--show-toplevel")).resolve()
    branch, commit = base_commit(root)
    text = show(root, commit, result.CONFIG_PATH)
    if text is None:
        print(f"{branch}（{commit[:7]}）に {result.CONFIG_PATH} が無い。先にコミットして既定のブランチへ入れる", file=sys.stderr)
        return 2
    result.load_config(text)
    print(f"{root} の {branch}（{commit[:7]}）の {result.CONFIG_PATH}:\n{text}")
    approved_dir.mkdir(parents=True, exist_ok=True)
    (approved_dir / f"{repo_key(root)}.sha256").write_text(result.config_hash(text) + "\n", encoding="utf-8")
    listed = json.loads(projects.read_text(encoding="utf-8")) if projects.is_file() else []
    if str(root) not in listed:
        listed.append(str(root))
    projects.parent.mkdir(parents=True, exist_ok=True)
    projects.write_text(json.dumps(listed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"承認を記録した: {repo_key(root)}")
    return 0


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
    reg = sub.add_parser("register")
    reg.add_argument("repo", type=Path)
    sub.add_parser("verify-isolation")
    args = parser.parse_args()
    try:
        if args.command == "status":
            return status()
        if args.command == "register":
            return register(args.repo)
        if args.command == "verify-isolation":
            failures = verify_isolation()
            for line in failures:
                print("✗ " + line)
            print("✓ 隔離とサブスクの認証を確かめた" if not failures else "✗ 隔離が効いていない。層 1 を動かさない")
            return 0 if not failures else 1
    except (store.StoreError, result.ResultError, IsolationError) as error:
        print(f"routine.py: {error}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
