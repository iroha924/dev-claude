#!/usr/bin/env python3
"""deep-latest を無人で回す。週次の digest を作り、登録したプロジェクトを監査して PR を作る。

  routine.py run-digest [--date YYYY-MM-DD]
  routine.py check-only <実行 ID>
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

import digest  # noqa: E402
import fetch  # noqa: E402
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
DIGEST_STAGES = ("fetched", "written", "checked", "digest_published", "sources_published", "ci")
LOGS = Path.home() / "Library" / "Logs" / "deep-latest"
DEV_CLAUDE = "iroha924/dev-claude"
DIGEST_DIR = "docs/deep-latest/digest"
CHUNK_BYTES = 300_000
NEED_ROUNDS = 2
NEED_LIMIT = 30
HIGHLIGHT_LIMIT = 10
CI_TIMEOUT = 30 * 60


class RunState:
    """1 回の実行の段階と、段階ごとの出力。ファイルが消えたら最初からやり直す（公開は冪等にしてある）。"""

    def __init__(self, run_id: str, root: Path | None = None) -> None:
        self.run_id = run_id
        self.dir = (root or RUNS) / run_id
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


def log(message: str) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS / "routine.log").open("a", encoding="utf-8") as out:
        out.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")


def notify(title: str, message: str) -> None:
    """macOS の通知。載せるのは実行 ID・段階・確認先だけで、エージェントの出力は載せない。"""
    log(f"{title}: {message}")
    script = f"display notification {json.dumps(message)} with title {json.dumps('deep-latest: ' + title)}"
    subprocess.run(["osascript", "-e", script], capture_output=True, timeout=30)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---- digest の取得


def previous_unprocessed(clone: Path) -> list[dict]:
    """前の実行で読み切れなかった候補。既読はもう進んでいるので、ここから戻さないと二度と出ない。"""
    rows = store.load_index(clone)
    if not rows:
        return []
    path = clone / "runs" / rows[-1]["run_id"] / "unprocessed.json"
    return read_json(path) if path.is_file() else []


def fetch_stage(state: RunState, clone: Path) -> None:
    config = fetch.load_sources()
    hosts = config["hosts"]
    store.sync(clone)
    previous = store.load_snapshots(clone)
    now = datetime.now(timezone.utc)
    candidates, snapshots, stats, docs = [], {}, [], []
    for source in config["sources"]:
        got = fetch.fetch_source(source, hosts)
        found, snapshot, stat = fetch.compare(source, got, previous.get(source["id"]), now, fetch.fetch_page_text, hosts)
        candidates.extend(found)
        stats.append(stat)
        if snapshot:
            snapshots[source["id"]] = snapshot
        if got["ok"] and source["kind"] in ("content", "md-dated"):
            docs.extend({"id": f"{source['id']}::{i['id']}", "title": i["title"], "url": i["url"], "body": i["body"]} for i in got["items"])
    carried = [dict(c, carried=True) for c in previous_unprocessed(clone) if c["id"] not in {x["id"] for x in candidates}]
    candidates = carried + candidates
    write_json(state.dir / "candidates.json", candidates)
    write_json(state.dir / "snapshots.json", snapshots)
    write_json(state.dir / "stats.json", stats)
    write_json(state.dir / "docs.json", docs)
    state.mark("fetched", {"candidates": len(candidates), "carried": len(carried),
                           "failed_sources": [s["source"] for s in stats if not s["ok"]]})


# ---- digest の層 1


def chunks(candidates: list[dict]) -> list[tuple[str, list[dict]]]:
    """面ごとに分け、1 回の呼び出しに収まる大きさ（CHUNK_BYTES）で区切る。戻り値は (機能の ID の頭, 候補)。"""
    out = []
    for surface in digest.SURFACES:
        group = [c for c in candidates if c["surface"] == surface]
        part: list[dict] = []
        size = 0
        for c in group:
            n = len(json.dumps(c, ensure_ascii=False).encode("utf-8"))
            if part and size + n > CHUNK_BYTES:
                out.append((f"{surface}-{len(out) + 1}", part))
                part, size = [], 0
            part.append(c)
            size += n
        if part:
            out.append((f"{surface}-{len(out) + 1}", part))
    return out


LAYER1_FLAGS = ["--permission-mode", "dontAsk", "--allowedTools", "Read,Write,Edit,Glob,Grep",
                "--disallowedTools", "Bash,WebFetch,WebSearch,Task", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                "--setting-sources", "project"]


def layer1_digest_chunk(state: RunState, prefix: str, part: list[dict], docs: dict, date_text: str) -> dict:
    base = state.dir / "layer1" / prefix
    work, input_dir = base / "work", base / "input"
    work.mkdir(parents=True, exist_ok=True)
    write_json(input_dir / "task.json", {"surface": part[0]["surface"], "feature_prefix": prefix, "date": date_text,
                                         "candidates_file": "candidates_1.json"})
    write_json(input_dir / "candidates_1.json", part)
    write_json(input_dir / "doc_index.json", [{"id": k, "title": v["title"], "url": v["url"]} for k, v in docs.items()])
    prompt = (HERE / "layer1-digest.md").read_text(encoding="utf-8") + f"\n\nINPUT={input_dir}\n作業ディレクトリ={work}\n"
    for round_no in range(NEED_ROUNDS + 1):
        if (work / "need.json").exists():
            (work / "need.json").unlink()
        done = run_isolated(HERE / "srt-digest.json", work, input_dir, ["claude", "-p", prompt, *LAYER1_FLAGS])
        (base / f"stdout-{round_no}.txt").write_bytes(done.stdout[-200_000:])
        need = work / "need.json"
        if not need.is_file() or round_no == NEED_ROUNDS:
            break
        try:
            wanted = [d for d in read_json(need).get("docs", []) if d in docs][:NEED_LIMIT]
        except (ValueError, AttributeError):
            break
        if not wanted:
            break
        write_json(input_dir / "docs" / "index.json", [{"id": d, "title": docs[d]["title"], "url": docs[d]["url"]} for d in wanted])
        for n, d in enumerate(wanted):
            write_json(input_dir / "docs" / f"doc-{n + 1}.json", docs[d])
    out = work / "digest.json"
    errors = chunk_errors(out, part)
    if errors:
        # 1 回だけ、違反の一覧を添えて直させる。直らなければ検査の段で止まる（公開しない）。
        fix = prompt + "\n\n## 前回の出力の違反（作業ディレクトリの digest.json を直して書き直す）\n\n" + "\n".join(f"- {e}" for e in errors[:50]) + "\n"
        done = run_isolated(HERE / "srt-digest.json", work, input_dir, ["claude", "-p", fix, *LAYER1_FLAGS])
        (base / "stdout-fix.txt").write_bytes(done.stdout[-200_000:])
    if not out.is_file():
        raise digest.DigestError(f"{prefix}: 層 1 が digest.json を書かなかった")
    try:
        return read_json(out)
    except ValueError as error:
        raise digest.DigestError(f"{prefix}: 層 1 の digest.json が読めない: {error}") from error


def chunk_errors(out: Path, part: list[dict]) -> list[str]:
    """1 つの塊の出力を、その塊の候補だけで検査する。"""
    if not out.is_file():
        return ["digest.json が無い"]
    try:
        got = read_json(out)
    except ValueError as error:
        return [f"JSON として読めない: {error}"]
    if not isinstance(got, dict):
        return ["digest.json がオブジェクトでない"]
    shaped = {"date": "x", "highlights": [], "features": got.get("features", []), "deprecations": got.get("deprecations", []),
              "new_channels": got.get("new_channels", []), "dispositions": got.get("dispositions", {})}
    return digest.validate(shaped, [c["id"] for c in part], fetch.load_sources()["hosts"])


def merge(parts: list[dict], date_text: str) -> dict:
    merged = {"date": date_text, "highlights": [], "features": [], "deprecations": [], "new_channels": [], "dispositions": {}}
    for part in parts:
        for key in ("features", "deprecations", "new_channels"):
            value = part.get(key, [])
            merged[key].extend(value if isinstance(value, list) else [])
        if isinstance(part.get("dispositions"), dict):
            merged["dispositions"].update(part["dispositions"])
    ranked = sorted((f for f in merged["features"] if isinstance(f, dict)), key=lambda f: -int(f.get("importance") or 0))
    labels = digest.SURFACES
    merged["highlights"] = [f"**{f.get('title', '')}**（{labels.get(f.get('surface'), '')}・{f.get('state', '')}）[詳しく](#{f.get('id', '')})"
                            for f in ranked if int(f.get("importance") or 0) >= 3][:HIGHLIGHT_LIMIT]
    return merged


def write_stage(state: RunState, date_text: str) -> None:
    candidates = read_json(state.dir / "candidates.json")
    docs = {d["id"]: d for d in read_json(state.dir / "docs.json")}
    parts = []
    for prefix, part in chunks(candidates):
        try:
            parts.append(layer1_digest_chunk(state, prefix, part, docs, date_text))
        except (digest.DigestError, subprocess.TimeoutExpired) as error:
            # その塊は読み切れなかったとして持ち越す。ほかの面は続ける。
            log(f"{state.run_id}: {error}")
            parts.append({"dispositions": {c["id"]: {"as": "unprocessed", "reason": f"層 1 が終わらなかった: {type(error).__name__}"} for c in part}})
    merged = merge(parts, date_text)
    write_json(state.dir / "digest.json", merged)
    state.mark("written", {"features": len(merged["features"])})


def check_digest(state: RunState) -> list[str]:
    merged = read_json(state.dir / "digest.json")
    candidates = read_json(state.dir / "candidates.json")
    return digest.validate(merged, [c["id"] for c in candidates], fetch.load_sources()["hosts"])


def check_stage(state: RunState, date_text: str) -> list[str]:
    errors = check_digest(state)
    if errors:
        state.data["check_errors"] = errors
        state.mark("check_failed", {"errors": errors[:50]})
        return errors
    merged = read_json(state.dir / "digest.json")
    stats = read_json(state.dir / "stats.json")
    notes = {s["id"]: s.get("coverage_note", "") for s in fetch.load_sources()["sources"]}
    html = digest.render_html(digest.view(merged, stats, state.run_id, notes))
    files = {f"{date_text}/index.html": html, f"{date_text}/digest.json": json.dumps(merged, ensure_ascii=False, indent=1)}
    candidates = {c["id"]: c for c in read_json(state.dir / "candidates.json")}
    unprocessed = [candidates[cid] for cid, d in merged["dispositions"].items() if d.get("as") == "unprocessed" and cid in candidates]
    write_json(state.dir / "manifest.json", {"candidates": len(candidates), "unprocessed": [c["id"] for c in unprocessed],
                                            "stats": stats, "dispositions": merged["dispositions"]})
    write_json(state.dir / "unprocessed.json", unprocessed)
    state.mark("checked", {"date": date_text, "digest_hash": digest.digest_hash(files), "digest_files": files})
    return []


# ---- digest の PR


def pr_body(merged: dict, date_text: str, run_id: str) -> str:
    lines = [f"{date_text} の週次の digest（{run_id}）。キャッチアップ資料の本体は HTML なので、手元で開く:", "",
             "```bash", f"git fetch origin && git switch deep-latest/digest-{date_text} && open {DIGEST_DIR}/{date_text}/index.html", "```", "",
             "## 今週の要点", ""]
    lines += [f"- {h}" for h in merged["highlights"]] or ["- 新しい機能・変更・廃止は見つからなかった（取得の範囲は HTML の「取得」のタブ）"]
    counts = {k: sum(1 for d in merged["dispositions"].values() if d.get("as") == k) for k in digest.DISPOSITIONS}
    lines += ["", "## 候補の扱い", "", f"機能へ {counts['feature']}、まとめた {counts['merged']}、対象外 {counts['excluded']}、持ち越し {counts['unprocessed']}。",
              "", "本文は層 1（隔離した Claude）が書き、形と網羅だけを機械で検査した。内容の正しさは機械で確かめていない。"]
    return "\n".join(lines) + "\n"


def open_digest_pr(state: RunState, run_id: str, files: dict) -> dict:
    """dev-claude に digest の PR を作る。同じ実行のブランチと PR があれば使い直す（冪等）。"""
    date_text = state.output("checked")["date"]
    branch = f"deep-latest/digest-{date_text}"
    clone = state.dir / "pr-clone"
    shutil.rmtree(clone, ignore_errors=True)
    store.git(state.dir, "clone", "-q", "--depth", "1", "--branch", "main", f"https://github.com/{DEV_CLAUDE}.git", "pr-clone")
    remote_branch = store.run_git(clone, "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}")
    if remote_branch.returncode == 0:
        store.git(clone, "fetch", "-q", "--depth", "1", "origin", branch)
        store.git(clone, "checkout", "-q", "-B", branch, "FETCH_HEAD")
    else:
        store.git(clone, "checkout", "-q", "-b", branch)
    for rel, text in files.items():
        target = clone / DIGEST_DIR / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    store.git(clone, "add", "-A")
    if store.run_git(clone, "diff", "--cached", "--quiet").returncode != 0:
        store.git(clone, "commit", "-q", "-m", f"docs(deep-latest): {date_text} の週次の digest を足す")
        store.git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    commit = store.git(clone, "rev-parse", "HEAD")
    listed = subprocess.run(["gh", "pr", "list", "--repo", DEV_CLAUDE, "--head", branch, "--state", "open", "--json", "url"],
                            capture_output=True, timeout=120)
    found = json.loads(listed.stdout.decode("utf-8") or "[]") if listed.returncode == 0 else []
    if found:
        return {"url": found[0]["url"], "commit": commit, "branch": branch}
    body = state.dir / "pr-body.md"
    body.write_text(pr_body(read_json(state.dir / "digest.json"), date_text, run_id), encoding="utf-8")
    made = subprocess.run(["gh", "pr", "create", "--repo", DEV_CLAUDE, "--base", "main", "--head", branch,
                           "--title", f"docs(deep-latest): {date_text} の週次の digest", "--body-file", str(body)], capture_output=True, timeout=120)
    if made.returncode != 0:
        raise store.StoreError("PR を作れない: " + made.stderr.decode("utf-8", "replace").strip()[-300:])
    return {"url": made.stdout.decode("utf-8").strip().splitlines()[-1], "commit": commit, "branch": branch}


def wait_ci(pr_url: str) -> str:
    """CI の完了を待つ。pass / fail / none（CI が無い）/ timeout を返す。"""
    done = subprocess.run(["gh", "pr", "checks", pr_url, "--watch", "--interval", "30"], capture_output=True, timeout=CI_TIMEOUT)
    text = (done.stdout + done.stderr).decode("utf-8", "replace")
    if "no checks reported" in text:
        return "none"
    return "pass" if done.returncode == 0 else "fail"


def run_digest(date_text: str) -> int:
    state = RunState(f"{date_text}-digest")
    if state.done("check_failed"):
        notify("digest の検査で停止", f"{state.run_id}: check-only で中身を確かめる")
        return 3
    try:
        if not state.done("fetched"):
            fetch_stage(state, SOURCES_CLONE)
        if not state.done("written"):
            write_stage(state, date_text)
        if not state.done("checked") and check_stage(state, date_text):
            notify("digest の検査で停止", f"{state.run_id}: 公開しなかった。check-only で中身を確かめる")
            return 3
        published = publish_digest(state, SOURCES_CLONE, lambda run_id, files: open_digest_pr(state, run_id, files))
        if not state.done("ci"):
            try:
                state.mark("ci", wait_ci(published["pr"]["url"]))
            except subprocess.TimeoutExpired:
                state.mark("ci", "timeout")
        notify("digest の PR", f"{state.run_id}: {published['pr']['url']}（CI: {state.output('ci')}）")
        return 0
    except (store.StoreError, digest.DigestError, IsolationError, OSError) as error:
        notify("digest が途中で止まった", f"{state.run_id}: {type(error).__name__}。次の実行で続きから")
        log(f"{state.run_id}: {error}")
        return 1


def check_only(run_id: str) -> int:
    state = RunState(run_id)
    if not (state.dir / "digest.json").is_file():
        print(f"{run_id} に digest.json が無い", file=sys.stderr)
        return 2
    errors = check_digest(state)
    for line in errors:
        print("✗ " + line)
    print("✓ 検査を通った" if not errors else f"✗ {len(errors)} 件の違反。公開しない")
    return 0 if not errors else 3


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
    rd = sub.add_parser("run-digest")
    rd.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    co = sub.add_parser("check-only")
    co.add_argument("run_id")
    args = parser.parse_args()
    try:
        if args.command == "status":
            return status()
        if args.command == "register":
            return register(args.repo)
        if args.command == "run-digest":
            failures = verify_isolation()
            if failures:
                notify("隔離が効いていない", "層 1 を動かさずに止めた。verify-isolation で確かめる")
                return 1
            return run_digest(args.date)
        if args.command == "check-only":
            return check_only(args.run_id)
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
