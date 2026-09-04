// 図全体の余白のリズム。**型ごとに書かない。**
//
// 同じ値が 6 つのコンパイラに散っていたので集めた。詰まって見えるかどうかは
// 図全体で決まるので、1 か所で動かせないと型ごとにばらつく。
//
// 型に固有の間隔（列の間隔、レーンの高さ、行の間隔）はここに置かない。
// あれは配置の意味が型ごとに違うため。

/** 箱の内側。文字が縁に触ると窮屈に見える */
export const PAD_X = 22;
export const PAD_Y = 18;

/** 行送り。文字サイズの 1.4 倍あたりが読みやすい */
export const LINE_H = 22;
export const NOTE_H = 18;

/** アイコンと、箱の角からの距離 */
export const ICON = 26;
export const ICON_INSET = 12;
/** アイコンの右に文字を置くときの間 */
export const ICON_GAP = 14;

/** 関係のラベル。下敷きは文字より一回り大きく取る */
export const LABEL_PX = 11.5;
export const LABEL_PAD = 16;
export const LABEL_H = 20;

/** 枠の見出しと、枠の内側の余白 */
export const FRAME_TITLE = 32;
export const FRAME_PAD = 22;
