#!/usr/bin/env node
// 発火判定の採点。`<id>.run<N>.txt` に選んだスキル名が 1 行で入っている前提。
//
//   node evals/firing.mjs <答えを置いたディレクトリ>
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const { cases } = JSON.parse(fs.readFileSync(path.join(ROOT, 'evals/firing.json'), 'utf8'));
const dir = process.argv[2];
if (!dir) { console.error('使い方: node evals/firing.mjs <答えを置いたディレクトリ>'); process.exit(1); }
const files = fs.existsSync(dir) ? fs.readdirSync(dir) : [];

let total = 0; let hit = 0; const wrong = [];
for (const c of cases) {
  const mine = files.filter((f) => f.startsWith(`${c.id}.`));
  if (!mine.length) { console.log(`- ${c.id}: 答えなし`); continue; }
  const answers = mine.map((f) => fs.readFileSync(path.join(dir, f), 'utf8').trim().split('\n')[0].trim());
  const ok = answers.filter((a) => a === c.expect).length;
  total += answers.length; hit += ok;
  console.log(`${ok === answers.length ? '✓' : '✗'} ${c.id.padEnd(12)} 期待 ${c.expect.padEnd(11)} ${ok}/${answers.length}` +
    (ok === answers.length ? '' : `  返答: ${answers.join(' / ')}`));
  if (ok !== answers.length) wrong.push(c.id);
}
console.log(`\n合計 ${hit}/${total} が期待どおりのスキルを選んだ`);
process.exitCode = hit === total ? 0 : 1;
