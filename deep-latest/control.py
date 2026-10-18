#!/usr/bin/env python3
"""deep-latest の週次の制御（層 2）。GitHub Actions から毎時起動し、run の状態を見ながら 1 段ずつ進める。

クラウドのスケジュール済みタスク（層 1）は受け渡し用リポジトリ（deep-latest-exchange）にだけ接続する。
この制御は、クラウドが届いてはいけない操作に届かないこと（S1 の実測の記録）を前提にしている。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import audit  # noqa: E402
import candidates  # noqa: E402
import digest  # noqa: E402
import exchange  # noqa: E402
import fetch  # noqa: E402
import result  # noqa: E402
import state  # noqa: E402
import store  # noqa: E402
import targets  # noqa: E402

JST = timezone(timedelta(hours=9))
DEV_CLAUDE = "iroha924/dev-claude"
DIGEST_DIR = "docs/deep-latest/digest"
CHUNK_BYTES = 300_000
HIGHLIGHT_LIMIT = 10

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


# ---- 外との出入り（テストでは差し替える）


class Ports:
    """制御が外へ出るところ。sources と exchange は clone のパス、github と fire は下の GitHub・Fire（テストでは偽物）。"""

    def __init__(self, sources: Path, exchange_clone: Path, github, fire, now: datetime,
                 sources_remote: str = store.REMOTE, exchange_remote: str = "https://github.com/iroha924/deep-latest-exchange.git",
                 projects: list[dict] | None = None, work: Path | None = None) -> None:
        self.sources, self.exchange, self.github, self.fire, self.now = sources, exchange_clone, github, fire, now
        self.sources_remote, self.exchange_remote = sources_remote, exchange_remote
        # 監査するプロジェクトの登録（deep-latest-control の projects.json）。1 件は repo と、承認した config.json の sha256。
        self.projects = projects if projects is not None else load_projects()
        self.work = work or sources.parent / "work"


def load_projects() -> list[dict]:
    path = HERE / "projects.json"
    return read_json(path) if path.is_file() else []


def project_key(repo: str) -> str:
    return repo.replace("/", "__")


def run_dir(p: Ports, run: state.Run) -> Path:
    return p.sources / "runs" / run.run_id


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def commit_sources(p: Ports, run: state.Run, message: str) -> str:
    """run の状態と run のファイルを、sources の main に 1 commit で push する（制御用 App だけが main を更新できる）。"""
    state.save(run, run_dir(p, run) / "state.json")
    store.git(p.sources, "add", "-A")
    if store.run_git(p.sources, "diff", "--cached", "--quiet").returncode != 0:
        store.git(p.sources, "commit", "-q", "-m", message)
        store.git(p.sources, "push", "-q", "origin", "HEAD:main")
    return store.git(p.sources, "rev-parse", "HEAD")


def snapshots_tree(p: Ports) -> str:
    done = store.run_git(p.sources, "rev-parse", "HEAD:snapshots")
    return done.stdout.decode("utf-8").strip() if done.returncode == 0 else "none"


# ---- digest の段


def fit(candidate: dict) -> dict:
    """1 件で塊の上限を超える候補は、本文と差分を途中までにして印を付ける（全文は資料 full::<ID> として読める）。"""
    if len(json.dumps(candidate, ensure_ascii=False).encode("utf-8")) <= CHUNK_BYTES:
        return candidate
    keep = max(200, CHUNK_BYTES // 4)
    out = dict(candidate, truncated=True)
    for key in ("body", "diff"):
        text = out.get(key) or ""
        if len(text.encode("utf-8")) > keep:
            cut = text.encode("utf-8")[:keep].decode("utf-8", "ignore")
            out[key] = cut + f"\n\n[長すぎるので途中まで。全文は資料 full::{candidate['id']} にある]"
    return out


def chunks(cands: list[dict]) -> list[tuple[str, list[dict]]]:
    """面ごとに分け、CHUNK_BYTES で区切る。戻り値は (機能の ID の頭, 候補)。"""
    out = []
    fitted = [fit(c) for c in cands]
    for surface in digest.SURFACES:
        part, size = [], 0
        for c in (c for c in fitted if c["surface"] == surface):
            n = len(json.dumps(c, ensure_ascii=False).encode("utf-8"))
            if part and size + n > CHUNK_BYTES:
                out.append((f"{surface}-{len(out) + 1}", part))
                part, size = [], 0
            part.append(c)
            size += n
        if part:
            out.append((f"{surface}-{len(out) + 1}", part))
    return out


def with_carried_deprecations(p: Ports, merged: dict, date_text: str) -> dict:
    """前の digest の、期限がまだ来ていない廃止を足す（元のページが変わらなければ候補に出ないので）。"""
    rows = [r for r in store.load_index(p.sources) if r.get("digest_date") != date_text]
    path = p.sources / "digests" / rows[-1]["digest_date"] / "digest.json" if rows else None
    previous = read_json(path) if path and path.is_file() else None
    return dict(merged, deprecations=candidates.add_carried_deprecations(merged["deprecations"], candidates.previous_deprecations(previous, date_text)))


def merge_highlights(got: dict, date_text: str) -> dict:
    """クラウドの digest.json に日付と要点を足す（要点は重要度で制御が選ぶ）。"""
    merged = {"date": date_text, "highlights": [], "features": got.get("features", []), "deprecations": got.get("deprecations", []),
              "new_channels": got.get("new_channels", []), "dispositions": got.get("dispositions", {})}
    ranked = sorted((f for f in merged["features"] if isinstance(f, dict) and isinstance(f.get("importance"), int)), key=lambda f: -f["importance"])
    merged["highlights"] = [f"**{f.get('title', '')}**（{digest.SURFACES.get(f.get('surface'), '')}・{f.get('state', '')}）[詳しく](#{f.get('id', '')})"
                            for f in ranked if f["importance"] >= 3][:HIGHLIGHT_LIMIT]
    return merged


def bodyless(cands: list[dict]) -> list[str]:
    return [c["id"] for c in cands if c.get("change") in ("new", "backfill") and not c.get("body")]


def check_digest(got, cands: list[dict], date_text: str) -> tuple[dict | None, list[str]]:
    if not isinstance(got, dict):
        return None, ["digest.json がオブジェクトでない"]
    # 要点を組み立てる前に形を見る（壊れた形で例外にせず、検査の違反として試行に記録する）。
    wrong = [k for k, kind in (("features", list), ("deprecations", list), ("new_channels", list), ("dispositions", dict))
             if not isinstance(got.get(k), kind)]
    if wrong:
        return None, [f"digest.json の {', '.join(wrong)} の型が違う"]
    try:
        merged = merge_highlights(got, date_text)
        config = fetch.load_sources()
        return merged, digest.validate(merged, [c["id"] for c in cands], config["hosts"], fetch.third_party_hosts(config), bodyless(cands))
    except (TypeError, AttributeError, KeyError, ValueError) as error:
        # 中の項目の型が崩れていると、検査器の途中で例外になる。例外にせず違反として試行に記録する。
        return None, [f"digest.json の形が崩れている（{type(error).__name__}）"]


def digest_inputs(p: Ports, run: state.Run, attempt_id: str) -> tuple[dict, dict]:
    """digest の試行の入力のファイルと manifest。attempt.json は manifest の外（中に manifest の hash を書くため）。"""
    rd = run_dir(p, run)
    cands = read_json(rd / "candidates.json")
    docs = read_json(rd / "docs.json") if (rd / "docs.json").is_file() else []
    for c in cands:
        if fit(c).get("truncated"):
            docs.append({"id": f"full::{c['id']}", "title": f"{c.get('title')}（全文）", "url": c.get("url", ""),
                         "body": "\n\n".join(x for x in (c.get("body"), c.get("diff")) if x)})
    parts = chunks(cands)
    files = {"in/layer1-digest.md": (HERE / "layer1-digest.md").read_bytes(),
             "in/task.json": json.dumps({"date": run.run_id, "chunks": [{"file": f"chunks/{prefix}.json", "surface": part[0]["surface"],
                                                                        "feature_prefix": prefix} for prefix, part in parts]},
                                        ensure_ascii=False).encode("utf-8"),
             "in/docs/index.json": json.dumps([{"id": d["id"], "title": d["title"], "url": d["url"], "file": f"docs/{n}.json"}
                                               for n, d in enumerate(docs)], ensure_ascii=False).encode("utf-8")}
    for prefix, part in parts:
        files[f"in/chunks/{prefix}.json"] = json.dumps(part, ensure_ascii=False).encode("utf-8")
    for n, d in enumerate(docs):
        files[f"in/docs/{n}.json"] = json.dumps(d, ensure_ascii=False).encode("utf-8")
    errors = [a.get("errors") for a in run.attempts("digest_fired", None) if a.get("errors")]
    if errors:
        files["in/check_errors.json"] = json.dumps(errors[-1], ensure_ascii=False).encode("utf-8")
    fixed = run.output("input_fixed")["output"]
    manifest = exchange.input_manifest(files, run.run_id, "digest_fired", None, attempt_id, fixed["fetch_commit"], fixed["snapshots_tree"])
    return files, manifest


def push_input(p: Ports, files: dict, manifest: dict, branch: str, out_branch: str) -> None:
    """入力のブランチを exchange に置く（制御用 App だけが in/** を作れる）。"""
    store.git(p.exchange, "fetch", "-q", "origin", "main")
    store.git(p.exchange, "checkout", "-q", "-B", branch, "origin/main")
    store.git(p.exchange, "rm", "-q", "-r", "--ignore-unmatch", "in")
    attempt = {k: manifest[k] for k in ("run_id", "stage", "project", "attempt_id")}
    attempt.update(input_hash=exchange.manifest_hash(manifest), out_branch=out_branch)
    for rel, data in {**files, "in/attempt.json": json.dumps(attempt, ensure_ascii=False).encode("utf-8")}.items():
        target = p.exchange / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    store.git(p.exchange, "add", "-A")
    store.git(p.exchange, "commit", "-q", "--allow-empty", "-m", f"chore: {branch} の入力")
    store.git(p.exchange, "push", "-q", "-f", "origin", f"HEAD:refs/heads/{branch}")


def fire_attempt(p: Ports, run: state.Run, stage: str, project: str | None, inputs) -> str | None:
    """試行を記録してから入力を置き、/fire で起動する。起動してよくなければ何もしない。"""
    if not run.may_fire(stage, project, p.now):
        return None
    attempt_id = run.new_attempt(stage, project, p.now)
    files, manifest = inputs(attempt_id)
    store.write_json(run_dir(p, run) / "attempts" / f"{stage}-{project or '-'}-{attempt_id}.json", manifest)
    commit_sources(p, run, f"chore(deep-latest): {run.run_id} の {stage} の試行 {attempt_id} を記録する")
    push_input(p, files, manifest, exchange.branch("in", run.run_id, stage, project, attempt_id),
               exchange.branch("out", run.run_id, stage, project, attempt_id))
    ok = p.fire(stage, f"run_id={run.run_id} stage={stage} project={project or '-'} attempt_id={attempt_id} "
                       f"input_branch={exchange.branch('in', run.run_id, stage, project, attempt_id)}")
    run.fired(stage, project, attempt_id, ok)
    return attempt_id


def collect_digest(p: Ports, run: state.Run) -> bool:
    """出力の来た試行を古い順に検査し、通った最初のものを採用する。採用したら True。"""
    cands = read_json(run_dir(p, run) / "candidates.json")
    for attempt in run.attempts("digest_fired", None):
        if attempt.get("checked"):
            continue
        ref = exchange.branch("out", run.run_id, "digest_fired", None, attempt["attempt_id"])
        remote = p.github.exchange_remote()
        if not remote.head(ref):
            continue
        manifest = read_json(run_dir(p, run) / "attempts" / f"digest_fired---{attempt['attempt_id']}.json")
        try:
            sha, listing = exchange.fix_output(remote, ref)
            out = exchange.read_output(remote, sha, "digest", listing)
        except (exchange.ExchangeError, ValueError) as error:
            # 出力そのものの違反だけを検査済みにする（通信の失敗などの例外は、次の起動で読み直す）。
            attempt["checked"] = True
            attempt["errors"] = [str(error)]
            continue
        attempt["checked"] = True
        errors = exchange.check_meta(out["meta"], manifest)
        merged, more = check_digest(out["digest"], cands, run.run_id)
        errors += more
        if errors:
            attempt["errors"] = errors[:50]
            continue
        if run.adopt("digest_fired", None, attempt["attempt_id"], sha):
            store.write_json(run_dir(p, run) / "digest.json", with_carried_deprecations(p, merged, run.run_id))
            return True
    return False


def publish_digest_pr(p: Ports, run: state.Run) -> dict:
    """dev-claude に digest の PR を作る。同じ run の PR が記録にあれば使い直す（2 本作らない）。"""
    files = run.output("digest_checked")["output"]["files"]
    branch = f"deep-latest/digest-{run.run_id}"
    sha = p.github.push_files(DEV_CLAUDE, branch, {f"{DIGEST_DIR}/{rel}": text for rel, text in files.items()},
                              f"docs(deep-latest): {run.run_id} の週次の digest を足す")
    for pr in run.data["prs"]:
        if pr["repo"] == DEV_CLAUDE and pr["branch"] == branch:
            return {"url": pr.get("url"), "number": pr["number"], "sha": sha}
    found = p.github.find_pr(DEV_CLAUDE, branch)
    pr = found or p.github.open_pr(DEV_CLAUDE, branch, f"docs(deep-latest): {run.run_id} の週次の digest",
                                   digest_pr_body(read_json(run_dir(p, run) / "digest.json"), run.run_id))
    if pr["user_id"] != p.github.bot_id:
        raise store.StoreError(f"{branch} の PR を制御用 App 以外が作っている（#{pr['number']}）。手で確かめる")
    run.record_pr(DEV_CLAUDE, pr["number"], pr["user_id"], branch, sha)
    run.data["prs"][-1]["url"] = pr["url"]
    return {"url": pr["url"], "number": pr["number"], "sha": sha}


def digest_pr_body(merged: dict, date_text: str) -> str:
    lines = [f"{date_text} の週次の digest。キャッチアップ資料の本体は HTML（{DIGEST_DIR}/{date_text}/index.html）。", "", "## 今週の要点", ""]
    lines += [f"- {h}" for h in merged["highlights"]] or ["- 新しい機能・変更・廃止は見つからなかった"]
    counts = {k: sum(1 for d in merged["dispositions"].values() if d.get("as") == k) for k in digest.DISPOSITIONS}
    lines += ["", f"候補の扱い: 機能へ {counts['feature']}、まとめた {counts['merged']}、対象外 {counts['excluded']}、持ち越し {counts['unprocessed']}。",
              "", "本文はクラウドの Claude が書き、形と網羅だけを機械で検査した。内容の正しさは機械で確かめていない。"]
    return "\n".join(lines) + "\n"


def record_sources(p: Ports, run: state.Run) -> dict | None:
    """既読を進める。入力を固定したときから snapshots/ が動いていたら、記録せずに最初からやり直す（None）。"""
    if run.needs_rebase(snapshots_tree(p)):
        return None
    rd = run_dir(p, run)
    merged = read_json(rd / "digest.json")
    cands = {c["id"]: c for c in read_json(rd / "candidates.json")}
    for source_id, snap in read_json(rd / "next-snapshots.json").items():
        store.write_json(store.snapshot_path(p.sources, source_id), snap)
    store.write_json(rd / "unprocessed.json", [cands[cid] for cid, d in merged["dispositions"].items() if d.get("as") == "unprocessed" and cid in cands])
    checked = run.output("digest_checked")["output"]
    for rel, text in checked["files"].items():
        target = p.sources / "digests" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    published = run.output("digest_published")["output"]
    row = {"run_id": run.run_id, "digest_date": run.run_id, "digest_hash": checked["digest_hash"], "pr_url": published["url"],
           "digest_commit": published["sha"], "recorded_at": p.now.isoformat()}
    with (p.sources / "index.jsonl").open("a", encoding="utf-8") as index:
        index.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return row


def stalled_candidates(p: Ports, run: state.Run) -> list[dict]:
    """試行が上限まで通らずに閉じた run の候補（既読は進んでいないが、持ち越しで来た候補はここから戻さないと消える）。"""
    return [c for _, cands in stalled_runs(p, run) for c in cands]


def stalled_runs(p: Ports, run: state.Run) -> list[tuple[state.Run, list[dict]]]:
    """閉じた run のうち、まだどの run も候補を持ち越していないもの（一度持ち越したら、以後は戻さない）。"""
    out = []
    for path in sorted((p.sources / "runs").glob("*/state.json")) if (p.sources / "runs").is_dir() else []:
        other = state.load(path)
        closed = other.data.get("closed")
        if other.run_id != run.run_id and closed and not closed.get("carried_by") and (path.parent / "candidates.json").is_file():
            out.append((other, read_json(path.parent / "candidates.json")))
    return out


