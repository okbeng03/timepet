/**
 * 卡皮巴拉像素精灵（对照 kapi.png 绘制）：57×52 网格上的六态像素表。
 * 全为纯函数：按图层落像素 → 统一描边 → 贪心合并矩形，便于单测与复用。
 */

import { CHAR_KIND, type PixelKind } from './pet_palette';

export const PET_STATES = ['idle', 'listening', 'thinking', 'speaking', 'happy', 'sad'] as const;
export type PetState = (typeof PET_STATES)[number];

export type EyeShape = 'open' | 'closed' | 'wide';
export type MouthShape = 'smile' | 'flat' | 'open';

export interface PetFrame {
  /** 状态原名：闭眼有弯眼、垂眼、半眯等多种画法，渲染时按状态区分。 */
  state: PetState;
  eye: EyeShape;
  mouth: MouthShape;
  /** 上下浮动格数（像素网格单位）。 */
  bob: number;
  /** 8 帧装饰动画相位：驱动喊话点、问号、星星、眼泪与手臂。 */
  phase: number;
}

export interface PetPixel {
  x: number;
  y: number;
  w: number;
  h: number;
  kind: PixelKind;
}

export const PET_GRID = { width: 57, height: 52 } as const;
export const PET_ANIMATION_FRAMES = 8;

export function isPetState(value: string): value is PetState {
  return (PET_STATES as readonly string[]).includes(value);
}

export function petFrame(state: PetState, tick: number): PetFrame {
  const safeTick = Number.isFinite(tick) ? Math.max(0, Math.floor(tick)) : 0;
  const phase = safeTick % PET_ANIMATION_FRAMES;
  // 组件 tick 为 200ms，浮动仍保持约 400ms 一拍
  const bob = [0, 1, 0, -1][Math.floor(safeTick / 2) % 4] ?? 0;
  switch (state) {
    case 'listening':
      return { state, eye: 'wide', mouth: 'flat', bob: 0, phase };
    case 'thinking':
      return { state, eye: 'closed', mouth: 'flat', bob: 1, phase };
    case 'speaking':
      // 说话时嘴两张两闭地开合（400ms 张 / 400ms 闭）
      return {
        state,
        eye: 'closed',
        mouth: phase % 4 < 2 ? 'open' : 'flat',
        bob: Math.floor(safeTick / 2) % 2,
        phase,
      };
    case 'happy':
      return { state, eye: 'closed', mouth: 'open', bob, phase };
    case 'sad':
      return { state, eye: 'closed', mouth: 'flat', bob: 0, phase };
    case 'idle':
    default:
      return { state, eye: 'open', mouth: 'smile', bob, phase };
  }
}

type Canvas = string[][];

const EMPTY = '.';

function createCanvas(): Canvas {
  return Array.from({ length: PET_GRID.height }, () =>
    Array.from({ length: PET_GRID.width }, () => EMPTY),
  );
}

function put(canvas: Canvas, x: number, y: number, char: string): void {
  const line = canvas[y];
  if (!line || x < 0 || x >= PET_GRID.width) {
    return;
  }
  line[x] = char;
}

function fillRect(canvas: Canvas, x: number, y: number, w: number, h: number, char: string): void {
  for (let row = y; row < y + h; row += 1) {
    for (let col = x; col < x + w; col += 1) {
      put(canvas, col, row, char);
    }
  }
}

/** 椭圆栅格化：按 `(dx/rx)² + (dy/ry)² ≤ 1` 判定，圆心取整数保证左右对称。 */
function fillEllipse(
  canvas: Canvas,
  cx: number,
  cy: number,
  rx: number,
  ry: number,
  char: string,
): void {
  for (let y = Math.floor(cy - ry); y <= Math.ceil(cy + ry); y += 1) {
    for (let x = Math.floor(cx - rx); x <= Math.ceil(cx + rx); x += 1) {
      const dx = (x - cx) / rx;
      const dy = (y - cy) / ry;
      if (dx * dx + dy * dy <= 1) {
        put(canvas, x, y, char);
      }
    }
  }
}

