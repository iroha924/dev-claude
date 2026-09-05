// 作業場所の識別と、関連する束の設定。
//
// なぜリポジトリ名を識別子にしないか: git init していないディレクトリで作業することが多い
// （実測: 作業ディレクトリ 7 件中 3 件が git 管理外）。
// なぜ推論で束ねないか: 実測で、関連する 5 件が macbee-planet と netmarketing の
// 2 つの org にまたがっていた。org でも親ディレクトリでも当たらない。
// 親ディレクトリは特に駄目で、~/Projects に全 9 件が同居していて全部 1 つになる。

import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { execFileSync } from 'node:child_process';

const HOME = os.homedir();

/** git remote を、ホスト差（ssh / https、.git の有無）を吸収した形へ揃える。 */
export function normalizeRemote(url) {
  if (!url) return null;
  const m = String(url).trim().match(/(?:git@|https?:\/\/)([^:/]+)[:/](.+?)(?:\.git)?$/);
  return m ? `${m[1]}/${m[2]}` : null;
}

export function identify(dir) {
  const abs = path.resolve(dir);
  let remote = null;
  try {
    remote = normalizeRemote(execFileSync('git', ['-C', abs, 'remote', 'get-url', 'origin'],
      { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim());
  } catch { /* git が無い、remote が無い。どちらも普通のこと */ }
  const [host, rest] = remote ? [remote.split('/')[0], remote.split('/').slice(1)] : [null, []];
  return {
    ident: remote ? `git:${remote}` : `path:${abs}`,
    identKind: remote ? 'git-remote' : 'abs-path',
    absPath: abs,
    hostOrg: rest.length > 1 ? rest[0] : null,
    repoName: rest.length ? rest[rest.length - 1] : path.basename(abs),
    label: remote ? rest.join('/') : path.basename(abs),
  };
}

// 何のプロジェクトかの手がかり。Claude が中を見るときの入口になる。
const MARKERS = ['package.json', 'pyproject.toml', 'go.mod', 'Cargo.toml', 'Gemfile',
  'dbt_project.yml', 'Dockerfile', 'docker-compose.yml', 'main.tf', 'Chart.yaml',
  'kustomization.yaml', 'next.config.js', 'requirements.txt', 'README.md'];

/** 候補を並べる。~/Projects 配下と、transcript に現れた作業ディレクトリの和。 */
export function candidates(roots = [path.join(HOME, 'Projects')]) {
  const found = new Map();
  const add = (d) => { if (!found.has(d) && fs.existsSync(d) && fs.statSync(d).isDirectory()) found.set(d, true); };

  for (const root of roots) {
    let es = [];
    try { es = fs.readdirSync(root, { withFileTypes: true }); } catch { continue; }
    for (const e of es) if (e.isDirectory() && !e.name.startsWith('.')) add(path.join(root, e.name));
  }
  // 実際に作業した場所。~/Projects の外や git 管理外もここで拾う。
  for (const f of transcriptCwds()) add(f);

  return [...found.keys()].sort().map((d) => ({
    ...identify(d),
    markers: MARKERS.filter((m) => fs.existsSync(path.join(d, m))),
  }));
}

function transcriptCwds() {
  const out = new Set();
  const roots = [path.join(HOME, '.claude', 'projects'), path.join(HOME, '.codex', 'sessions')];
  const walk = (dir, depth = 0) => {
    if (depth > 4) return;
    let es = [];
    try { es = fs.readdirSync(dir, { withFileTypes: true }); } catch { return; }
    for (const e of es) {
      const p = path.join(dir, e.name);
      if (e.isDirectory()) { if (e.name !== 'subagents') walk(p, depth + 1); continue; }
      if (!e.name.endsWith('.jsonl')) continue;
      // 先頭の数行だけ見る。cwd は最初の方に必ず出る。
      let head = '';
      try { head = fs.readFileSync(p, 'utf8').slice(0, 40000); } catch { continue; }
      for (const line of head.split('\n').slice(0, 20)) {
        try {
          const o = JSON.parse(line);
          const cwd = o.cwd || o.payload?.cwd;
          if (cwd) { out.add(cwd); break; }
        } catch { /* 途中で切れた行は飛ばす */ }
      }
    }
  };
  for (const r of roots) walk(r);
  return out;
}