def last_unprocessed(p: Ports) -> list[dict]:
    rows = store.load_index(p.sources)
    path = p.sources / "runs" / rows[-1]["run_id"] / "unprocessed.json" if rows else None
    return read_json(path) if path and path.is_file() else []


def step_fetch(p: Ports, run: state.Run, fetch_page=None) -> str:
    """取得して前回の snapshot と比べ、候補・資料・集計と、次の snapshot の案を run のファイルに置く（既読はまだ進めない）。"""
    fetch_page = fetch_page or fetch.fetch_page_text
    config = fetch.load_sources()
    hosts = config["hosts"]
    previous = store.load_snapshots(p.sources)
    found, snapshots, stats, docs = [], {}, [], []
    for source in config["sources"]:
        prev = previous.get(source["id"])
        got = fetch.fetch_source(source, hosts, prev)
        before = json.loads(json.dumps(prev)) if prev else None
        cands, snap, stat = fetch.compare(source, got, prev, p.now, fetch_page, hosts)
        if run.data.get("migration") and snap:
            cands += candidates.backfill(source, snap, p.now, fetch_page, hosts, previous=before)
        found.extend(cands)
        stats.append(stat)
        if snap:
            snapshots[source["id"]] = snap
        if got["ok"] and source["kind"] in ("content", "md-dated"):
            docs.extend({"id": f"{source['id']}::{i['id']}", "title": i["title"], "url": i["url"], "body": i["body"]} for i in got["items"])
    current = [candidates.versioned(c) for c in found]
    stalled = stalled_runs(p, run)
    # 取得からやり直す run は、前の取得で閉じた run から持ち越した候補をもう stalled_runs から得られないので、自分の前の候補から戻す。
    before = run_dir(p, run) / "candidates.json"
    kept = [c for c in read_json(before) if c.get("carried")] if before.is_file() else []
    # 本文を取れないまま持ち越した候補は、取り直す（取れないままだと unprocessed が続いて終わらない）。
    carried = fetch.attach_new_page_bodies(kept + last_unprocessed(p) + [c for _, cands in stalled for c in cands], fetch_page, hosts)
    all_candidates = candidates.carry(current, carried)
    for other, _ in stalled:
        other.data["closed"]["carried_by"] = run.run_id
        state.save(other, run_dir(p, other) / "state.json")
    rd = run_dir(p, run)
    for name, value in (("candidates.json", all_candidates), ("docs.json", docs), ("stats.json", stats), ("next-snapshots.json", snapshots)):
        store.write_json(rd / name, value)
    run.mark("fetched", {"candidates": len(all_candidates), "carried": len(all_candidates) - len(current),
                         "failed_sources": [s["source"] for s in stats if not s["ok"]]}, p.now)
    return f"候補 {len(all_candidates)} 件"


