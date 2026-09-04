#!/usr/bin/env node
// node test/run.mjs
//
// 見るのは 2 つだけ。
//   決定性: 同じ IR から同じシーンが出ること。出力形式を足したとき、
//           形式ごとに図が別物になっていないかはここで最初に崩れる。
//   仕込んだ欠陥: 検出できなくなったことに気付けるよう、欠陥を先に置いておく。
//
// 読めるかどうかは見ない。それは人か画像を読めるレビュアーの仕事。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { compile as compileArchitecture } from '../renderers/architecture/compile.mjs';
import { compile as compileSkill } from '../renderers/skill/compile.mjs';
import { compile as compileWorkflow } from '../renderers/workflow/compile.mjs';
import { compile as compileSequence } from '../renderers/sequence/compile.mjs';
import { compile as compileDataflow } from '../renderers/dataflow/compile.mjs';
import { compile as compileLifecycle } from '../renderers/lifecycle/compile.mjs';
import { toSvg } from '../renderers/shared/scene.mjs';
import { toExcalidraw } from '../renderers/shared/excalidraw.mjs';
import { normalize } from '../scripts/normalize-svg.mjs';
import { measure } from '../renderers/shared/text.mjs';
import { segmentHitsRect } from '../renderers/shared/geometry.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const COMPILE = { architecture: compileArchitecture, skill: compileSkill, workflow: compileWorkflow, sequence: compileSequence, dataflow: compileDataflow, lifecycle: compileLifecycle };
const read = (p) => JSON.parse(fs.readFileSync(path.join(ROOT, p), 'utf8'));

let failed = 0;
const check = (name, ok, detail) => {
  if (!ok) failed += 1;
  console.log(`${ok ? '✓' : '✗'} ${name}${ok || !detail ? '' : `\n    ${detail}`}`);
};

// 仕込んだ欠陥。ここに並んでいる code が出なくなったら、その検査が死んでいる。
const PLANTED = [
  ['test/fixtures/overlap.architecture.json', 'architecture', 'layout/overlap'],
  ['test/fixtures/through.architecture.json', 'architecture', 'layout/edge-through-node'],
  ['test/fixtures/toolong.architecture.json', 'architecture', 'fit/label'],
  ['test/fixtures/stage-gap.skill.json', 'skill', 'input/stage-gap'],
  ['test/fixtures/orphan.skill.json', 'skill', 'layout/orphan'],
  ['test/fixtures/unknown-lane.workflow.json', 'workflow', 'input/unknown-ref'],
  ['test/fixtures/unknown-participant.sequence.json', 'sequence', 'input/unknown-ref'],
  ['test/fixtures/backwards.dataflow.json', 'dataflow', 'layout/backwards'],
  ['test/fixtures/failure-terminal.lifecycle.json', 'lifecycle', 'semantic/failure-is-terminal'],
  ['test/fixtures/bad-icon.architecture.json', 'architecture', 'input/unknown-icon'],
  ['test/fixtures/outside-group.architecture.json', 'architecture', 'layout/outside-node-overlaps-group'],
];

for (const [file, type, code] of PLANTED) {
  const result = COMPILE[type](read(file));
  const codes = result.ok ? [] : result.problems.map((p) => p.code);
  check(`${path.basename(file)} が ${code} を出す`, codes.includes(code), `出たのは ${codes.join(', ') || '(なし)'}`);
  if (!result.ok) {
    const withFixes = result.problems.filter((p) => p.supportedFixes?.length);
    check(`  ${code} に直し方が付く`, withFixes.length === result.problems.length,
      `${result.problems.length - withFixes.length} 件に supportedFixes が無い`);
  }
}

// 通る例は通り、二度コンパイルしても同じものが出る
const EXAMPLES = [
  ['examples/web-app.architecture.json', 'architecture'],
  ['examples/atlas.skill.json', 'skill'],
  ['examples/release.workflow.json', 'workflow'],
  ['examples/cache-miss.sequence.json', 'sequence'],
  ['examples/analytics.dataflow.json', 'dataflow'],
  ['examples/order.lifecycle.json', 'lifecycle'],
];

for (const [file, type] of EXAMPLES) {
  const ir = read(file);
  const a = COMPILE[type](ir);
  check(`${path.basename(file)} が検証を通る`, a.ok, a.ok ? '' : a.problems.map((p) => p.message).join(' / '));
  if (!a.ok) continue;
  const b = COMPILE[type](read(file));
  check(`  同じ IR から同じシーンが出る`, toSvg(a.scene) === toSvg(b.scene));
  check(`  幾何を持つのは primitive だけ`,
    a.scene.semantics.nodes.every((n) => Object.keys(n).sort().join() === 'bbox,id,kind,label'),
    'semantics に幾何が漏れている');
  check(`  すべての primitive が所有者を持つ`, a.scene.primitives.every((p) => p.owner));
  // 目視では見落とす。線が無関係なノードを横切ると「経由している」と読まれる
  const boxes = a.scene.semantics.nodes.map((n) => ({ id: n.id, x: n.bbox[0], y: n.bbox[1], w: n.bbox[2], h: n.bbox[3] }));
  const crossings = [];
  for (const p of a.scene.primitives) {
    if (p.kind !== 'path' || p.source?.shape !== 'polyline') continue;
    const edge = a.scene.semantics.edges.find((x) => x.id === p.owner);
    for (let i = 0; i < p.source.points.length - 1; i += 1) {
      for (const box of boxes) {
        if (edge && (edge.from === box.id || edge.to === box.id)) continue;
        if (segmentHitsRect(p.source.points[i], p.source.points[i + 1], box, 3)) {
          crossings.push(`${p.owner} が ${box.id} を`);
          break;
        }
      }
    }
  }
  check(`  線が無関係なノードを横切らない`, crossings.length === 0, [...new Set(crossings)].slice(0, 4).join(' / '));
}

