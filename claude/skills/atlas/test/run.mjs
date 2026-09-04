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
import { toSvg } from '../renderers/shared/scene.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const COMPILE = { architecture: compileArchitecture, skill: compileSkill };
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
for (const [file, type] of [['examples/web-app.architecture.json', 'architecture'], ['examples/skill-flow.skill.json', 'skill']]) {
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
}

// アイコンは使う分だけ読む。索引を丸ごと図へ持ち込んでいないこと
const html = toSvg(COMPILE.architecture(read('examples/web-app.architecture.json')).scene);
check('図に埋まるアイコンは使った数だけ', (html.match(/class="icon"/g) || []).length === 8,
  `${(html.match(/class="icon"/g) || []).length} 個あった`);

console.log(failed ? `\n${failed} 件失敗した。` : '\nすべて通った。');
process.exitCode = failed ? 1 : 0;