def step_digest(p: Ports, run: state.Run, stage: str) -> str:
    """digest の段を 1 つ進める。戻り値は起きたことの短い説明。"""
    rd = run_dir(p, run)
    if stage == "input_fixed":
        run.mark("input_fixed", {"fetch_commit": store.git(p.sources, "rev-parse", "HEAD"), "snapshots_tree": snapshots_tree(p)}, p.now)
        return "入力を固定した"
    if stage == "digest_fired":
        attempt = fire_attempt(p, run, "digest_fired", None, lambda a: digest_inputs(p, run, a))
        if attempt and run.attempts("digest_fired", None)[-1]["status"] in ("fired", "unknown"):
            run.mark("digest_fired", {"attempt": attempt}, p.now)
            return f"digest を起動した（{attempt}）"
        if attempt is None and run.exhausted("digest_fired", None, p.now):
            run.data["closed"] = {"at": p.now.isoformat(), "reason": "digest の起動が上限まで通らなかった"}
            return "digest の起動が上限まで失敗した。候補は次の run へ持ち越す"
        return "digest を起動できなかった"
    if stage == "digest_output":
        if collect_digest(p, run):
            adopted = run.adopted("digest_fired", None)
            run.mark("digest_output", {"attempt": adopted["attempt_id"], "sha": adopted["output_sha"]}, p.now)
            return "digest の出力を採用した"
        if run.exhausted("digest_fired", None, p.now):
            run.data["closed"] = {"at": p.now.isoformat(), "reason": "digest の試行が上限まで通らなかった"}
            return "digest の試行が上限に達した。候補は次の run へ持ち越す"
        attempt = fire_attempt(p, run, "digest_fired", None, lambda a: digest_inputs(p, run, a))
        return f"digest を起動し直した（{attempt}）" if attempt else "digest の出力を待っている"
    if stage == "digest_checked":
        merged = read_json(rd / "digest.json")
        stats = read_json(rd / "stats.json") if (rd / "stats.json").is_file() else []
        notes = {s["id"]: s.get("coverage_note", "") for s in fetch.load_sources()["sources"]}
        html = digest.render_html(digest.view(merged, stats, run.run_id, notes))
        files = {f"{run.run_id}/index.html": html, f"{run.run_id}/digest.json": json.dumps(merged, ensure_ascii=False, indent=1)}
        run.mark("digest_checked", {"digest_hash": digest.digest_hash(files), "files": files}, p.now)
        return "digest の HTML を作った"
    if stage == "digest_published":
        run.mark("digest_published", publish_digest_pr(p, run), p.now)
        return "digest の PR を作った"
    if stage == "sources_recorded":
        row = record_sources(p, run)
        if row is None:
            run.restart()
            run.data.setdefault("restarted", []).append(p.now.isoformat())
            return "既読が入力の固定の後に動いていたので、取得からやり直す"
        run.mark("sources_recorded", {"index": row}, p.now)
        return "既読を進めた"
    raise state.StateError(f"digest の段ではない: {stage}")


