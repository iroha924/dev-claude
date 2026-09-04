// 凡例。**図の中に描く。**
//
// 畳めるパネルとして図の外に置いていたときは、書き出しても印刷しても付いてこなかった。
// 色が役割を運ぶ型（architecture / dataflow）では、単体ファイルを渡された人に
// 色の意味を知る手段が無くなる。
//
// 型ごとの配置には関わらないので、図の下に帯を足すだけで済む。既にある図形は動かさない。
import { measure } from './text.mjs';
import * as scene from './scene.mjs';

const SWATCH = 20;
const SWATCH_H = 14;
/** 見本と文字の間 */
const GAP = 9;
/** 項目どうしの間 */
const ITEM_GAP = 24;
const PX = 12;
const ROW_H = 24;
/** 図と凡例の間、および凡例と下端の間 */
const PAD = 20;
const MARGIN = 40;

/** 見本の描き方。凡例と図で同じ CSS を通すので、色と線種は自動で揃う */
function swatch(id, item, x, y) {
  if (item.kind.startsWith('msg-')) {
    const cls = `edge msg ${item.kind}${item.dashed ? ' edge-dashed' : ''}`;
    return scene.polyline(id, 'legend-swatch', [[x, y + SWATCH_H / 2], [x + SWATCH, y + SWATCH_H / 2]],
      { cls, dashed: item.dashed });
  }
  return scene.rect(id, 'legend-swatch', [x, y, SWATCH, SWATCH_H], {
    cls: `node node-${item.kind}`,
    dashed: item.dashed,
    hachure: item.hachure,
    strength: 0.8,
  });
}

/** scene を書き換えて凡例を足す。項目が無ければ何もしない */
export function attachLegend(sc) {
  const items = sc.semantics.legend || [];
  if (!items.length) return;

  const [w] = sc.meta.viewBox;
  const width = (it) => SWATCH + GAP + measure(it.label, PX);
  const room = Math.max(200, w - MARGIN * 2);

  // 幅に収まるだけ 1 行へ並べ、あふれたら次の行へ落とす
  const rows = [[]];
  let used = 0;
  for (const it of items) {
    const need = width(it) + (rows.at(-1).length ? ITEM_GAP : 0);
    if (used + need > room && rows.at(-1).length) { rows.push([]); used = 0; }
    rows.at(-1).push(it);
    used += need;
  }

  const top = sc.meta.viewBox[1] + PAD;
  // 図と凡例の境。無いと凡例が図の一部に見える
  sc.primitives.push(...scene.polyline('legend', 'legend-rule',
    [[MARGIN, top], [w - MARGIN, top]], { cls: 'legend-rule', strength: 0.5 }));

  let i = 0;
  rows.forEach((row, r) => {
    let x = MARGIN;
    const y = top + PAD + r * ROW_H;
    for (const it of row) {
      sc.primitives.push(...swatch(`legend-${i}`, it, x, y));
      sc.primitives.push(...scene.text(`legend-${i}`, 'legend-label', {
        x: x + SWATCH + GAP, y: y + SWATCH_H - 3, lines: [it.label], size: PX, cls: 'legend-label',
      }));
      x += width(it) + ITEM_GAP;
      i += 1;
    }
  });

  sc.meta.viewBox[1] = Math.ceil(top + PAD + rows.length * ROW_H + PAD - ROW_H + SWATCH_H);
}
