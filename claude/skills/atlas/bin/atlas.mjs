#!/usr/bin/env node
// atlas の CLI。レンダリングは Node 標準ライブラリと同梱ファイルだけで動く。
// npm install が要るのは scripts/build-icons.mjs（アイコンの取り込み）だけ。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { toSvg } from '../renderers/shared/scene.mjs';
import { search } from '../renderers/shared/icons.mjs';
import { cssVariables } from '../renderers/shared/palette.mjs';
import { toExcalidraw } from '../renderers/shared/excalidraw.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const COMPILERS = {
  architecture: () => import('../renderers/architecture/compile.mjs'),
  workflow: () => import('../renderers/workflow/compile.mjs'),
  sequence: () => import('../renderers/sequence/compile.mjs'),
  dataflow: () => import('../renderers/dataflow/compile.mjs'),
  lifecycle: () => import('../renderers/lifecycle/compile.mjs'),
  skill: () => import('../renderers/skill/compile.mjs'),
};

function usage() {
  return `使い方:
  atlas validate <type> <input.json> [--json]     検証だけ行う。診断を返す
  atlas render   <type> <input.json> <out.html>   検証を通ったものだけを描く
  atlas export   <type> <input.json> <out.excalidraw>   excalidraw.com で開いて手で直せる形
  atlas icons    <語> [--provider aws|azure|gcp|logo] [--json]
  atlas doctor

型: ${Object.keys(COMPILERS).join(', ')}`;
}

const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));

function readIr(type, file) {
  let ir;
  try {
    ir = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    return { error: { code: 'input/json-parse', message: `JSON として読めない: ${e.message}`, supportedFixes: ['構文を直して再実行する'] } };
  }
  if (ir.type && ir.type !== type) {
    return { error: { code: 'input/type-mismatch', message: `ファイルの type は "${ir.type}" だが "${type}" として渡された。`, supportedFixes: [`atlas ${type === ir.type ? type : ir.type} として実行する`] } };
  }
  const collection = { sequence: 'participants', lifecycle: 'states' }[type] || 'nodes';
  for (const [field, want] of [['meta', 'object'], [collection, 'array']]) {
    const v = ir[field];
    const ok = want === 'array' ? Array.isArray(v) : v && typeof v === 'object' && !Array.isArray(v);
    if (!ok) return { error: { code: 'input/shape', message: `"${field}" が ${want} でない。`, supportedFixes: [`${field} を ${want} で書く`] } };
  }
  if (!ir.meta.title) return { error: { code: 'input/shape', message: 'meta.title がない。', supportedFixes: ['meta.title を書く'] } };
  for (const n of ir[collection]) {
    if (!n.id || !n.label) return { error: { code: 'input/shape', message: `${collection} の要素に id と label が要る: ${JSON.stringify(n).slice(0, 80)}`, supportedFixes: ['id と label を書く'] } };
    if (type === 'architecture' && (!Array.isArray(n.pos) || n.pos.length !== 2 || !n.pos.every(Number.isFinite))) {
      return { error: { code: 'input/shape', message: `"${n.id}" の pos が [x, y] の有限な数でない。`, supportedFixes: ['pos を [x, y] で書く'] } };
    }
  }
  return { ir };
}

async function runCompile(type, file) {
  const load = COMPILERS[type];
  if (!load) return { ok: false, problems: [{ code: 'input/unknown-type', message: `型 "${type}" は未対応。使えるのは ${Object.keys(COMPILERS).join(', ')}。`, supportedFixes: ['対応している型を指定する'] }] };
  const { ir, error } = readIr(type, file);
  if (error) return { ok: false, problems: [error] };
  const { compile } = await load();
  return compile(ir);
}

function report(result, json) {
  if (json) { console.log(JSON.stringify(result.ok ? { ok: true } : { ok: false, problems: result.problems }, null, 2)); return; }
  if (result.ok) { console.log('検証を通過した。'); return; }
  console.error(`${result.problems.length} 件の問題がある。`);
  for (const p of result.problems) {
    console.error(`\n[${p.code}] ${p.message}`);
    if (p.subject) console.error(`  対象: ${JSON.stringify(p.subject)}`);
    for (const f of p.supportedFixes || []) console.error(`  直し方: ${f}`);
  }
}