# ---- 監査の段


def registered(p: Ports, project: str) -> dict:
    entry = next((e for e in p.projects if project_key(e["repo"]) == project), None)
    if entry is None:
        raise state.StateError(f"{project} は登録されていない")
    return entry


def audit_record_path(p: Ports, project: str) -> Path:
    """既読・監査を終えた位置・全体の突き合わせの日・未決着の提案の記録元（sources/main。制御用 App だけが更新する）。"""
    return p.sources / "audits" / f"{project}.json"


def prepare_base(p: Ports, run: state.Run, project: str) -> dict:
    """対象の main の SHA を固定し、承認した config を確かめ、.git の無い基準のコピーを作る。public のリポジトリは拒む。"""
    entry = run.data["projects"][project]
    if entry.get("base"):
        return entry["base"]
    repo = registered(p, project)["repo"]
    info = p.github.repo_info(repo)
    if info.get("private") is not True:
        raise state.StateError(f"{repo} は public。private の資料が public の PR へ流れうるので監査しない（計画の対象外）")
    sha = p.github.main_sha(repo)
    text = p.github.read_file(repo, sha, result.CONFIG_PATH)
    if text is None:
        raise state.StateError(f"{repo} の main に {result.CONFIG_PATH} が無い")
    result.check_approved(text, registered(p, project)["config_sha256"])
    entry["base"] = {"repo": repo, "sha": sha, "config": result.load_config(text)}
    return entry["base"]


def base_copy(p: Ports, run: state.Run, project: str) -> Path:
    base = run.data["projects"][project]["base"]
    target = p.work / run.run_id / project / f"base-{base['sha'][:12]}"
    if not target.is_dir():
        p.github.archive(base["repo"], base["sha"], target)
    return target