function fillRotatedEllipse(
  canvas: Canvas,
  cx: number,
  cy: number,
  rx: number,
  ry: number,
  deg: number,
  char: string,
): void {
  const rad = (deg * Math.PI) / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const reach = Math.ceil(Math.max(rx, ry)) + 1;
  for (let y = Math.floor(cy) - reach; y <= Math.ceil(cy) + reach; y += 1) {
    for (let x = Math.floor(cx) - reach; x <= Math.ceil(cx) + reach; x += 1) {
      const dx = x - cx;
      const dy = y - cy;
      const u = (dx * cos + dy * sin) / rx;
      const v = (-dx * sin + dy * cos) / ry;
      if (u * u + v * v <= 1) {
        put(canvas, x, y, char);
      }
    }
  }
}

function fillRoundRect(
  canvas: Canvas,
  x: number,
  y: number,
  w: number,
  h: number,
  radius: number,
  char: string,
): void {
  for (let row = y; row < y + h; row += 1) {
    for (let col = x; col < x + w; col += 1) {
      const nx = Math.max(x + radius - col, col - (x + w - 1 - radius), 0);
      const ny = Math.max(y + radius - row, row - (y + h - 1 - radius), 0);
      if (nx * nx + ny * ny <= radius * radius) {
        put(canvas, col, row, char);
      }
    }
  }
}

function stamp(canvas: Canvas, x: number, y: number, patch: readonly string[]): void {
  patch.forEach((row, rowIndex) => {
    [...row].forEach((char, colIndex) => {
      if (char !== EMPTY) {
        put(canvas, x + colIndex, y + rowIndex, char);
      }
    });
  });
}

/** 只把临时图层的像素落到目标层允许的底色上（用于剪影内的高光/暗部）。 */
function paintMasked(canvas: Canvas, allowed: string, paint: (layer: Canvas) => void): void {
  const layer = createCanvas();
  paint(layer);
  for (let y = 0; y < PET_GRID.height; y += 1) {
    for (let x = 0; x < PET_GRID.width; x += 1) {
      if (layer[y]?.[x] !== EMPTY && canvas[y]?.[x] === allowed) {
        put(canvas, x, y, layer[y]?.[x] ?? EMPTY);
      }
    }
  }
}

/**
 * 统一描边：带色块的格子若八邻域出现空位（或越界），改为外轮廓色。
 * 毛发起见深棕、叶片走深绿，一次遍历保证轮廓闭合。
 */
function outlineShapes(canvas: Canvas): void {
  const mapping: Record<string, string> = {
    f: 'o',
    h: 'o',
    d: 'o',
    l: 'v',
    t: 'v',
  };
  const source = canvas.map((row) => [...row]);
  for (let y = 0; y < PET_GRID.height; y += 1) {
    for (let x = 0; x < PET_GRID.width; x += 1) {
      const char = source[y]?.[x] ?? EMPTY;
      const stroke = mapping[char];
      if (!stroke) {
        continue;
      }
      let edge = false;
      for (let dy = -1; dy <= 1 && !edge; dy += 1) {
        for (let dx = -1; dx <= 1 && !edge; dx += 1) {
          if (dx === 0 && dy === 0) {
            continue;
          }
          const nx = x + dx;
          const ny = y + dy;
          const cell =
            nx < 0 || ny < 0 || nx >= PET_GRID.width || ny >= PET_GRID.height
              ? EMPTY
              : (source[ny]?.[nx] ?? EMPTY);
          if (cell === EMPTY) {
            edge = true;
          }
        }
      }
      if (edge) {
        put(canvas, x, y, stroke);
      }
    }
  }
}

/**
 * 头身剪影（对照 kapi.png）：以 x=28 为中轴的半宽关键帧。
 * 参考图是「圆颅 + 坐姿圆身」连成的一体轮廓：顶/底都是大圆角，
 * 头身之间只有一道浅浅的颈部内收；逐行插值成阶梯，避免平顶平底的方块感。
 */
