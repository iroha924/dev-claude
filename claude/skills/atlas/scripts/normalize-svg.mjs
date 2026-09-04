// 配布元の SVG を、1 つの文書に何個並べても壊れない body へ落とす。
//
// 潰す対象は 3 つ。いずれも実測で確認した実在の問題:
//   GCP    `.cls-1` が 95 ファイルで再利用され 6 通りの色を指す。並べると後勝ちで全部同じ色になる
//   Azure  gradient の id が 2074 個中 231 個で重複する。並べると参照が混線する
//   共通   第三者配布物なので、能動コンテンツと外部参照が入り得る
//
// パース・スタイルのインライン化・id の prefix・script と on* の除去は svgo が持っているので
// そちらへ委ねる。ここが足すのは svgo が持たない方針の層だけ。
//
// 方針は「落として成功」ではなく「見つけたら失敗」。除去して成功にすると、上流の改ざんと
// 正規化による視覚欠損の両方を成功として通してしまう。視覚に関係しないメタデータ
// (title / desc) の除去だけが成功時の報告になる。
import { optimize } from 'svgo';

// 実測（3270 個）で使われていた 27 要素 + 同系統の標準フィルタ。
const ALLOWED_ELEMENTS = new Set([
  'svg', 'g', 'defs',
  'path', 'rect', 'circle', 'ellipse', 'line', 'polyline', 'polygon',
  'use', 'symbol',
  'linearGradient', 'radialGradient', 'stop', 'pattern', 'clipPath', 'mask',
  'filter', 'feBlend', 'feColorMatrix', 'feComponentTransfer', 'feComposite',
  'feConvolveMatrix', 'feDiffuseLighting', 'feDisplacementMap', 'feDistantLight',
  'feDropShadow', 'feFlood', 'feFuncA', 'feFuncB', 'feFuncG', 'feFuncR',
  'feGaussianBlur', 'feMerge', 'feMergeNode', 'feMorphology', 'feOffset',
  'fePointLight', 'feSpecularLighting', 'feSpotLight', 'feTile', 'feTurbulence',
]);

// inline style に残してよい宣言。ここに無いものは値によらず違反として扱う。
// `behavior` や `-moz-binding` のような実行経路を名前で列挙して追いかけない。
const ALLOWED_STYLE_PROPS = new Set([
  'fill', 'fill-opacity', 'fill-rule', 'stroke', 'stroke-opacity', 'stroke-width',
  'stroke-linecap', 'stroke-linejoin', 'stroke-miterlimit', 'stroke-dasharray', 'stroke-dashoffset',
  'opacity', 'stop-color', 'stop-opacity', 'flood-color', 'flood-opacity',
  'clip-path', 'clip-rule', 'mask', 'mask-type', 'filter', 'color', 'display', 'visibility',
  'mix-blend-mode', 'isolation', 'color-interpolation-filters', 'transform', 'transform-origin',
]);