def audit_based(p: Ports, run: state.Run, project: str) -> dict:
    """前回の記録と、対象の main の結果ファイルの既知の ID の採否（PR・コメント・機械向けの節は読まない）。"""
    base = run.data["projects"][project]["base"]
    path = audit_record_path(p, project)
    record = read_json(path) if path.is_file() else None
    known = {x["id"] for x in (record or {}).get("open_proposals", [])}
    latest = result.latest_result(p.github.list_files(base["repo"], base["sha"]))
    md = p.github.read_file(base["repo"], base["sha"], latest) if latest else None
    decisions = result.parse_decisions(md, known_ids=known) if md and known else {}
    rows = store.load_index(p.sources)
    start = result.start_point(record, rows, datetime.strptime(run.run_id, "%Y-%m-%d").date(), base["config"]["hosts"])
    return {"record": record, "decisions": decisions, "start": start}


def audit_inputs(p: Ports, run: state.Run, project: str, attempt_id: str) -> tuple[dict, dict]:
    base = run.data["projects"][project]["base"]
    copy = base_copy(p, run, project)
    based = audit_based(p, run, project)
    names = [f.relative_to(copy).as_posix() for f in sorted(copy.rglob("*")) if f.is_file() and not f.is_symlink()]
    def text(path):
        f = copy / str(path)
        return f.read_text(encoding="utf-8", errors="replace") if f.is_file() else None
    files = {"in/layer1-audit.md": (HERE / "layer1-audit.md").read_bytes(),
             "in/task.json": json.dumps({"repo": base["repo"], "hosts": base["config"]["hosts"], "allow": base["config"]["allow"],
                                         "markdown_body": base["config"]["markdown_body"], "full_hosts": based["start"]["full_hosts"],
                                         "today": run.run_id}, ensure_ascii=False).encode("utf-8"),
             "in/targets.json": json.dumps(targets.classify(names, text), ensure_ascii=False).encode("utf-8"),
             "in/previous.json": json.dumps({"open_proposals": (based["record"] or {}).get("open_proposals", []), "decisions": based["decisions"]},
                                            ensure_ascii=False).encode("utf-8")}
    digests = []
    for run_id in based["start"]["digests"]:
        row = next(r for r in store.load_index(p.sources) if r["run_id"] == run_id)
        path = p.sources / "digests" / row["digest_date"] / "digest.json"
        if path.is_file():
            files[f"in/digests/{run_id}.json"] = path.read_bytes()
            digests.append(run_id)
    files["in/digests/index.json"] = json.dumps(digests).encode("utf-8")
    for name in names:
        files[f"in/repo/{name}"] = (copy / name).read_bytes()
    errors = [a.get("errors") for a in run.attempts("audit_fired", project) if a.get("errors")]
    if errors:
        files["in/check_errors.json"] = json.dumps(errors[-1], ensure_ascii=False).encode("utf-8")
    manifest = exchange.input_manifest(files, run.run_id, "audit_fired", project, attempt_id, base["sha"], snapshots_tree(p))
    return files, manifest


def build_proposals(out: dict, based: dict, today: str) -> tuple[list[dict], list[dict], list[str]]:
    """層 1 の提案に ID を振り、前回の未決着と合わせる。戻り値は (結果ファイルに載せる提案, 次へ持ち越す提案, 違反)。"""
    new = []
    for n, prop in enumerate(out["proposals"], 1):
        new.append(dict(prop, id=f"DL-{today}-{n}", key=result.proposal_key(prop["file"], prop["target"], prop["problem"]), first_seen=today))
    previous = [dict(x) for x in (based["record"] or {}).get("open_proposals", [])]
    decided = {pid for pid, d in based["decisions"].items() if d.get("decision") in ("棄却", "延期")} | \
        {x["id"] for x in previous if x.get("decision") in ("棄却", "延期")}
    # 棄却・延期した提案は、層 1 が「反映済み・不要」と言っても記録から外さない（同じキーの実装を止めるため）。
    resolved = {r["id"] for r in out["rechecked"] if isinstance(r, dict) and r.get("state") in ("implemented", "obsolete")} - decided
    previous = [x for x in previous if x["id"] not in resolved]
    carried, suppressed = result.carry_proposals(previous, based["decisions"], new, datetime.strptime(today, "%Y-%m-%d").date())
    implemented_now = {x["key"] for x in new if x.get("implemented")}
    errors = [f"{x['id']} は持ち主が{x.get('decision')}したのに実装した" for x in suppressed if x.get("key") in implemented_now]
    new_keys = {x["key"] for x in new}
    for x in carried:
        if x["key"] not in new_keys:
            x["implemented"] = False
            x["reason_not_implemented"] = x.get("reason_not_implemented") or "前の回からの持ち越し"
    shown = [x for x in carried if x not in suppressed]
    for x in shown:
        x["decision_line"] = ""
    keep = ("id", "key", "file", "target", "problem", "change", "implemented", "reason_not_implemented", "first_seen", "decision", "until")
    return shown, [{k: x.get(k) for k in keep} for x in carried], errors


def collect_audit(p: Ports, run: state.Run, project: str) -> bool:
    """出力の来た試行を古い順に検査する。パスを書く前に検査し、基準のコピーへ当てて audit.check を掛け、通った最初のものを採用する。"""
    base = run.data["projects"][project]["base"]
    for attempt in run.attempts("audit_fired", project):
        if attempt.get("checked"):
            continue
        ref = exchange.branch("out", run.run_id, "audit_fired", project, attempt["attempt_id"])
        remote = p.github.exchange_remote()
        if not remote.head(ref):
            continue
        manifest = read_json(run_dir(p, run) / "attempts" / f"audit_fired-{project}-{attempt['attempt_id']}.json")
        try:
            sha, listing = exchange.fix_output(remote, ref)
            out = exchange.read_output(remote, sha, "audit", listing)
            decision = audit.validate_output(out["decision"])
        except (exchange.ExchangeError, ValueError) as error:
            attempt["checked"] = True
            attempt["errors"] = [str(error)]
            continue
        attempt["checked"] = True
        copy = base_copy(p, run, project)
        errors = exchange.check_meta(out["meta"], manifest) + exchange.check_paths(sorted(out["files"]), copy)
        if not errors:
            work = p.work / run.run_id / project / f"work-{attempt['attempt_id']}"
            shutil.rmtree(work, ignore_errors=True)
            shutil.copytree(copy, work, symlinks=True)
            for rel, data in out["files"].items():
                (work / rel).parent.mkdir(parents=True, exist_ok=True)
                (work / rel).write_bytes(data)
            changes, check_errors = audit.check(copy, work, base["config"])
            errors += check_errors
            implemented = {x["file"] for x in decision["proposals"] if x.get("implemented")}
            errors += [f"{rel}: 実装した提案に無い変更" for rel in changes if rel not in implemented]
            errors += [f"{rel}: 実装したと言うのに変更が無い" for rel in implemented if rel not in changes]
            _, _, proposal_errors = build_proposals(decision, audit_based(p, run, project), run.run_id)
            errors += proposal_errors
        if errors:
            attempt["errors"] = errors[:50]
            continue
        if run.adopt("audit_fired", project, attempt["attempt_id"], sha):
            folder = run_dir(p, run) / "audit" / project
            store.write_json(folder / "decision.json", decision)
            store.write_json(folder / "changes.json", {rel: out["files"][rel].decode("utf-8") for rel in changes})
            return True
    return False