const BODY_PROFILE: ReadonlyArray<readonly [y: number, half: number]> = [
  [7, 7],
  [8, 10],
  [9, 13],
  [10, 15],
  [11, 16.5],
  [12, 18],
  [14, 19],
  [18, 19.5],
  [22, 19.5],
  [26, 19],
  [28, 18.5],
  [30, 17.5],
  [32, 18.5],
  [34, 19],
  [36, 19.5],
  [39, 20],
  [42, 20],
  [44, 19],
  [46, 17.5],
  [47, 15],
  [48, 12],
];

function buildBodyRows(): Array<readonly [number, number]> {
  const first = BODY_PROFILE[0];
  const last = BODY_PROFILE[BODY_PROFILE.length - 1];
  if (!first || !last) {
    return [];
  }
  const rows: Array<readonly [number, number]> = [];
  for (let y = first[0]; y <= last[0]; y += 1) {
    let index = 0;
    while (
      index < BODY_PROFILE.length - 2 &&
      (BODY_PROFILE[index + 1]?.[0] ?? Number.POSITIVE_INFINITY) < y
    ) {
      index += 1;
    }
    const [y0, h0] = BODY_PROFILE[index] ?? first;
    const [y1, h1] = BODY_PROFILE[index + 1] ?? last;
    const ratio = y1 === y0 ? 0 : (y - y0) / (y1 - y0);
    const half = h0 + (h1 - h0) * ratio;
    // 宽度取奇数，保证左右逐行对称
    rows.push([y, 2 * Math.floor(half) + 1]);
  }
  return rows;
}

const BODY_ROWS: ReadonlyArray<readonly [y: number, width: number]> = buildBodyRows();

/** 鼻梁下的小嘴（深棕唇线压在深色吻部上才看得清）。 */
const SMILE_PATCH: readonly string[] = [
  '.m.....m.',
  '..mmmmm..',
];

const FLAT_PATCH: readonly string[] = ['..mmmmm..'];

const FROWN_PATCH: readonly string[] = [
  '..mmmmm..',
  '.m.....m.',
  'mm.....mm',
];

/** 张嘴（happy）：圆润深棕口腔 + 大块粉色舌头。 */
const OPEN_PATCH: readonly string[] = [
  '..mmmmmmm..',
  '.mmmmmmmmm.',
  'mmmmmmmmmmm',
  'mmmuuuuummm',
  'mmmuuuuummm',
  '.mmuuuuumm.',
  '..mmmmmmm..',
];

/** 脸颊小椭圆腮红：用补丁固定形状，避免小椭圆栅格化成十字。 */
const BLUSH_PATCH: readonly string[] = ['.bbb.', 'bbbbb', '.bbb.'];

/** 闭眼弯弧（参考图 speaking/happy 的平缓笑眼，而非尖角 ^）。 */
const ARC_EYE_PATCH: readonly string[] = [
  '.kkk.',
  'k...k',
];

/**
 * 喊话楔形：参考 kapi.png 的扇形「/ - \」，上斜、中平、下斜，
 * listening 黄 / speaking 蓝共用同一组形状与动画，三个楔形按相位错开变大变小。
 */
const CALL_DOT_SIZES: readonly number[] = [2, 2, 3, 4, 4, 3, 2, 2];
const CALL_DOT_CENTERS: ReadonlyArray<readonly [x: number, y: number, lean: -1 | 0 | 1]> = [
  [53, 9, -1],
  [53, 16, 0],
  [53, 23, 1],
];

/** thinking 的问号：收窄后放到头部右上，与身体留出间隔。 */
const QUESTION_PATCH: readonly string[] = [
  '..QQQ..',
  '.QQQQQ.',
  'QQ...QQ',
  '.....QQ',
  '....QQ.',
  '..QQQ..',
  '..QQ...',
  '.......',
  '..QQ...',
  '..QQ...',
];

const SPARK_PATCH: readonly string[] = ['..S..', '.SSS.', 'SSSSS', '.SSS.', '..S..'];
const SPARK_SMALL_PATCH: readonly string[] = ['.S.', 'SSS', '.S.'];

const QUESTION_SWAY: readonly number[] = [0, 1, 2, 1, 0, -1, -2, -1];
const ARM_LIFT: readonly number[] = [0, -1, -2, -1, 0, 1, 2, 1];

