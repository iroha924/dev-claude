// 文字幅の見積もりと折り返し。
//
// シーンが幾何を所有する以上、計測は Node 側で終わっていなければならない。Node に canvas は
// 無いので、実ブラウザで測った em 比を焼き込む。比率はフォントサイズに依存しなかった
// （11 / 12.5 / 13 / 15.5px で同一値）ので 1 つの表で足りる。
//
// **保証の水準**: 折り返し位置・baseline・論理 bbox・経路はどの環境でも同じになる。
// 実グリフ幅の一致は保証しない — 同じフォント名でも OS ごとに fallback と metrics が違う。
// 収まり判定には SAFETY の余白を足して、見積もりより実物が広い場合を吸収する。
//
// 表の作り直し方: scripts/calibrate-text.mjs の手順に従って Chrome で測り直す。

// 印字可能 ASCII (0x20-0x7E) の em 比。クラス平均だと括弧と記号が同じ値になり、
// 実測で `APIサーバ (FastAPI :8000)` を 12% 過大に見積もった。architecture は
// 収まらなければ拒否する型なので、過大評価は正当なレイアウトを誤って弾く。
const ASCII = {
  400: [0.333, 0.311, 0.356, 0.657, 0.65, 0.879, 0.797, 0.195, 0.356, 0.356, 0.346, 0.656, 0.24, 0.358, 0.24, 0.474, 0.657, 0.657, 0.657, 0.657, 0.661, 0.657, 0.657, 0.657, 0.657, 0.657, 0.24, 0.24, 0.512, 0.656, 0.512, 0.571, 0.905, 0.75, 0.712, 0.756, 0.758, 0.643, 0.602, 0.754, 0.778, 0.249, 0.508, 0.707, 0.602, 0.945, 0.774, 0.795, 0.662, 0.795, 0.726, 0.669, 0.649, 0.773, 0.717, 1.006, 0.722, 0.688, 0.669, 0.346, 0.474, 0.346, 0.533, 0.501, 0.5, 0.575, 0.646, 0.578, 0.646, 0.588, 0.3685, 0.641, 0.617, 0.238, 0.265, 0.575, 0.232, 0.931, 0.618, 0.625, 0.647, 0.646, 0.43, 0.537, 0.392, 0.618, 0.544, 0.77, 0.536, 0.554, 0.498, 0.347, 0.375, 0.347, 0.543],
  600: [0.333, 0.33, 0.387, 0.694, 0.687, 0.913, 0.835, 0.211, 0.386, 0.386, 0.367, 0.673, 0.259, 0.39, 0.259, 0.501, 0.69, 0.69, 0.69, 0.69, 0.69, 0.69, 0.69, 0.69, 0.69, 0.69, 0.259, 0.259, 0.528, 0.673, 0.528, 0.598, 0.924, 0.784, 0.737, 0.777, 0.786, 0.668, 0.627, 0.775, 0.806, 0.275, 0.557, 0.752, 0.626, 0.97, 0.8, 0.82, 0.691, 0.82, 0.754, 0.696, 0.682, 0.806, 0.757, 1.037, 0.775, 0.73, 0.691, 0.381, 0.501, 0.381, 0.566, 0.503, 0.5, 0.611, 0.682, 0.606, 0.682, 0.617, 0.399, 0.671, 0.651, 0.258, 0.291, 0.62, 0.255, 0.978, 0.651, 0.651, 0.683, 0.682, 0.465, 0.57, 0.417, 0.651, 0.589, 0.818, 0.584, 0.598, 0.523, 0.385, 0.404, 0.385, 0.582],
};
// ラテン拡張・約物など、表にも全角にも入らない文字（×÷±°—’“ など）
const FALLBACK = { 400: 0.556, 600: 0.5766 };

// 見積もりが実物より狭いと文字がはみ出す。収まり判定に掛ける安全率。
export const SAFETY = 1.06;

// かな・漢字・ハングル・全角記号は実測でちょうど 1em だった
function isFullWidth(code) {
  return (code >= 0x1100 && code <= 0x11ff) || (code >= 0x2e80 && code <= 0xa4cf)
    || (code >= 0xac00 && code <= 0xd7a3) || (code >= 0xf900 && code <= 0xfaff)
    || (code >= 0xfe30 && code <= 0xfe4f) || (code >= 0xff00 && code <= 0xff60)
    || (code >= 0xffe0 && code <= 0xffe6) || code >= 0x20000;
}

export function measure(text, px, weight = 400) {
  const table = ASCII[weight] || ASCII[400];
  const fallback = FALLBACK[weight] || FALLBACK[400];
  let em = 0;
  for (const ch of String(text)) {
    const code = ch.codePointAt(0);
    if (code >= 0x20 && code <= 0x7e) em += table[code - 0x20];
    else if (isFullWidth(code)) em += 1;
    else em += fallback;
  }
  return em * px;
}

// 日本語は単語境界を持たないので、空白があれば単語単位、無ければ文字単位で折る。
export function wrap(text, px, maxWidth, { weight = 400, maxLines = 3 } = {}) {
  const units = /\s/.test(text) ? String(text).split(/(\s+)/) : [...String(text)];
  const lines = [];
  let cur = '';
  for (const u of units) {
    const next = cur + u;
    if (cur && measure(next, px, weight) > maxWidth) {
      lines.push(cur.trimEnd());
      cur = u.trimStart();
    } else {
      cur = next;
    }
  }
  if (cur.trim()) lines.push(cur.trimEnd());
  if (lines.length > maxLines) {
    const cut = lines.slice(0, maxLines);
    cut[maxLines - 1] = `${cut[maxLines - 1].replace(/.$/, '')}…`;
    return cut;
  }
  return lines;
}

export function widestLine(lines, px, weight = 400) {
  return lines.reduce((w, line) => Math.max(w, measure(line, px, weight)), 0);
}