def step_audit(p: Ports, run: state.Run, stage: str, project: str) -> str:
    """監査の段を 1 つ進める。"""
    folder = run_dir(p, run) / "audit" / project
    if stage == "audit_fired":
        prepare_base(p, run, project)
        attempt = fire_attempt(p, run, "audit_fired", project, lambda a: audit_inputs(p, run, project, a))
        if attempt and run.attempts("audit_fired", project)[-1]["status"] in ("fired", "unknown"):
            run.mark("audit_fired", {"attempt": attempt, "base": run.data["projects"][project]["base"]["sha"]}, p.now, project)
            return f"{project} の監査を起動した（{attempt}）"
        if attempt is None and run.exhausted("audit_fired", project, p.now):
            run.mark("audit_published", {"skipped": "監査の起動が上限まで通らなかった"}, p.now, project)
            return f"{project} の監査の起動が上限まで失敗した。この週は飛ばす"
        return f"{project} の監査を起動できなかった"
    if stage == "audit_output":
        if collect_audit(p, run, project):
            adopted = run.adopted("audit_fired", project)
            run.mark("audit_output", {"attempt": adopted["attempt_id"], "sha": adopted["output_sha"]}, p.now, project)
            return f"{project} の監査の出力を採用した"
        if run.exhausted("audit_fired", project, p.now):
            for later in ("audit_output", "audit_checked"):
                run.mark(later, {"skipped": True}, p.now, project)
            run.mark("audit_published", {"skipped": "監査の試行が上限まで通らなかった"}, p.now, project)
            return f"{project} の監査の試行が上限に達した。この週は飛ばす"
        attempt = fire_attempt(p, run, "audit_fired", project, lambda a: audit_inputs(p, run, project, a))
        return f"{project} の監査を起動し直した（{attempt}）" if attempt else f"{project} の監査の出力を待っている"
    if stage == "audit_checked":
        base = run.data["projects"][project]["base"]
        based = audit_based(p, run, project)
        decision = read_json(folder / "decision.json")
        changes = read_json(folder / "changes.json")
        shown, carried, _ = build_proposals(decision, based, run.run_id)
        hosts = base["config"]["hosts"]
        previous_full = (based["record"] or {}).get("full_done", {})
        digests = based["start"]["digests"]
        record = {"run_id": run.run_id, "audited_commit": base["sha"],
                  "digest_seen": {"run_id": digests[-1]} if digests else (based["record"] or {}).get("digest_seen", {}),
                  "full_done": {h: (run.run_id if h in based["start"]["full_hosts"] else previous_full.get(h)) for h in hosts},
                  "open_proposals": carried}
        meta = {"date": run.run_id, "repo": base["repo"], "branch": "main", "commit": base["sha"], "hosts": hosts,
                "full_hosts": based["start"]["full_hosts"], "digests": digests}
        text = audit.render_result(decision, shown, {rel: "modified" for rel in changes}, result.render_record(record), meta)
        (folder / "result.md").write_text(text, encoding="utf-8")
        store.write_json(folder / "record.json", record)
        run.mark("audit_checked", {"changes": sorted(changes), "proposals": len(shown)}, p.now, project)
        return f"{project} の結果ファイルを作った"
    if stage == "audit_published":
        base = run.data["projects"][project]["base"]
        if p.github.main_sha(base["repo"]) != base["sha"]:
            run.restart_project(project)
            return f"{project} の main が動いたので、監査を最初からやり直す"
        changes = read_json(folder / "changes.json")
        branch = f"deep-latest/{run.run_id}"
        files = dict(changes, **{f"{result.RESULT_DIR}/{run.run_id}-result.md": (folder / "result.md").read_text(encoding="utf-8")})
        sha = p.github.push_files(base["repo"], branch, files, f"chore(deep-latest): {run.run_id} の監査の結果", base["sha"])
        pr = next((x for x in run.data["prs"] if x["repo"] == base["repo"] and x["branch"] == branch), None)
        if pr is None:
            found = p.github.find_pr(base["repo"], branch)
            made = found or p.github.open_pr(base["repo"], branch, f"chore(deep-latest): {run.run_id} の監査",
                                            f"deep-latest の監査（{run.run_id}）。結果と提案は `{result.RESULT_DIR}/{run.run_id}-result.md`。"
                                            "採否は merge の後に main の結果ファイルに書く。\n")
            if made["user_id"] != p.github.bot_id:
                raise store.StoreError(f"{branch} の PR を制御用 App 以外が作っている（#{made['number']}）。手で確かめる")
            run.record_pr(base["repo"], made["number"], made["user_id"], branch, sha)
            run.data["prs"][-1]["url"] = made["url"]
            pr = run.data["prs"][-1]
        store.write_json(audit_record_path(p, project), read_json(folder / "record.json"))
        run.mark("audit_published", {"url": pr.get("url"), "number": pr["number"], "sha": sha}, p.now, project)
        return f"{project} の監査の PR を作った"
    raise state.StateError(f"監査の段ではない: {stage}")


# ---- 本番の口（GitHub の REST と /fire）