const SWIRL_PATCH: readonly string[] = [
  '.wwwwww.',
  'ww....ww',
  'w..ww..w',
  'w.ww.w.w',
  'w..w..ww',
  'ww...ww.',
  '.wwwww..',
];

function paintShadow(canvas: Canvas): void {
  fillEllipse(canvas, 28, 48.5, 21, 2.2, 's');
}

function paintGrass(canvas: Canvas): void {
  fillRotatedEllipse(canvas, 4, 44, 1.6, 5.5, -20, 'g');
  fillRotatedEllipse(canvas, 1.5, 45.5, 1.3, 4.2, -6, 'q');
  fillRotatedEllipse(canvas, 7, 45, 1.3, 4, 14, 'q');
  fillRotatedEllipse(canvas, 52, 44, 1.6, 5.5, 20, 'g');
  fillRotatedEllipse(canvas, 54.5, 45.5, 1.3, 4.2, 6, 'q');
  fillRotatedEllipse(canvas, 49, 45, 1.3, 4, -14, 'q');
}

/** 小圆耳：深棕外圈 + 棕色内耳 + 一点粉，下半被头部自然遮住。 */
function paintEars(canvas: Canvas): void {
  for (const cx of [13, 43]) {
    fillEllipse(canvas, cx, 9.5, 3.4, 3.2, 'o');
    fillEllipse(canvas, cx, 9.8, 2.5, 2.2, 'i');
    fillEllipse(canvas, cx, 10.1, 1.4, 1.1, 'b');
  }
}

function paintSprout(canvas: Canvas): void {
  fillRotatedEllipse(canvas, 23, 4.5, 5.2, 3.6, 26, 'l');
  fillRotatedEllipse(canvas, 33, 4.5, 5.2, 3.6, -26, 'l');
  fillRect(canvas, 27, 5, 2, 6, 't');
}

function paintBody(canvas: Canvas): void {
  BODY_ROWS.forEach(([y, width]) => {
    fillRect(canvas, 28 - (width - 1) / 2, y, width, 1, 'f');
  });
}

function paintShading(canvas: Canvas): void {
  paintMasked(canvas, 'f', (layer) => {
    // 参考图毛色均匀，只在底缘留一条很窄的暗弧
    fillEllipse(layer, 28, 47, 13, 1.8, 'd');
  });
}

/** 头身之间的分界：一条细暗线，两端各翘一格带出弧度。 */
function paintSeam(canvas: Canvas): void {
  for (let x = 12; x <= 44; x += 1) {
    if (canvas[30]?.[x] !== EMPTY) {
      put(canvas, x, 30, 'd');
    }
  }
  for (const x of [12, 13, 43, 44]) {
    if (canvas[29]?.[x] !== EMPTY) {
      put(canvas, x, 29, 'd');
    }
  }
}

function paintEyes(canvas: Canvas, frame: PetFrame): void {
  const centers = [16, 40];
  for (const cx of centers) {
    switch (frame.state) {
      case 'idle':
        fillRoundRect(canvas, cx - 2, 18, 4, 4, 1, 'k');
        break;
      case 'listening':
        fillEllipse(canvas, cx, 20, 2.2, 2.6, 'k');
        put(canvas, cx - 1, 19, 'e');
        break;
      case 'thinking':
        fillRect(canvas, cx - 3, 18, 7, 1, 'k');
        fillEllipse(canvas, cx, 20, 2, 1.6, 'k');
        put(canvas, cx - 3, 16, 'o');
        put(canvas, cx - 2, 16, 'o');
        break;
      case 'sad':
        fillRect(canvas, cx - 2, 19, 5, 1, 'k');
        put(canvas, cx - 3, 20, 'k');
        put(canvas, cx + 3, 20, 'k');
        break;
      case 'speaking':
      case 'happy':
      default:
        stamp(canvas, cx - 2, 18, ARC_EYE_PATCH);
        break;
    }
  }
}

/**
 * 口鼻：参考图是一整块深棕圆角吻部，上部鼻头略深、中间一条人中竖线，
 * 而不是「浅棕圆盘 + 悬空黑鼻子」。腮红是小椭圆，落在口鼻两侧。
 */
