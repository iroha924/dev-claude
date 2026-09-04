#!/usr/bin/env node
// 公式アイコン配布物を atlas が読める形へ正規化する。生成物 (icons/) はコミットする。
//
// 事前に `npm install`（svgo だけ）。レンダラー側は標準ライブラリだけで動くので、
// 生成済みの icons/ がある環境ではこの install は要らない。
//
// 取得元（AWS の URL は四半期ごとにハッシュが変わる。ページから取り直す）:
//   aws    https://aws.amazon.com/architecture/icons/  の Icon package
//   azure  https://arch-center.azureedge.net/icons/Azure_Public_Service_Icons_V24.zip
//   gcp    https://services.google.com/fh/files/misc/google-cloud-legacy-icons.zip
//   logo   npm pack @iconify-json/logos  (CC0-1.0)
//
// 使い方:
//   node scripts/build-icons.mjs \
//     --aws   <展開先>/Architecture-Service-Icons_YYYYMMDD \
//     --azure <展開先>/Azure_Public_Service_Icons/Icons \
//     --gcp   <展開先> \
//     --logo  <展開先>/package/icons.json
//
// 出力:
//   icons/<provider>/<name>.svg   正規化済みの自己完結 SVG。レンダラーは使う分だけ読む
//   icons/index.json              検索用インデックスと出所メタ。LLM は読まず CLI 越しに引く
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { normalize } from './normalize-svg.mjs';
import { walk } from './walk.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUT = path.join(ROOT, 'icons');

const PROVENANCE = {
  aws: { source: 'https://aws.amazon.com/architecture/icons/', license: 'AWS Architecture Icons terms — 図の作成に限り許諾。改変と再配布は不可' },
  azure: { source: 'https://learn.microsoft.com/azure/architecture/icons/', license: 'Microsoft icon terms — アーキテクチャ図・教材・文書での使用を許諾。切り抜き / 回転 / 変形は禁止' },
  // 現行の core セットは実測 19 個しかなくアーキテクチャ図に使えないため legacy を採る。
  // 「公式ではあるが現行ではない」ことを index に残す。
  gcp: { source: 'https://cloud.google.com/icons', license: 'Google Cloud icon terms', note: 'legacy set (google-cloud-legacy-icons.zip)' },
  logo: { source: 'https://github.com/gilbarbara/logos', license: 'CC0-1.0' },
};

// AWS / Azure の公式ファイル名は正式名称なので、現場で使う短縮名から引けない。
// 「s3 と打って出ない」は実用上の欠陥なので、頻出のものだけ手で張る。
const ALIASES = {
  'aws:simple-storage-service': ['s3'],
  'aws:simple-queue-service': ['sqs'],
  'aws:simple-notification-service': ['sns'],
  'aws:elastic-container-service': ['ecs'],
  'aws:elastic-kubernetes-service': ['eks'],
  'aws:elastic-container-registry': ['ecr'],
  'aws:elastic-load-balancing': ['elb', 'alb', 'nlb', 'load-balancer'],
  'aws:elasti-cache': ['elasticache', 'redis-cache'],
  'aws:elastic-block-store': ['ebs'],
  'aws:virtual-private-cloud': ['vpc'],
  'aws:identity-and-access-management': ['iam'],
  'aws:key-management-service': ['kms'],
  'aws:api-gateway': ['apigw'],
  'aws:step-functions': ['sfn'],
  'aws:certificate-manager': ['acm'],
  'aws:cloud-front': ['cdn'],
  'aws:managed-streaming-for-apache-kafka': ['msk', 'kafka'],
  'aws:open-search-service': ['opensearch', 'elasticsearch'],
  'azure:app-services': ['app-service', 'webapp'],
  'azure:kubernetes-services': ['aks'],
  'azure:sql-database': ['azure-sql'],
  'azure:function-apps': ['azure-functions'],
  'gcp:google-kubernetes-engine': ['gke'],
  'gcp:cloud-storage': ['gcs'],
};

