// アイコンの検索と読み出し。index.json は 390KB あるので LLM には読ませず、
// `atlas icons <ワード>` 越しに引かせる。レンダラーは resolve() で使う分だけディスクから読む。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const DIR = path.join(ROOT, 'icons');

let cache = null;
function manifest() {
  if (cache) return cache;
  const file = path.join(DIR, 'index.json');
  if (!fs.existsSync(file)) {
    throw new Error(`icons/index.json がない。scripts/build-icons.mjs のヘッダに従って生成する`);
  }
  cache = JSON.parse(fs.readFileSync(file, 'utf8'));
  return cache;
}

const index = () => manifest().icons;

// 部分一致だけで並べると、短いワードほど無関係な長い id を先に拾う
// （実測: "s3" が aws:s3-on-outposts を aws:simple-storage-service より先に返した）。
// 完全一致を上に積み、同点なら id が短い方を優先する。
function score(entry, q) {
  const name = entry.id.slice(entry.id.indexOf(':') + 1);
  const aliases = entry.aliases || [];
  if (entry.id === q) return 100;
  if (aliases.includes(q)) return 95;
  if (name === q) return 90;
  if (aliases.some((a) => a.startsWith(q))) return 70;
  if (name.startsWith(q)) return 60;
  const title = entry.title.toLowerCase();
  if (title === q) return 85;
  if (title.split(/\s+/).includes(q)) return 55;
  if (name.includes(q)) return 40;
  if (title.includes(q)) return 30;
  if (entry.categories.some((c) => c === q)) return 20;
  return 0;
}

export function search(query, { limit = 8, provider } = {}) {
  const q = String(query || '').trim().toLowerCase();
  if (!q) return [];
  return index()
    .filter((e) => !provider || e.provider === provider)
    .map((e) => ({ e, s: score(e, q) }))
    .filter((r) => r.s > 0)
    .sort((a, b) => b.s - a.s || a.e.id.length - b.e.id.length || a.e.id.localeCompare(b.e.id))
    .slice(0, limit)
    .map(({ e }) => ({ id: e.id, title: e.title, provider: e.provider, categories: e.categories, ...(e.aliases ? { aliases: e.aliases } : {}) }));
}

/** 検証の段階で使う。materialize まで持ち越すと、診断ではなく例外で落ちる */
export function suggest(id) {
  if (index().some((e) => e.id === id)) return null;
  return search(String(id).replace(/^[a-z]+:/, ''), { limit: 3 }).map((r) => r.id);
}

export function resolve(id) {
  const entry = index().find((e) => e.id === id);
  if (!entry) {
    const near = search(id.replace(/^[a-z]+:/, ''), { limit: 3 }).map((r) => r.id);
    throw new Error(`unknown icon ${JSON.stringify(id)}${near.length ? ` — did you mean ${near.join(', ')}?` : ''}`);
  }
  const svg = fs.readFileSync(path.join(DIR, entry.file), 'utf8');
  const viewBox = svg.match(/viewBox="([^"]+)"/)?.[1];
  const body = svg.slice(svg.indexOf('>') + 1, svg.lastIndexOf('</svg>'));
  if (!viewBox) throw new Error(`icon ${id} has no viewBox`);
  return { id, viewBox, body, title: entry.title, opaque: Boolean(entry.opaque) };
}