// 危険なのは外部を引く参照であって、壊れた参照ではない。
// 参照先が # で始まるかだけを見る。プロトコル名を列挙して潰すと未知のスキームが漏れる。
// （実測: 上流に `url(#patternwaffle-pattern-1` という閉じ括弧の無い参照が実在する。
//   これはローカル参照として解決に失敗するだけで、外部へは出て行かない）
const URL_TARGET = /url\(\s*['"]?([^)'"]*)/gi;
const hasUrl = (v) => /url\(/i.test(String(v));
const externalUrl = (v) => [...String(v).matchAll(URL_TARGET)].some(([, target]) => !target.trim().startsWith('#'));

function policy(violations, removed) {
  return {
    name: 'atlas-icon-policy',
    fn: () => ({
      element: {
        enter: (node, parentNode) => {
          if (node.name === 'title' || node.name === 'desc') {
            removed.push(node.name);
            parentNode.children = parentNode.children.filter((c) => c !== node);
            return;
          }
          if (!ALLOWED_ELEMENTS.has(node.name)) {
            violations.push(`<${node.name}> は allowlist にない要素`);
            return;
          }
          for (const [name, raw] of Object.entries(node.attributes)) {
            const value = String(raw);
            if (/^on/i.test(name)) { violations.push(`${node.name}@${name} はイベントハンドラ`); continue; }
            if ((name === 'href' || name === 'xlink:href') && !value.startsWith('#')) {
              violations.push(`${node.name}@${name}="${value.slice(0, 60)}" は外部参照`);
              continue;
            }
            if (name === 'style') {
              for (const decl of value.split(';')) {
                if (!decl.trim()) continue;
                const [prop, ...rest] = decl.split(':');
                const key = prop.trim().toLowerCase();
                const val = rest.join(':').trim();
                if (!ALLOWED_STYLE_PROPS.has(key)) { violations.push(`${node.name}@style の ${key} は許可プロパティにない`); continue; }
                if (hasUrl(val) && externalUrl(val)) violations.push(`${node.name}@style の ${key} が外部 url() を参照している`);
              }
              continue;
            }
            if (hasUrl(value) && externalUrl(value)) violations.push(`${node.name}@${name} が外部 url() を参照している`);
          }
        },
      },
    }),
  };
}

// svgo の removeScripts / removeStyleElement は policy プラグインより先に走るので、
// script と on* と <style> は policy が AST を訪れる時点で既に消えている。
// つまり「見つけたら失敗」にならず、黙って除去されて成功していた（実測で 4/6 が素通り）。
// これらは生テキストの段階で見る。
//
// <style> の存在そのものは拒否しない。svgo の inlineStyles が .cls-N を属性へ畳んだ後に
// 空の <style> が残る仕組みで、GCP の 95 ファイルがその形だから。中身だけを見る。
function rawTextViolations(svgText) {
  const found = [];
  if (/<!DOCTYPE/i.test(svgText) || /<!ENTITY/i.test(svgText)) found.push('DOCTYPE または ENTITY 宣言');
  if (/<script[\s>]/i.test(svgText)) found.push('<script> 要素');
  const handler = svgText.match(/\son[a-z]+\s*=/i);
  if (handler) found.push(`イベントハンドラ ${handler[0].trim()}`);
  if (/javascript\s*:/i.test(svgText)) found.push('javascript: スキーム');
  for (const block of svgText.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/gi)) {
    if (/@import/i.test(block[1])) found.push('<style> 内の @import');
    for (const [, target] of block[1].matchAll(URL_TARGET)) {
      if (!target.trim().startsWith('#')) found.push(`<style> 内の外部 url(${target.trim().slice(0, 40)})`);
    }
  }
  return found;
}

/**
 * @returns {{ viewBox: string, body: string, removed: string[] }}
 * @throws 能動コンテンツ・外部参照・実体宣言を 1 件でも見つけたら投げる
 */
export function normalize(svgText, iconId) {
  const raw = rawTextViolations(svgText);
  if (raw.length) throw new Error(raw.slice(0, 4).join(' / '));

  const violations = [];
  const removed = [];
  const prefix = iconId.replace(/[^a-zA-Z0-9]+/g, '_');
  const { data } = optimize(svgText, {
    multipass: true,
    plugins: [
      { name: 'preset-default', params: { overrides: { cleanupIds: false, inlineStyles: { onlyMatchedOnce: false } } } },
      'removeScripts',
      'removeXlink',
      'removeStyleElement',
      { name: 'prefixIds', params: { prefix, delim: '-' } },
      policy(violations, removed),
    ],
  });

  if (violations.length) throw new Error(violations.slice(0, 4).join(' / '));

  const open = data.match(/<svg\b([^>]*)>/);
  if (!open) throw new Error('no <svg> root after optimize');
  let viewBox = (open[1].match(/viewBox="([^"]+)"/) || [])[1];
  if (!viewBox) {
    const w = (open[1].match(/\bwidth="([\d.]+)/) || [])[1];
    const h = (open[1].match(/\bheight="([\d.]+)/) || [])[1];
    if (!w || !h) throw new Error('no viewBox and no width/height');
    viewBox = `0 0 ${w} ${h}`;
  }
  const body = data.slice(open.index + open[0].length, data.lastIndexOf('</svg>')).trim();
  if (!body) throw new Error('empty body after optimize');
  return { viewBox, body, removed };
}