function paintFace(canvas: Canvas, frame: PetFrame): void {
  paintEyes(canvas, frame);

  stamp(canvas, 11, 23, BLUSH_PATCH);
  stamp(canvas, 41, 23, BLUSH_PATCH);

  // 参考图鼻子约占头宽 1/3、头高 4 成，留足脸颊
  fillRoundRect(canvas, 22, 18, 13, 10, 3, 'o');
  fillRoundRect(canvas, 23, 19, 11, 8, 2, 'i');
  fillRoundRect(canvas, 25, 19, 7, 3, 2, 'j');
  fillRect(canvas, 28, 22, 1, 3, 'o');

  const isOpen = frame.mouth === 'open';
  if (isOpen) {
    stamp(canvas, 23, 21, OPEN_PATCH);
    return;
  }

  const mouth =
    frame.state === 'idle'
      ? SMILE_PATCH
      : frame.state === 'sad'
        ? FROWN_PATCH
        : FLAT_PATCH;
  stamp(canvas, 24, 24, mouth);
}

/** 前肢细线 + 两只圆润深棕爪，落在身体底部。 */
function paintPaws(canvas: Canvas): void {
  // 参考图前肢是从身体中段向下外撇的细八字线
  fillRect(canvas, 18, 34, 1, 5, 'o');
  fillRect(canvas, 17, 39, 1, 3, 'o');
  fillRect(canvas, 38, 34, 1, 5, 'o');
  fillRect(canvas, 39, 39, 1, 3, 'o');
  for (const x of [12, 34]) {
    fillRoundRect(canvas, x, 41, 11, 7, 3, 'o');
    fillRoundRect(canvas, x + 1, 42, 9, 5, 2, 'j');
    fillRect(canvas, x + 4, 43, 1, 2, 'o');
    fillRect(canvas, x + 7, 43, 1, 2, 'o');
  }
}

/** 单个喊话楔形：lean=-1 为 /、0 为 -、1 为 \，size 控制大小。 */
function callWedgePatch(size: number, char: string, lean: -1 | 0 | 1): string[] {
  if (lean === 0) {
    // 中间是水平短横，只在长度上随相位伸缩
    const width = size + 3;
    return [`.${char.repeat(width - 2)}.`, char.repeat(width)];
  }
  const width = size * 2 - 1;
  return Array.from({ length: size }, (_, row) => {
    const shift = lean > 0 ? row : size - 1 - row;
    return Array.from({ length: width }, (_, col) =>
      col >= shift && col < shift + size ? char : EMPTY,
    ).join('');
  });
}

/** 三个 / - \ 楔形按相位错开变大变小。 */
function paintCallWedges(canvas: Canvas, char: string, phase: number): void {
  CALL_DOT_CENTERS.forEach(([cx, cy, lean], index) => {
    const size = CALL_DOT_SIZES[(phase + index * 2) % PET_ANIMATION_FRAMES] ?? 2;
    const patch = callWedgePatch(size, char, lean);
    const width = patch[0]?.length ?? 1;
    stamp(canvas, cx - Math.floor(width / 2), cy - Math.floor(patch.length / 2), patch);
  });
}

/** happy 的双臂：爪心压进身体轮廓，上下摇摆时始终与身体连成一体。 */
function paintRaisedArms(canvas: Canvas, phase: number): void {
  const cy = 30 + (ARM_LIFT[phase] ?? 0);
  for (const left of [true, false]) {
    const cx = left ? 9 : 47;
    const deg = left ? 45 : -45;
    fillRotatedEllipse(canvas, cx, cy, 4.6, 4.2, deg, 'o');
    fillRotatedEllipse(canvas, cx, cy, 3.4, 3, deg, 'f');
  }
}

/** thinking 时抬到右脸旁的下巴爪。 */
function paintChinPaw(canvas: Canvas, frame: PetFrame): void {
  if (frame.state !== 'thinking') {
    return;
  }
  fillRotatedEllipse(canvas, 39, 31, 5, 3.6, -25, 'o');
  fillRotatedEllipse(canvas, 39, 31, 3.8, 2.6, -25, 'd');
}