class GitHub:
    """制御用 App のトークン（環境変数 GH_TOKEN）で gh api を呼ぶ。トークンは引数に書かない。"""

    def __init__(self, app_slug: str) -> None:
        self.bot_id = self.api(f"users/{app_slug}[bot]")["id"]

    def api(self, path: str, method: str = "GET", body: dict | None = None, missing_ok: bool = False):
        args = ["gh", "api", "-X", method, path, "-H", "Accept: application/vnd.github+json"]
        done = subprocess.run(args + (["--input", "-"] if body is not None else []), capture_output=True, timeout=300,
                              input=json.dumps(body).encode("utf-8") if body is not None else None)
        if done.returncode != 0:
            if missing_ok and b"HTTP 404" in done.stderr:
                return None
            raise store.StoreError(f"gh api {method} {path} が失敗した: " + done.stderr.decode("utf-8", "replace").strip()[-300:])
        return json.loads(done.stdout.decode("utf-8") or "null")

    def exchange_remote(self):
        return exchange.GitHubRemote("iroha924/deep-latest-exchange", self.api)

    def repo_info(self, repo: str) -> dict:
        return self.api(f"repos/{repo}")

    def actions_permissions(self, repo: str) -> dict:
        return self.api(f"repos/{repo}/actions/permissions")

    def main_sha(self, repo: str) -> str:
        return self.api(f"repos/{repo}/git/ref/heads/main")["object"]["sha"]

    def list_files(self, repo: str, sha: str) -> list[str]:
        got = self.api(f"repos/{repo}/git/trees/{sha}?recursive=1")
        if got.get("truncated"):
            raise store.StoreError(f"{repo} の木の一覧が切り詰められた")
        return [e["path"] for e in got["tree"] if e["type"] == "blob"]

    def read_file(self, repo: str, sha: str, path: str) -> str | None:
        import base64
        got = self.api(f"repos/{repo}/contents/{path}?ref={sha}", missing_ok=True)
        return base64.b64decode(got["content"]).decode("utf-8") if got and got.get("encoding") == "base64" else None

    def archive(self, repo: str, sha: str, dest: Path) -> None:
        dest.mkdir(parents=True)
        tar = subprocess.run(["gh", "api", f"repos/{repo}/tarball/{sha}"], capture_output=True, timeout=600)
        if tar.returncode != 0:
            raise store.StoreError(f"{repo} の tarball を取れない")
        subprocess.run(["tar", "-xz", "--strip-components", "1", "--no-same-owner", "-C", str(dest)], input=tar.stdout, check=True, timeout=600)

    def push_files(self, repo: str, branch: str, files: dict, message: str, base_sha: str | None = None) -> str:
        """base_sha（無ければ main）の上に files を書いた commit を作り、branch をそこへ向ける（Git Data API。clone しない）。"""
        parent = base_sha or self.main_sha(repo)
        base_tree = self.api(f"repos/{repo}/git/commits/{parent}")["tree"]["sha"]
        tree = [{"path": path, "mode": "100644", "type": "blob", "content": text} for path, text in sorted(files.items())]
        new_tree = self.api(f"repos/{repo}/git/trees", "POST", {"base_tree": base_tree, "tree": tree})["sha"]
        current = self.api(f"repos/{repo}/git/ref/heads/{branch}", missing_ok=True)
        if current:
            head = self.api(f"repos/{repo}/git/commits/{current['object']['sha']}")
            if head["tree"]["sha"] == new_tree and [x["sha"] for x in head["parents"]] == [parent]:
                return head["sha"]
        commit = self.api(f"repos/{repo}/git/commits", "POST", {"message": message, "tree": new_tree, "parents": [parent]})["sha"]
        if current:
            self.api(f"repos/{repo}/git/refs/heads/{branch}", "PATCH", {"sha": commit, "force": True})
        else:
            self.api(f"repos/{repo}/git/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": commit})
        return commit

    def find_pr(self, repo: str, branch: str) -> dict | None:
        owner = repo.split("/")[0]
        got = self.api(f"repos/{repo}/pulls?state=open&head={owner}:{branch}")
        return {"number": got[0]["number"], "url": got[0]["html_url"], "user_id": got[0]["user"]["id"]} if got else None

    def open_pr(self, repo: str, branch: str, title: str, body: str) -> dict:
        got = self.api(f"repos/{repo}/pulls", "POST", {"title": title, "head": branch, "base": "main", "body": body})
        return {"number": got["number"], "url": got["html_url"], "user_id": got["user"]["id"]}

    def issue(self, repo: str, title: str, body: str) -> None:
        self.api(f"repos/{repo}/issues", "POST", {"title": title, "body": body})