async function main() {
  const [command, ...rest] = process.argv.slice(2);
  const json = rest.includes('--json');
  const positional = rest.filter((a) => !a.startsWith('--'));

  if (!command || command === 'help' || command === '--help') { console.log(usage()); return; }

  if (command === 'icons') {
    const providerFlag = rest.indexOf('--provider');
    const provider = providerFlag >= 0 ? rest[providerFlag + 1] : undefined;
    const hits = search(positional[0] || '', { limit: 8, provider });
    if (json) { console.log(JSON.stringify(hits, null, 2)); return; }
    if (!hits.length) { console.log('該当なし。別の語で引く。'); return; }
    for (const h of hits) console.log(`${h.id.padEnd(46)} ${h.title}${h.aliases ? `  (${h.aliases.join(', ')})` : ''}`);
    return;
  }

  if (command === 'doctor') {
    const checks = [
      ['アイコン索引', fs.existsSync(path.join(ROOT, 'icons/index.json'))],
      ['テンプレート', fs.existsSync(path.join(ROOT, 'assets/template.html'))],
      ['rough.js', fs.existsSync(path.join(ROOT, 'renderers/shared/rough.mjs'))],
      ...Object.keys(COMPILERS).map((t) => [`${t} コンパイラ`, fs.existsSync(path.join(ROOT, `renderers/${t}/compile.mjs`))]),
    ];
    for (const [name, ok] of checks) console.log(`${ok ? '✓' : '✗'} ${name}`);
    if (checks.some(([, ok]) => !ok)) process.exitCode = 1;
    return;
  }

  if (command === 'validate') {
    const [type, input] = positional;
    if (!type || !input) { console.error(usage()); process.exitCode = 1; return; }
    const result = await runCompile(type, input);
    report(result, json);
    if (!result.ok) process.exitCode = 1;
    return;
  }

  if (command === 'export') {
    const [type, input, output] = positional;
    if (!type || !input || !output) { console.error(usage()); process.exitCode = 1; return; }
    const result = await runCompile(type, input);
    if (!result.ok) { report(result, json); process.exitCode = 1; return; }
    const doc = toExcalidraw(result.scene);
    fs.writeFileSync(output, `${JSON.stringify(doc)}\n`);
    const out = { ok: true, output: path.resolve(output), elements: doc.elements.length, files: Object.keys(doc.files).length, bytes: fs.statSync(output).size };
    console.log(json ? JSON.stringify(out, null, 2) : `${out.output}  要素 ${out.elements} / 画像 ${out.files}  ${(out.bytes / 1024).toFixed(0)}KB`);
    return;
  }

  if (command === 'render') {
    const [type, input, output] = positional;
    if (!type || !input || !output) { console.error(usage()); process.exitCode = 1; return; }
    const result = await runCompile(type, input);
    if (!result.ok) { report(result, json); process.exitCode = 1; return; }
    const { scene } = result;
    const html = fs.readFileSync(path.join(ROOT, 'assets/template.html'), 'utf8')
      .replace('__PALETTE__', () => cssVariables())
      .replaceAll('__TITLE__', () => esc(scene.meta.title))
      .replace('__SUBTITLE__', () => esc(scene.meta.subtitle || ''))
      .replace('__SVG__', () => toSvg(scene))
      .replace('__SEMANTICS__', () => JSON.stringify({ ...scene.semantics, viewBox: scene.meta.viewBox }).replace(/</g, '\\u003c'));
    if (html.includes('__TITLE__') || html.includes('__SVG__') || html.includes('__SEMANTICS__') || html.includes('__PALETTE__')) {
      console.error('テンプレートの差し込みが残っている。');
      process.exitCode = 1; return;
    }
    fs.writeFileSync(output, html);
    const out = { ok: true, output: path.resolve(output), bytes: Buffer.byteLength(html), nodes: scene.semantics.nodes.length, edges: scene.semantics.edges.length, primitives: scene.primitives.length };
    console.log(json ? JSON.stringify(out, null, 2) : `${out.output}  ${(out.bytes / 1024).toFixed(0)}KB  ノード ${out.nodes} / 関係 ${out.edges} / primitive ${out.primitives}`);
    return;
  }

  console.error(`未知のコマンド "${command}".\n\n${usage()}`);
  process.exitCode = 1;
}

main();
