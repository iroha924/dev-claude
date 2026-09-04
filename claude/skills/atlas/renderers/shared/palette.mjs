// 配色の正本。**ここ以外に色を書かない。**
//
// HTML は CSS 変数として受け取り、.excalidraw は具体値を焼き込む。二か所に書くと、
// 書き出した図と画面の図で色が食い違う。
//
// 彩度を落としたアースカラー。紙とインクの手触りに寄せてある。
export const PALETTE = {
  paper: ['#f6f1e6', '#1b1814'],
  ink: ['#241f18', '#f2ecdd'],
  'ink-soft': ['#5f5849', '#b8ae9a'],
  'ink-faint': ['#8c8474', '#7d7462'],
  line: ['#3b342a', '#cdc4b2'],
  'node-fill': ['#ffffff', '#262019'],
  'group-fill': ['rgba(160,150,130,.10)', 'rgba(200,190,165,.06)'],
  'pad-fill': ['rgba(120,108,88,.20)', 'rgba(220,210,190,.16)'],
  grid: ['rgba(120,108,88,.10)', 'rgba(220,210,190,.055)'],

  // architecture の kind。色が役割を運ぶ
  frontend: ['#2f6f7d', '#7fc7d6'],
  backend: ['#3f6b45', '#8fc79a'],
  database: ['#5b4a8a', '#b6a5e6'],
  cloud: ['#8a6320', '#e0b463'],
  security: ['#8c3a45', '#e08e99'],
  queue: ['#8a5326', '#e0a271'],
  external: ['#6b6355', '#a89e8b'],

  // skill のノードの塗り
  'f-step': ['#ccd5d9', '#38434a'],
  'f-decision': ['#e5d3a6', '#574828'],
  'f-reference': ['#ded7c9', '#423d33'],
  'f-script': ['#d4c8d1', '#453d47'],
  'f-agent': ['#c2d0b6', '#3a4a36'],
  'f-gate': ['#e0c1b2', '#513630'],
  'f-terminal': ['#3a352c', '#e8e1d2'],
  'on-terminal': ['#f4efe6', '#1f1d18'],
};

/** テンプレートへ差し込む :root の中身 */
export function cssVariables() {
  return Object.entries(PALETTE)
    .map(([name, [light, dark]]) => `  --${name}: light-dark(${light}, ${dark});`)
    .join('\n');
}

/** ライトの具体値。書き出し先が CSS 変数を持てないときに使う */
export const light = (name) => PALETTE[name]?.[0] || '#000000';