def fire(stage: str, text: str) -> bool | None:
    """スケジュール済みタスクを /fire で起動する。True は起動した、False は断られた、None は起動したか分からない。
    URL とトークンは環境変数（digest と監査で別のタスク）。トークンは引数にもログにも書かない。"""
    import urllib.error
    import urllib.request
    kind = "DIGEST" if stage.startswith("digest") else "AUDIT"
    request = urllib.request.Request(os.environ[f"DEEP_LATEST_FIRE_{kind}_URL"], method="POST",
                                     data=json.dumps({"text": text}).encode("utf-8"),
                                     headers={"Authorization": "Bearer " + os.environ[f"DEEP_LATEST_FIRE_{kind}_TOKEN"],
                                              "anthropic-beta": "experimental-cc-routine-2026-04-01", "anthropic-version": "2023-06-01",
                                              "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return 200 <= response.status < 300
    except urllib.error.HTTPError as error:
        return None if error.code >= 500 or error.code == 429 else False
    except (urllib.error.URLError, TimeoutError):
        return None


# ---- 1 回の起動


def week_run_id(now: datetime) -> str:
    """その日本時間の週の月曜の日付。月曜 9:00 より前は前の週。"""
    local = now.astimezone(JST)
    monday = (local - timedelta(days=local.weekday())).replace(hour=9, minute=0, second=0, microsecond=0)
    return (monday if local >= monday else monday - timedelta(days=7)).date().isoformat()


def advance(p: Ports, budget: timedelta = timedelta(minutes=45)) -> list[str]:
    """終わっていない run を古い順に、進めなくなるまで進める。無ければ、その週の run を作る。戻り値は起きたことの一覧。"""
    log = []
    if hasattr(p.github, "actions_permissions"):
        problems = exchange.check_settings(p.github.repo_info("iroha924/deep-latest-exchange"), p.github.actions_permissions("iroha924/deep-latest-exchange"))
        if problems:
            p.github.issue(DEV_CLAUDE, "deep-latest: 受け渡し用リポジトリの設定が変わった", "\n".join(f"- {x}" for x in problems) + "\n")
            return problems
    started = datetime.now(timezone.utc)
    runs = state.pending(p.sources / "runs")
    week = week_run_id(p.now)
    if not runs and not (p.sources / "runs" / week / "state.json").is_file():
        run = state.Run.new(week, [project_key(e["repo"]) for e in p.projects], p.now)
        if not store.load_index(p.sources):
            run.data["migration"] = True
        commit_sources(p, run, f"chore(deep-latest): {week} の run を始める")
        runs = [run]
    for run in runs:
        while datetime.now(timezone.utc) - started < budget:
            step = run.next_step()
            if step is None:
                break
            stage, project = step
            before = json.dumps(run.data, sort_keys=True)
            try:
                if stage == "fetched":
                    message = step_fetch(p, run)
                elif project is None:
                    message = step_digest(p, run, stage)
                else:
                    message = step_audit(p, run, stage, project)
            except (state.StateError, store.StoreError, exchange.ExchangeError) as error:
                message = f"止まった: {error}"
                run.data.setdefault("errors", []).append({"at": p.now.isoformat(), "stage": stage, "project": project, "error": str(error)[:500]})
            log.append(f"{run.run_id} {stage} {project or ''}: {message}")
            commit_sources(p, run, f"chore(deep-latest): {run.run_id} の {stage} {project or ''}")
            if json.dumps(run.data, sort_keys=True) == before or run.next_step() == step or run.data.get("closed"):
                break
        problems = [x for x in run.overdue(p.now) if x not in run.data.get("issued", [])]
        if problems:
            p.github.issue(DEV_CLAUDE, f"deep-latest: {run.run_id} が期限を過ぎた", state.issue_body(run, problems))
            run.data.setdefault("issued", []).extend(problems)
            commit_sources(p, run, f"chore(deep-latest): {run.run_id} の期限の超過を知らせた")
        if not run.complete():
            break
    return log


# ---- ルールセットの照合

APP_ID = 5369770
# (リポジトリ, 対象の ref, 規則の種類の集合, bypass の App の ID の集合)。計画の「ルールセット」の節。タグは対象外（記録節）。
EXPECTED_RULESETS = [
    ("dev-claude", "~DEFAULT_BRANCH", {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}, set()),
    ("dev-codex", "~DEFAULT_BRANCH", {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}, set()),
    ("dev-claude", "refs/heads/deep-latest/**", {"creation", "update", "deletion"}, {APP_ID}),
    ("deep-latest-sources", "~DEFAULT_BRANCH", {"update"}, {APP_ID}),
    ("deep-latest-sources", "~DEFAULT_BRANCH", {"deletion", "non_fast_forward"}, set()),
    ("deep-latest-exchange", "refs/heads/in/**", {"creation", "update", "deletion"}, {APP_ID}),
    ("deep-latest-exchange", "~DEFAULT_BRANCH", {"deletion", "non_fast_forward"}, set()),
]


def ruleset_summary(api, repo: str) -> list[tuple[str, frozenset, frozenset, str]]:
    out = []
    for item in api(f"repos/iroha924/{repo}/rulesets"):
        detail = api(f"repos/iroha924/{repo}/rulesets/{item['id']}")
        refs = detail.get("conditions", {}).get("ref_name", {}).get("include", [])
        bypass = frozenset(b["actor_id"] for b in detail.get("bypass_actors", []) if b.get("actor_type") == "Integration")
        other = [b for b in detail.get("bypass_actors", []) if b.get("actor_type") != "Integration"]
        for ref in refs:
            out.append((ref, frozenset(r["type"] for r in detail.get("rules", [])), bypass if not other else frozenset({"他の主体"}),
                        detail.get("enforcement")))
    return out


def check_rulesets(api) -> list[str]:
    """期待するルールセット（有効、規則の種類、bypass は期待どおりの App だけ）が揃っているか。外れた項目を返す。"""
    problems = []
    cache = {}
    for repo, ref, rules, bypass in EXPECTED_RULESETS:
        found = cache.setdefault(repo, ruleset_summary(api, repo))
        if not any(r == ref and rules <= kinds and set(by) == bypass and enforcement == "active" for r, kinds, by, enforcement in found):
            problems.append(f"{repo} の {ref}: {sorted(rules)}（bypass {sorted(bypass) or 'なし'}）のルールセットが無い")
    return problems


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
        for project in run.project_order():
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
    adv = sub.add_parser("advance", help="制御の workflow から呼ぶ。終わっていない run を進める")
    adv.add_argument("--workdir", default="work")
    sub.add_parser("check-rulesets", help="ルールセットが計画どおりかを確かめる（gh の認証で読む）")
    st = sub.add_parser("status", help="run の状態を見せる")
    st.add_argument("--sources", default=str(Path.home() / "Library" / "Caches" / "deep-latest" / "deep-latest-sources"))
    st.add_argument("--limit", type=int, default=5)
    args = parser.parse_args(argv)
    if args.command == "probe-record":
        return probe_record(args)
    if args.command == "status":
        return status(args)
    if args.command == "check-rulesets":
        def api(path):
            done = subprocess.run(["gh", "api", path], capture_output=True, timeout=120)
            if done.returncode != 0:
                raise store.StoreError(f"gh api {path} が失敗した")
            return json.loads(done.stdout.decode("utf-8"))
        problems = check_rulesets(api)
        for line in problems:
            print("✗ " + line)
        print("✓ ルールセットは計画どおり" if not problems else f"✗ {len(problems)} 件が計画と違う")
        return 0 if not problems else 1
    if args.command == "advance":
        workdir = Path(args.workdir)
        sources, exch = workdir / "sources", workdir / "exchange"
        store.sync(sources)
        store.sync(exch, "https://github.com/iroha924/deep-latest-exchange.git")
        ports = Ports(sources, exch, GitHub(os.environ["DEEP_LATEST_APP_SLUG"]), fire, datetime.now(timezone.utc), work=workdir / "work")
        for line in advance(ports):
            print(line)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