function paintDecor(canvas: Canvas, frame: PetFrame): void {
  const { phase, state } = frame;
  switch (state) {
    case 'listening':
      paintCallWedges(canvas, 'S', phase);
      return;
    case 'thinking': {
      const sway = QUESTION_SWAY[phase] ?? 0;
      stamp(canvas, 48 + sway, 2, QUESTION_PATCH);
      return;
    }
    case 'speaking':
      paintCallWedges(canvas, 'a', phase);
      return;
    case 'happy': {
      const sparks: ReadonlyArray<readonly [x: number, y: number]> = [
        [47, 5],
        [52, 19],
        [5, 19],
      ];
      sparks.forEach(([cx, cy], index) => {
        const step = (phase + index * 3) % PET_ANIMATION_FRAMES;
        if (step >= 6) {
          return;
        }
        const patch = step % 2 === 0 ? SPARK_PATCH : SPARK_SMALL_PATCH;
        const offset = Math.floor((patch[0]?.length ?? 3) / 2);
        stamp(canvas, cx - offset, cy - offset, patch);
      });
      return;
    }
    case 'sad': {
      // 一滴眼泪八帧走完脸颊，泪痕随水滴拉长，到底后再落新的一滴
      const dropY = 22 + phase;
      for (const x of [16, 40]) {
        fillRect(canvas, x, 21, 1, dropY - 21, 'r');
        fillEllipse(canvas, x, dropY, 1.8, 1.8, 'r');
      }
      stamp(canvas, 46, 4, SWIRL_PATCH);
      return;
    }
    case 'idle':
    default:
      return;
  }
}

/** 贪心合并：先尽量向右扩展同色块，再整体向下延伸，压缩 Konva 节点数。 */
function canvasToPixels(canvas: Canvas): PetPixel[] {
  const pixels: PetPixel[] = [];
  const used = canvas.map((row) => row.map(() => false));

  for (let y = 0; y < PET_GRID.height; y += 1) {
    for (let x = 0; x < PET_GRID.width; x += 1) {
      const char = canvas[y]?.[x] ?? EMPTY;
      if (char === EMPTY || used[y]?.[x]) {
        continue;
      }
      const kind = CHAR_KIND[char];
      if (!kind) {
        continue;
      }

      let width = 1;
      while (
        x + width < PET_GRID.width &&
        canvas[y]?.[x + width] === char &&
        !used[y]?.[x + width]
      ) {
        width += 1;
      }

      let height = 1;
      let extend = true;
      while (extend && y + height < PET_GRID.height) {
        for (let i = 0; i < width; i += 1) {
          if (canvas[y + height]?.[x + i] !== char || used[y + height]?.[x + i]) {
            extend = false;
            break;
          }
        }
        if (extend) {
          height += 1;
        }
      }

      for (let row = y; row < y + height; row += 1) {
        for (let col = x; col < x + width; col += 1) {
          const line = used[row];
          if (line) {
            line[col] = true;
          }
        }
      }

      pixels.push({ x, y, w: width, h: height, kind });
    }
  }

  return pixels;
}

/**
 * 像素块栅格化：把每一列/行的网格线取整。
 * 相邻色块共用同一条整数边界，Canvas 填充不再抗锯齿，避免拼接处的 1px 缝隙。
 */
export function petGridEdges(start: number, unit: number, count: number): number[] {
  return Array.from({ length: count + 1 }, (_, index) => Math.round(start + index * unit));
}

/** 六态像素表：返回可直接交给 Konva Rect 的色块。 */
export function petPixels(frame: PetFrame): PetPixel[] {
  const canvas = createCanvas();
  paintShadow(canvas);
  paintGrass(canvas);
  paintEars(canvas);
  paintBody(canvas);
  // 叶片与短茎压在头顶上方，参考图里能看到茎伸进额头
  paintSprout(canvas);
  paintShading(canvas);
  outlineShapes(canvas);
  paintSeam(canvas);
  paintPaws(canvas);
  if (frame.state === 'happy') {
    paintRaisedArms(canvas, frame.phase);
  }
  paintChinPaw(canvas, frame);
  paintFace(canvas, frame);
  paintDecor(canvas, frame);
  return canvasToPixels(canvas);
}