// アイコンが自前の不透明な背景を持つかを判定する。
// 実測: 透過背景のアイコンだけが紙色に溶けるので、そこにだけ手書きの下敷きを敷く。
// 全部に敷くと AWS のように自前の色矩形を持つものが二重枠になる。
// svgo は矩形を path へ畳むので、全面 rect と全面 path の両方を見る。
function hasOpaqueBackdrop(body, viewBox) {
  const [, , vw, vh] = viewBox.split(/[\s,]+/).map(Number);
  const first = body.match(/<(rect|path)\b([^>]*)>/);
  if (!first) return false;
  const [, tag, attrs] = first;
  const fill = (attrs.match(/\bfill="([^"]*)"/) || [])[1];
  if (fill === 'none' || fill === 'transparent') return false;
  if (tag === 'rect') {
    const num = (k) => Number((attrs.match(new RegExp(`\\b${k}="([\\d.]+)"`)) || [])[1] || 0);
    return num('width') >= vw && num('height') >= vh;
  }
  const d = ((attrs.match(/\bd="([^"]*)"/) || [])[1] || '').replace(/\s+/g, '');
  return new RegExp(`^M0,?0[hH]${vw}[vV]${vh}[hH]-?${vw}?[zZ]$`).test(d)
    || new RegExp(`^M0,?0[hH]${vw}[vV]${vh}H0[zZ]$`).test(d);
}

const kebab = (s) => s
  .replace(/[_\s]+/g, '-')
  .replace(/([a-z0-9])([A-Z])/g, '$1-$2')
  .toLowerCase()
  .replace(/[^a-z0-9-]/g, '-')
  .replace(/-+/g, '-')
  .replace(/^-|-$/g, '');

const sha256 = (s) => crypto.createHash('sha256').update(s).digest('hex');

function args() {
  const out = {};
  for (let i = 2; i < process.argv.length; i += 2) out[process.argv[i].replace(/^--/, '')] = process.argv[i + 1];
  return out;
}

function collect(opts) {
  const items = [];
  if (opts.aws) {
    for (const f of walk(opts.aws).filter((p) => p.endsWith('_48.svg'))) {
      const base = path.basename(f, '.svg').replace(/^Arch_/, '').replace(/_48$/, '');
      items.push({
        provider: 'aws',
        name: kebab(base.replace(/^(Amazon|AWS)-/, '')),
        title: base.replace(/-/g, ' '),
        category: kebab(path.basename(path.dirname(path.dirname(f))).replace(/^Arch_/, '')),
        text: fs.readFileSync(f, 'utf8'),
      });
    }
  }
  if (opts.azure) {
    for (const f of walk(opts.azure)) {
      const base = path.basename(f, '.svg').replace(/^\d+-icon-service-/, '').replace(/^\d+-icon-/, '');
      items.push({
        provider: 'azure',
        name: kebab(base),
        title: base.replace(/-/g, ' '),
        category: kebab(path.basename(path.dirname(f))),
        text: fs.readFileSync(f, 'utf8'),
      });
    }
  }
  if (opts.gcp) {
    for (const f of walk(opts.gcp)) {
      const base = path.basename(f, '.svg');
      items.push({ provider: 'gcp', name: kebab(base), title: base.replace(/_/g, ' '), category: 'gcp', text: fs.readFileSync(f, 'utf8') });
    }
  }
  if (opts.logo) {
    const set = JSON.parse(fs.readFileSync(opts.logo, 'utf8'));
    for (const [name, icon] of Object.entries(set.icons)) {
      const w = icon.width || set.width || 24;
      const h = icon.height || set.height || 24;
      items.push({
        provider: 'logo',
        name: kebab(name),
        title: name.replace(/-/g, ' '),
        category: 'logo',
        // iconify は宿主の <svg> が名前空間を宣言している前提で body を配るので、
        // 単体の文書へ包むときは xlink を自分で足す（無いと 7 件が Unbound namespace prefix で落ちる）
        text: `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 ${w} ${h}">${icon.body}</svg>`,
      });
    }
  }
  return items;
}

const opts = args();
const items = collect(opts);
if (!items.length) {
  console.error('取得元が渡されていない。このファイル冒頭のフラグを参照する。');
  process.exit(1);
}

// 全件を先にメモリで組み立てる。1 件でも落ちたら icons/ には触らない。
// 先に消して部分的に書くと、壊れた入力 1 個でアイコン集合が黙って縮む。
const byId = new Map();
const failures = [];
const removedMeta = [];
for (const item of items) {
  const id = `${item.provider}:${item.name}`;
  let rendered;
  try {
    rendered = normalize(item.text, id);
  } catch (e) {
    failures.push(`${id}: ${e.message}`);
    continue;
  }
  for (const r of rendered.removed) removedMeta.push(r);

  const digest = sha256(rendered.body);
  const existing = byId.get(id);
  // 同じ id に複数ファイルが当たる（同一アイコンが複数カテゴリに置かれている）。
  // バイト同一なら 1 本にまとめ category を足す。中身が違うならカテゴリ接尾辞で分ける。
  if (!existing) {
    byId.set(id, { ...item, id, ...rendered, digest, categories: [item.category], opaque: hasOpaqueBackdrop(rendered.body, rendered.viewBox) });
    continue;
  }
  if (existing.digest === digest) {
    if (!existing.categories.includes(item.category)) existing.categories.push(item.category);
    continue;
  }
  const split = `${id}--${item.category}`;
  if (byId.has(split)) { failures.push(`${split}: 接尾辞を付けても衝突した`); continue; }
  byId.set(split, { ...item, id: split, ...rendered, digest, categories: [item.category], opaque: hasOpaqueBackdrop(rendered.body, rendered.viewBox) });
}

if (failures.length) {
  console.error(`正規化に失敗した入力が ${failures.length} 件ある。icons/ は変更していない。`);
  for (const f of failures.slice(0, 20)) console.error(`  ${f}`);
  process.exit(1);
}

const icons = [...byId.values()].sort((a, b) => a.id.localeCompare(b.id));
const index = {
  generatedAt: new Date().toISOString().slice(0, 10),
  providers: {},
  icons: icons.map((i) => ({
    id: i.id,
    title: i.title,
    provider: i.provider,
    categories: i.categories,
    digest: i.digest.slice(0, 16),
    ...(i.opaque ? { opaque: true } : {}),
    ...(ALIASES[i.id] ? { aliases: ALIASES[i.id] } : {}),
    file: `${i.provider}/${i.id.split(':')[1]}.svg`,
  })),
};
// provider ごとに入力と出力の digest を残す。四半期更新で
// 「上流が変わった」と「正規化が変わった」を切り分けられるようにする。
for (const [provider, meta] of Object.entries(PROVENANCE)) {
  const mine = icons.filter((i) => i.provider === provider);
  if (!mine.length) continue;
  index.providers[provider] = {
    ...meta,
    count: mine.length,
    inputDigest: sha256(items.filter((i) => i.provider === provider).map((i) => `${i.name} ${i.text}`).sort().join('')).slice(0, 16),
    outputDigest: sha256(mine.map((i) => `${i.id} ${i.body}`).join('')).slice(0, 16),
  };
}

const staging = `${OUT}.new`;
fs.rmSync(staging, { recursive: true, force: true });
for (const icon of icons) {
  const dir = path.join(staging, icon.provider);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, `${icon.id.split(':')[1]}.svg`), `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${icon.viewBox}">${icon.body}</svg>\n`);
}
fs.writeFileSync(path.join(staging, 'index.json'), `${JSON.stringify(index)}\n`);
fs.rmSync(OUT, { recursive: true, force: true });
fs.renameSync(staging, OUT);

const missingAlias = Object.keys(ALIASES).filter((id) => !byId.has(id));
console.log('icons (opaque = 自前の背景を持つ。下敷きを敷かない):');
for (const [provider, p] of Object.entries(index.providers)) {
  const op = icons.filter((i) => i.provider === provider && i.opaque).length;
  console.log(`  ${provider.padEnd(6)} ${String(p.count).padStart(5)}  opaque ${String(op).padStart(4)}  in ${p.inputDigest} out ${p.outputDigest}`);
}
console.log(`total ${icons.length} / index.json ${(fs.statSync(path.join(OUT, 'index.json')).size / 1024).toFixed(0)}KB`);
if (removedMeta.length) console.log(`視覚に関係しないメタデータを除去: ${removedMeta.length} 件 (title/desc)`);
if (missingAlias.length) console.log('存在しない id を指すエイリアス:', missingAlias);
