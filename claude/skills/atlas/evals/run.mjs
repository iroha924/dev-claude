#!/usr/bin/env node
// スキルが「説明から正しい型を選び、通る IR を書けるか」を測る。
//
// test/run.mjs は**出た図**を測る。こちらは**その手前**、LLM が書いた IR を測る。
// 図の美しさは主観なので入れない。入れられるのは、外から見て真偽が決まるものだけ。
//
//   node evals/run.mjs <IR を置いたディレクトリ>
//
// ディレクトリには cases.json の id と同じ名前で、`<id>.json` か `<id>.run<N>.json` を置く。
// 同じ id が複数あれば pass rate を出す。**1 回では判定しない** — 探索的な作業はばらつきが
// 大きく、1 回の比較では effort やモデルの差すら出ない。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readability, ownerCollisions } from '../renderers/shared/scene.mjs';
import { inspect } from '../renderers/shared/inspect.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const COMPILERS = {
  architecture: () => import('../renderers/architecture/compile.mjs'),
  workflow: () => import('../renderers/workflow/compile.mjs'),
  sequence: () => import('../renderers/sequence/compile.mjs'),
  dataflow: () => import('../renderers/dataflow/compile.mjs'),
  lifecycle: () => import('../renderers/lifecycle/compile.mjs'),
  skill: () => import('../renderers/skill/compile.mjs'),
};

const { cases } = JSON.parse(fs.readFileSync(path.join(ROOT, 'evals/cases.json'), 'utf8'));

/** 期待の項目ごとに真偽を返す。**満たさなかった理由を残す** */
function grade(ir, expect, scene) {
  const checks = [];
  const add = (name, ok, detail = '') => checks.push({ name, ok, detail });

  add('型が合っている', ir.type === expect.type, `${ir.type} だった`);
  const nodes = ir.nodes || ir.participants || ir.states || [];
  const edges = ir.edges || ir.messages || ir.transitions || [];

  if (expect.minNodes) add(`ノード ${expect.minNodes} 個以上`, nodes.length >= expect.minNodes, `${nodes.length} 個`);
  if (expect.minParticipants) add(`参加者 ${expect.minParticipants} 人以上`, nodes.length >= expect.minParticipants, `${nodes.length} 人`);
  if (expect.minStates) add(`状態 ${expect.minStates} 個以上`, nodes.length >= expect.minStates, `${nodes.length} 個`);
  if (expect.minMessages) add(`やりとり ${expect.minMessages} 本以上`, edges.length >= expect.minMessages, `${edges.length} 本`);

  if (expect.minIcons) {
    const n = nodes.filter((x) => x.icon).length;
    add(`アイコン ${expect.minIcons} 個以上`, n >= expect.minIcons, `${n} 個`);
  }
  if (expect.requireGroups) add('グループで囲っている', (ir.groups || []).length > 0);
  if (expect.labelsMention) {
    const text = JSON.stringify(ir);
    const missing = expect.labelsMention.filter((w) => !text.includes(w));
    add('求めたワードがラベルに出ている', missing.length === 0, `欠け: ${missing.join(', ')}`);
  }
  if (expect.minLanes) add(`レーン ${expect.minLanes} 本以上`, (ir.lanes || []).length >= expect.minLanes, `${(ir.lanes || []).length} 本`);
  if (expect.requireBackEdge) {
    const col = new Map(nodes.map((x) => [x.id, x.col]));
    add('差し戻しの線がある', edges.some((e) => col.get(e.to) < col.get(e.from)));
  }
  if (expect.requireReturnKind) add('戻りの kind を使っている', edges.some((e) => e.kind === 'return'));
  if (expect.minStages) add(`段 ${expect.minStages} 個以上`, (ir.stages || []).length >= expect.minStages, `${(ir.stages || []).length} 個`);
  if (expect.requireEdgeLabels) {
    const n = edges.filter((e) => e.label).length;
    add('関係にラベルが付いている', n >= Math.ceil(edges.length / 2), `${n}/${edges.length} 本`);
  }
  if (expect.requireInitial) add('initial がある', nodes.some((x) => x.kind === 'initial'));
  if (expect.requireTerminal) add('terminal がある', nodes.some((x) => x.kind === 'terminal'));
  if (expect.requireRecovery) {
    const kind = new Map(nodes.map((x) => [x.id, x.kind]));
    add('失敗から復帰できる', edges.some((e) => kind.get(e.from) === 'failure' && ['active', 'waiting'].includes(kind.get(e.to))));
  }
  if (expect.minDecisions) {
    const n = nodes.filter((x) => x.kind === 'decision').length;
    add(`判断 ${expect.minDecisions} 個以上`, n >= expect.minDecisions, `${n} 個`);
  }
  if (expect.requireStartEnd) {
    add('start と end がある', nodes.some((x) => x.kind === 'start') && nodes.some((x) => x.kind === 'end'));
  }

  add('検証を通る', Boolean(scene), scene ? '' : 'コンパイラに拒否された');
  // IR が通っても、出た図が嘘をついていることがある。test/run.mjs と同じ検査を通す
  if (scene) {
    const flaws = inspect(scene);
    add('幾何に嘘がない', flaws.length === 0, flaws.slice(0, 3).join(' / '));
  }
  return checks;
}

const dir = process.argv[2];
if (!dir) { console.error('使い方: node evals/run.mjs <IR を置いたディレクトリ>'); process.exit(1); }

const files = fs.readdirSync(dir).filter((f) => f.endsWith('.json'));
let total = 0; let passed = 0;

for (const c of cases) {
  const mine = files.filter((f) => f === `${c.id}.json` || f.startsWith(`${c.id}.run`));
  if (!mine.length) { console.log(`- ${c.id}: 出力なし（未実施）`); continue; }
  const results = [];
  for (const f of mine) {
    let ir; let scene = null; let problems = [];
    try { ir = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')); } catch (e) {
      results.push({ file: f, checks: [{ name: 'JSON として読める', ok: false, detail: e.message }] });
      continue;
    }
    const load = COMPILERS[ir.type];
    if (load) {
      const { compile } = await load();
      const r = compile(ir);
      // **CLI と同じ関門を通す。**型ごとの検証だけ見ていると、`atlas validate` が
      // 落とす IR を通過と数える（実測: unreadable-at-fit で落ちるものを合格にしていた）
      if (r.ok) {
        const late = [ownerCollisions(r.scene), readability(r.scene)].filter(Boolean);
        if (late.length) problems = late.map((x) => x.code); else scene = r.scene;
      } else problems = r.problems.map((p) => p.code);
    }
    const checks = grade(ir, c.expect, scene);
    if (problems.length) checks.find((x) => x.name === '検証を通る').detail = problems.join(', ');
    results.push({ file: f, checks });
  }
  const ok = results.filter((r) => r.checks.every((c2) => c2.ok)).length;
  total += results.length; passed += ok;
  console.log(`\n${ok === results.length ? '✓' : '✗'} ${c.id}  ${ok}/${results.length} 回が全項目通過`);
  for (const r of results) {
    const bad = r.checks.filter((x) => !x.ok);
    if (!bad.length) continue;
    console.log(`  ${r.file}: ${bad.map((x) => `${x.name}${x.detail ? `（${x.detail}）` : ''}`).join(' / ')}`);
  }
}

console.log(`\n合計 ${passed}/${total} 回が全項目通過`);
process.exitCode = passed === total ? 0 : 1;
