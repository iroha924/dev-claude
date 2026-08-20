#!/usr/bin/env node
// flow.json を単一ファイルの flow.html へ束ねる。
// 使い方: node build-flow.mjs <flow.json> <出力先 flow.html>
//
// レイアウト計算と描画はブラウザ側（assets/flow-template.html）が持つ。
// 日本語の実幅は DOM でしか測れないので、座標をここで決めない。

import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const KINDS = ['start', 'step', 'decision', 'reference', 'script', 'agent', 'gate', 'end'];
const ASSETS = resolve(dirname(fileURLToPath(import.meta.url)), '..', 'assets');

const [src, dest] = process.argv.slice(2);
if (!src || !dest) {
  console.error('使い方: node build-flow.mjs <flow.json> <出力先 flow.html>');
  process.exit(2);
}

const flow = JSON.parse(readFileSync(src, 'utf8'));

// flow.json は生成のたびに書かれる外部入力なので、ここが信頼境界になる。
const errors = [];
const ids = new Set();
if (!Array.isArray(flow.nodes) || !flow.nodes.length) errors.push('nodes が空');
if (!Array.isArray(flow.edges)) errors.push('edges が配列でない');

for (const [i, n] of (flow.nodes ?? []).entries()) {
  const at = `nodes[${i}]`;
  if (!n.id) errors.push(`${at}: id が無い`);
  else if (ids.has(n.id)) errors.push(`${at}: id "${n.id}" が重複`);
  else ids.add(n.id);
  if (!n.label) errors.push(`${at}: label が無い`);
  if (!Number.isInteger(n.col) || n.col < 0) errors.push(`${at}: col が 0 以上の整数でない`);
  if (n.stage !== undefined && typeof n.stage !== 'string') errors.push(`${at}: stage が文字列でない`);
  if (n.kind && !KINDS.includes(n.kind)) errors.push(`${at}: kind "${n.kind}" は未定義（${KINDS.join(' / ')}）`);
}
for (const [i, e] of (flow.edges ?? []).entries()) {
  if (!ids.has(e.from)) errors.push(`edges[${i}]: from "${e.from}" が nodes に無い`);
  if (!ids.has(e.to)) errors.push(`edges[${i}]: to "${e.to}" が nodes に無い`);
}
// stage は「列の連続した範囲」でなければ枠が飛び地になって読めない
const staged = (flow.nodes ?? []).filter((n) => n.stage);
if (staged.length && staged.length !== (flow.nodes ?? []).length) {
  errors.push(`stage は全ノードに付けるか、全く付けないかのどちらか（付いているのは ${staged.length}/${flow.nodes.length} 件）`);
} else if (staged.length) {
  const byCol = new Map();
  for (const n of flow.nodes) {
    const prev = byCol.get(n.col);
    if (prev && prev !== n.stage) errors.push(`col ${n.col} に stage "${prev}" と "${n.stage}" が混在`);
    byCol.set(n.col, n.stage);
  }
  const seen = new Map();
  let last;
  for (const c of [...byCol.keys()].sort((a, b) => a - b)) {
    const st = byCol.get(c);
    if (st !== last && seen.has(st)) errors.push(`stage "${st}" の列が連続していない（col ${seen.get(st)} の後に col ${c}）`);
    if (!seen.has(st)) seen.set(st, c);
    last = st;
  }
}

// 孤立ノードは図として読めないので落とす前に知らせる
const linked = new Set((flow.edges ?? []).flatMap((e) => [e.from, e.to]));
const orphans = [...ids].filter((id) => !linked.has(id));
if (orphans.length && ids.size > 1) errors.push(`どのエッジにも繋がっていないノード: ${orphans.join(', ')}`);

if (errors.length) {
  console.error('flow.json が不正:');
  for (const e of errors) console.error('  - ' + e);
  process.exit(1);
}

const esc = (s) => String(s ?? '').replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
// JSON を <script> 内へ埋めるので、要素を閉じさせない・行区切り文字を通さない
const embed = (v) => JSON.stringify(v)
  .replace(/<\//g, '<\\/')
  // U+2028 / U+2029 は JSON では通るが JS の行終端なので、素で埋めるとスクリプトが割れる
  .replace(/[\u2028\u2029]/g, (c) => (c === '\u2028' ? '\\u2028' : '\\u2029'));

const html = readFileSync(resolve(ASSETS, 'flow-template.html'), 'utf8')
  .replaceAll('__TITLE__', esc(flow.skill ?? 'skill'))
  .replaceAll('__TAGLINE__', esc(flow.tagline ?? ''))
  .replaceAll('__SOURCE__', esc(flow.source ?? ''))
  .replace('/*__ROUGH_JS__*/', () => readFileSync(resolve(ASSETS, 'rough.js'), 'utf8'))
  .replace('/*__FLOW_DATA__*/', () => embed({ nodes: flow.nodes, edges: flow.edges }));

const left = html.match(/__[A-Z_]+__|\/\*__[A-Z_]+__\*\//g);
if (left) {
  console.error('置換されていないプレースホルダが残っている: ' + [...new Set(left)].join(', '));
  process.exit(1);
}

writeFileSync(dest, html);
console.log(`${dest}: ノード ${flow.nodes.length} / エッジ ${flow.edges.length} / ${(html.length / 1024).toFixed(0)} KB（外部参照なし）`);
