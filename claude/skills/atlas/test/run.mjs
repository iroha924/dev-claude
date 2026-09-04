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
import { toSvg, readability } from '../renderers/shared/scene.mjs';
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

  // 別々の関係が同じ通り道を共有すると、重なった区間は 1 本にしか見えない。
  // 点で交わるのは読めるが、長さを持って重なると 2 本あること自体が消える
  // （実測: 2 行 2 段の dataflow で、逆向きの 2 本が x も y 区間も完全に一致した）。
  const runs = [];
  for (const p of a.scene.primitives) {
    if (p.kind !== 'path' || p.source?.shape !== 'polyline') continue;
    if (!a.scene.semantics.edges.some((x) => x.id === p.owner)) continue;
    const pts = p.source.points;
    for (let i = 0; i < pts.length - 1; i += 1) runs.push({ owner: p.owner, a: pts[i], b: pts[i + 1] });
  }
  const overlaps = [];
  const cross = (ox, oy, px, py) => ox * py - oy * px;
  for (let i = 0; i < runs.length; i += 1) {
    for (let j = i + 1; j < runs.length; j += 1) {
      const u = runs[i]; const v = runs[j];
      if (u.owner === v.owner) continue;
      const du = [u.b[0] - u.a[0], u.b[1] - u.a[1]];
      const dv = [v.b[0] - v.a[0], v.b[1] - v.a[1]];
      const len = Math.hypot(...du);
      if (len < 1) continue;
      if (Math.abs(cross(du[0], du[1], dv[0], dv[1])) > 1) continue;           // 平行でない
      if (Math.abs(cross(du[0], du[1], v.a[0] - u.a[0], v.a[1] - u.a[1])) > len) continue; // 同じ直線上にない
      const t = (q) => ((q[0] - u.a[0]) * du[0] + (q[1] - u.a[1]) * du[1]) / (len * len);
      const lo = Math.max(0, Math.min(t(v.a), t(v.b)));
      const hi = Math.min(1, Math.max(t(v.a), t(v.b)));
      // 片端だけを共有する合流は、矢の手前で少し並走するのが普通の書き方なので許す。
      // 両端を共有する往復と、端を共有しない他人どうしは、重なった時点で 2 本と読めない
      const eu = a.scene.semantics.edges.find((x) => x.id === u.owner);
      const ev = a.scene.semantics.edges.find((x) => x.id === v.owner);
      const shared = [eu.from, eu.to].filter((z) => z === ev.from || z === ev.to).length;
      if ((hi - lo) * len > (shared === 1 ? 80 : 6)) overlaps.push(`${u.owner} と ${v.owner} が ${Math.round((hi - lo) * len)}px`);
    }
  }
  check(`  関係の線どうしが長さを持って重ならない`, overlaps.length === 0, [...new Set(overlaps)].slice(0, 4).join(' / '));

  // 枠の外に出たものは黙って切れる。ノードの範囲だけで枠を決めると、
  // 列の外へ回り込んだ線とその見出しが消える
  const [vw, vh] = a.scene.meta.viewBox;
  const outside = [];
  const box = (owner, x, y, w, h) => {
    if (x < -4 || y < -4 || x + w > vw + 4 || y + h > vh + 4) outside.push(owner);
  };
  for (const p of a.scene.primitives) {
    if (p.source?.points) for (const [x, y] of p.source.points) box(p.owner, x, y, 0, 0);
    else if (p.kind === 'rect') box(p.owner, p.x, p.y, p.w, p.h);
    else if (p.kind === 'icon') box(p.owner, p.x, p.y, p.size, p.size);
    else if (p.kind === 'text') {
      const w = Math.max(...p.lines.map((l) => measure(l, p.size, p.weight)));
      const left = p.anchor === 'middle' ? p.x - w / 2 : p.anchor === 'end' ? p.x - w : p.x;
      box(p.owner, left, p.y - p.size, w, p.size * p.lines.length * 1.4);
    }
  }
  check(`  すべての描画が枠の中に収まる`, outside.length === 0, [...new Set(outside)].slice(0, 5).join(' / '));

  // 同梱の例は「この型はこう描く」の手本なので、開いた瞬間に読めないものを置かない
  const small = readability(a.scene);
  check(`  全体表示で文字が読める`, !small, small?.message || '');
}

// 書き出しの CSS は名前で拾うのではなく操作 UI だけを除く形にしてある。除外が行きすぎると
// 図の規則が黙って落ち、SVG 既定の色で描かれる（実測: .lane が落ちて workflow の
// レーンが黒く潰れた）。ブラウザ無しで確かめるため、テンプレートから除外規則そのものを取り出す。
{
  const tpl = fs.readFileSync(path.join(ROOT, 'assets/template.html'), 'utf8');
  const literal = tpl.match(/const CHROME = (\/.+\/);/);
  check('書き出しの除外規則がテンプレートにある', Boolean(literal));
  if (literal) {
    const chrome = new RegExp(literal[1].slice(1, -1));
    const styleBlock = tpl.slice(tpl.indexOf('<style>'), tpl.indexOf('</style>'));
    // 1 行に複数の規則が並ぶので } で切る。@media / @keyframes の中身は入れ子なので見ない
    const styled = new Set(); const kept = new Set();
    for (const chunk of styleBlock.split('}')) {
      const sel = chunk.slice(chunk.lastIndexOf(';') + 1, chunk.indexOf('{')).trim();
      if (!sel || sel.startsWith('@') || sel.includes('{')) continue;
      for (const m of sel.matchAll(/\.([a-z][\w-]*)/g)) {
        styled.add(m[1]);
        if (!chrome.test(sel)) kept.add(m[1]);
      }
    }
    const used = new Set();
    for (const [file, type] of EXAMPLES) {
      const r = COMPILE[type](read(file));
      if (!r.ok) continue;
      for (const p of r.scene.primitives) for (const c of String(p.cls || '').split(/\s+/)) if (c) used.add(c);
    }
    // 規則が無いクラスは意味の目印なので対象外。**規則があるのに落ちるもの**だけを見る
    const lost = [...used].filter((c) => styled.has(c) && !kept.has(c));
    check('図が使うクラスの規則が書き出しから落ちない', lost.length === 0, lost.join(' / '));
  }
}

// ホバーの挙動は型ごとに違う。ブラウザが要るので動作そのものはここでは見られないが、
// どの型がどの挙動を宣言しているかは押さえる。
const FOCUS_MODE = {
  architecture: 'focus', // 線が交差するので辿れると助かる。時間軸は無いので動かさない
  workflow: 'flow', lifecycle: 'flow', skill: 'flow',
  dataflow: 'flow', // 行をまたぐ線が同じ通り道を共有するので、一点から辿れないと読めない
  sequence: 'none', // 順序そのものが中身。俯瞰を壊すと読めなくなる唯一の型
};
for (const [file, type] of EXAMPLES) {
  const result = COMPILE[type](read(file));
  check(`${type} のホバーは ${FOCUS_MODE[type]}`, result.ok && result.scene.semantics.focus === FOCUS_MODE[type],
    result.ok ? `宣言は ${result.scene.semantics.focus}` : '');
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