// .excalidraw は excalidraw の型定義が要求する項目を全部持っていること。
// 1 つでも欠けると開いた先で落ちるが、こちらでは気付けない。
const EXCALIDRAW_REQUIRED = ['id', 'x', 'y', 'width', 'height', 'angle', 'strokeColor', 'backgroundColor',
  'fillStyle', 'strokeWidth', 'strokeStyle', 'roundness', 'roughness', 'opacity', 'seed', 'version',
  'versionNonce', 'isDeleted', 'groupIds', 'frameId', 'boundElements', 'updated', 'link', 'locked', 'type'];

for (const [file, type] of EXAMPLES) {
  const result = COMPILE[type](read(file));
  if (!result.ok) continue;
  const doc = toExcalidraw(result.scene);
  const missing = new Set();
  for (const el of doc.elements) for (const k of EXCALIDRAW_REQUIRED) if (!(k in el)) missing.add(`${el.type}.${k}`);
  check(`${path.basename(file)} の .excalidraw に必須項目が揃う`, missing.size === 0, [...missing].join(', '));
  check(`  座標が有限`, doc.elements.every((e) => [e.x, e.y, e.width, e.height].every(Number.isFinite)));
  check(`  矢印は原点から始まる`, doc.elements.filter((e) => e.type === 'arrow').every((e) => e.points[0][0] === 0 && e.points[0][1] === 0));
  check(`  image の fileId が files に存在する`, doc.elements.filter((e) => e.type === 'image').every((e) => doc.files[e.fileId]));
  check(`  同じ入力から同じ .excalidraw が出る`, JSON.stringify(doc) === JSON.stringify(toExcalidraw(COMPILE[type](read(file)).scene)));
  // 幅が足りないと excalidraw が文字を切る。全角は 1em なので、文字数 × 係数では足りない
  // （実測: 「キャッシュ」が「キャッ」で切れた）。
  const clipped = doc.elements.filter((e) => e.type === 'text' && e.width < measure(e.text, e.fontSize, e.strokeWidth === 1.5 ? 400 : 400));
  check(`  .excalidraw の文字が幅で切れない`, clipped.length === 0,
    clipped.slice(0, 3).map((e) => `${JSON.stringify(e.text)} 幅 ${e.width.toFixed(0)} < 必要 ${measure(e.text, e.fontSize).toFixed(0)}`).join(' / '));
}

// アイコンの取り込みは「見つけたら失敗」。**脅威は 1 つずつ試す。**
// 複数を 1 つの入力へ混ぜると、別の理由で拒否されたのを塞げた証拠と読み違える
// （実測: script と onclick が素通りしていたのに、同じ入力の <image> で拒否されて気付かなかった）。
const SVG_THREATS = {
  'script 要素': '<script>alert(1)</script><rect width="10" height="10"/>',
  'ルートのイベントハンドラ': null, // svg タグ側に付けるので下で個別に組む
  '要素のイベントハンドラ': '<rect onclick="alert(1)" width="10" height="10"/>',
  'style の @import': '<style>@import url(https://evil.example/x.css);</style><rect width="10" height="10"/>',
  'style の外部 url': '<style>.a{fill:url(https://evil.example/x)}</style><rect class="a" width="10" height="10"/>',
  'javascript: スキーム': '<rect width="10" height="10" fill="url(javascript:alert(1))"/>',
  '外部 image': '<image href="https://evil.example/x.png" width="10" height="10"/>',
  '外部 use': '<use href="https://evil.example/x#a"/><rect width="10" height="10"/>',
  'foreignObject': '<foreignObject width="10" height="10"><b>x</b></foreignObject>',
};
const wrap = (body) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">${body}</svg>`;
for (const [name, body] of Object.entries(SVG_THREATS)) {
  const src = body === null
    ? '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" onload="alert(1)"><rect width="10" height="10"/></svg>'
    : wrap(body);
  let rejected = false;
  try { normalize(src, 'threat:x'); } catch { rejected = true; }
  check(`アイコン取り込みが ${name} を拒否する`, rejected);
}
// 正当な入力まで巻き添えにしていないこと。GCP の 95 ファイルがこの形
let ok = true;
try { normalize(wrap('<style>.cls-1{fill:#f00}</style><rect class="cls-1" width="10" height="10"/>'), 'ok:x'); } catch { ok = false; }
check('CSS クラスで色を持つ正当な SVG は通る', ok);
// DOCTYPE は svgo が実体を展開するのでパーサへ渡す前に落とす
let doctypeRejected = false;
try { normalize('<!DOCTYPE svg [<!ENTITY x "y">]>' + wrap('<rect width="10" height="10"/>'), 'dt:x'); } catch { doctypeRejected = true; }
check('アイコン取り込みが DOCTYPE / ENTITY を拒否する', doctypeRejected);

// アイコンは使う分だけ読む。索引を丸ごと図へ持ち込んでいないこと
const html = toSvg(COMPILE.architecture(read('examples/web-app.architecture.json')).scene);
check('図に埋まるアイコンは使った数だけ', (html.match(/class="icon"/g) || []).length === 8,
  `${(html.match(/class="icon"/g) || []).length} 個あった`);

console.log(failed ? `\n${failed} 件失敗した。` : '\nすべて通った。');
process.exitCode = failed ? 1 : 0;
