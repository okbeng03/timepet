#!/usr/bin/env python3
"""从 kapi.png（3×2 六态视觉稿）提取卡皮巴拉像素网格，生成 pet_sprite_data.ts。

用法：
    python3 scripts/extract_kapi_pet.py

流程：
1. 纯标准库解码 PNG（不依赖 Pillow），按 3×2 网格取每个状态的 512×512 单元；
2. 以「身体中轴 + 地面线」把六个状态对齐到同一张网格（同一裁剪框、同一起点）；
3. 逐像素按参考色板分类 → 按网格块多数表决（深色优先，保住描边）→ 去孤立噪点；
4. 把状态装饰（喊话楔形、问号、星星、眼泪、漩涡）从底图里抠掉，改由 pet_sprite.ts
   按相位动态绘制；装饰形状本身仍从视觉稿提取，保证与设计稿一致；
5. 背景（近 #FBF8F0 的米白）一律判为透明，不写入任何底色。

输出：device-frontend/src/components/pet_sprite_data.ts（生成物，勿手工编辑）
"""

from __future__ import annotations

import collections
import os
import struct
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'device-frontend', 'src', 'assets', 'kapi.png')
OUT = os.path.join(ROOT, 'device-frontend', 'src', 'components', 'pet_sprite_data.ts')

STATES = ['idle', 'listening', 'thinking', 'speaking', 'happy', 'sad']
CELLS = {
    'idle': (0, 0),
    'listening': (1, 0),
    'thinking': (2, 0),
    'speaking': (0, 1),
    'happy': (1, 1),
    'sad': (2, 1),
}

BG = (251, 248, 240)

# 画布字符 → 参考稿取色（与 pet_palette.ts 的 PixelKind 一一对应）
PALETTE = {
    'o': (54, 36, 24),      # 描边
    'f': (221, 153, 101),   # 毛色
    'd': (198, 126, 78),    # 毛色暗部
    'm': (120, 72, 48),     # 吻部
    'M': (66, 42, 30),      # 口腔 / 嘴线
    'i': (166, 98, 62),     # 耳内 / 爪子
    'k': (58, 37, 29),      # 眼睛等内部深色
    'b': (252, 156, 120),   # 腮红
    'u': (240, 126, 96),    # 舌头 / 耳内粉
    'l': (138, 174, 78),    # 叶片
    'v': (48, 54, 30),      # 叶片描边
    'g': (138, 174, 90),    # 草
    'q': (126, 162, 78),    # 草（暗）
    's': (234, 210, 192),   # 地面投影
    'e': (242, 240, 234),   # 高光
    'a': (114, 168, 216),   # 声波（浅蓝）
    'A': (72, 126, 198),    # 声波（深蓝）/ 问号
    'S': (252, 196, 84),    # 星星 / 黄色声波
    'r': (168, 198, 210),   # 眼泪
    'w': (90, 78, 90),      # 漩涡
}
DARK = {'o', 'k', 'M'}

# 需要从底图抠掉、交给动画层绘制的装饰色
DECO = {
    'idle': set(),
    'listening': {'S'},
    'thinking': {'A', 'a'},
    'speaking': {'a', 'A'},
    'happy': {'S'},
    'sad': {'r', 'w'},
}

# 每个状态的角色中轴 x 与地面线 y（视觉稿实测），用于对齐到同一网格
CENTER = {
    'idle': 266.5,
    'listening': 254,
    'thinking': 247.5,
    'speaking': 266.5,
    'happy': 263,
    'sad': 254.5,
}
BOTTOM = {
    'idle': 464,
    'listening': 464,
    'thinking': 464,
    'speaking': 459,
    'happy': 459,
    'sad': 459,
}

S = 6                # 每个网格块对应的视觉稿像素数
CROP_W = 464         # 裁剪宽（像素）
CROP_LEFT = 232      # 中轴到裁剪左缘
CROP_ABOVE = 352     # 地面线到裁剪上缘
CROP_H = 372         # 裁剪高（像素）
COLS = int(round(CROP_W / S))
ROWS = int(-(-CROP_H // S))


def read_png(path: str):
    data = open(path, 'rb').read()
    assert data[:8] == b'\x89PNG\r\n\x1a\n', 'not a png'
    pos = 8
    idat = b''
    width = height = ctype = None
    plte = None
    while pos < len(data):
        length = struct.unpack('>I', data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        if kind == b'IHDR':
            width, height, _depth, ctype, _comp, _filt, _inter = struct.unpack('>IIBBBBB', chunk)
        elif kind == b'PLTE':
            plte = chunk
        elif kind == b'IDAT':
            idat += chunk
        elif kind == b'IEND':
            break
        pos += 12 + length
    raw = zlib.decompress(idat)
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    stride = width * channels
    out = bytearray(height * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(height):
        f = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if f == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        out[y * stride:(y + 1) * stride] = line
        prev = line
    pixels = []
    for y in range(height):
        base = y * stride
        row = []
        for x in range(width):
            o = base + x * channels
            if ctype == 6:
                row.append((out[o], out[o + 1], out[o + 2]))
            elif ctype == 2:
                row.append((out[o], out[o + 1], out[o + 2]))
            elif ctype == 3:
                idx = out[o]
                row.append((plte[idx * 3], plte[idx * 3 + 1], plte[idx * 3 + 2]))
            elif ctype == 0:
                v = out[o]
                row.append((v, v, v))
            else:
                v = out[o]
                row.append((v, v, v))
        pixels.append(row)
    return width, height, pixels


def is_bg(p, tol: int = 13) -> bool:
    return abs(p[0] - BG[0]) <= tol and abs(p[1] - BG[1]) <= tol and abs(p[2] - BG[2]) <= tol


def nearest(p) -> str:
    best = 'o'
    best_d = 10 ** 9
    for ch, c in PALETTE.items():
        d = (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2
        if d < best_d:
            best_d = d
            best = ch
    return best


def origin(state: str):
    return (
        int(round(CENTER[state] - CROP_LEFT)),
        int(round(BOTTOM[state] - CROP_ABOVE)),
    )


def classify(pixels, state: str):
    cell_w = len(pixels[0]) // 3
    cell_h = len(pixels) // 2
    cx, cy = CELLS[state]
    ox, oy = origin(state)
    rows = []
    for y in range(oy, oy + ROWS * S):
        line = []
        for x in range(ox, ox + COLS * S):
            if 0 <= x < cell_w and 0 <= y < cell_h:
                p = pixels[cy * cell_h + y][cx * cell_w + x]
                line.append('.' if is_bg(p) else nearest(p))
            else:
                line.append('.')
        rows.append(line)
    return rows


def fill_interior(cls, max_size: int = 1200):
    """被角色包围的近背景色（眼睛眼白等）改成高光色，避免变成透明洞。"""
    height = len(cls)
    width = len(cls[0])
    exterior = [[False] * width for _ in range(height)]
    stack = []
    for y in range(height):
        for x in (0, width - 1):
            if cls[y][x] == '.' and not exterior[y][x]:
                exterior[y][x] = True
                stack.append((x, y))
    for x in range(width):
        for y in (0, height - 1):
            if cls[y][x] == '.' and not exterior[y][x]:
                exterior[y][x] = True
                stack.append((x, y))
    while stack:
        x, y = stack.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            xx, yy = x + dx, y + dy
            if 0 <= xx < width and 0 <= yy < height and cls[yy][xx] == '.' and not exterior[yy][xx]:
                exterior[yy][xx] = True
                stack.append((xx, yy))
    seen = set()
    for y in range(height):
        for x in range(width):
            if cls[y][x] != '.' or exterior[y][x] or (x, y) in seen:
                continue
            region = []
            todo = [(x, y)]
            seen.add((x, y))
            while todo:
                cx, cy = todo.pop()
                region.append((cx, cy))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    xx, yy = cx + dx, cy + dy
                    if (0 <= xx < width and 0 <= yy < height and cls[yy][xx] == '.'
                            and not exterior[yy][xx] and (xx, yy) not in seen):
                        seen.add((xx, yy))
                        todo.append((xx, yy))
            if len(region) <= max_size:
                for cx, cy in region:
                    cls[cy][cx] = 'e'
    return cls


def dilate(cls, seeds, radius: int):
    height = len(cls)
    width = len(cls[0])
    mask = [[False] * width for _ in range(height)]
    for (x, y) in seeds:
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                xx, yy = x + dx, y + dy
                if 0 <= xx < width and 0 <= yy < height:
                    mask[yy][xx] = True
    return mask


def vote(cls, mask=None):
    grid = []
    for gy in range(ROWS):
        line = []
        for gx in range(COLS):
            counts = collections.Counter()
            for dy in range(S):
                for dx in range(S):
                    y, x = gy * S + dy, gx * S + dx
                    if mask is not None and mask[y][x]:
                        counts['?'] += 1
                        continue
                    counts[cls[y][x]] += 1
            total = sum(counts.values())
            if counts['?'] > total * 0.55:
                line.append('?')
                continue
            non_bg = {k: v for k, v in counts.items() if k not in ('.', '?')}
            if not non_bg or counts['.'] > total * 0.55:
                line.append('.')
                continue
            dark = sum(counts.get(k, 0) for k in DARK)
            if dark >= total * 0.3:
                line.append('o')
                continue
            line.append(max(non_bg.items(), key=lambda kv: kv[1])[0])
        grid.append(line)
    return grid


def resolve_unknown(grid):
    """装饰抠掉后留下的 `?`：与外部透明区连通的保持透明，被角色包围的用邻格补回。"""
    height = len(grid)
    width = len(grid[0])
    open_cells = {'.', '?'}
    exterior = [[False] * width for _ in range(height)]
    stack = []
    for y in range(height):
        for x in (0, width - 1):
            if grid[y][x] in open_cells and not exterior[y][x]:
                exterior[y][x] = True
                stack.append((x, y))
    for x in range(width):
        for y in (0, height - 1):
            if grid[y][x] in open_cells and not exterior[y][x]:
                exterior[y][x] = True
                stack.append((x, y))
    while stack:
        x, y = stack.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            xx, yy = x + dx, y + dy
            if (0 <= xx < width and 0 <= yy < height and grid[yy][xx] in open_cells
                    and not exterior[yy][xx]):
                exterior[yy][xx] = True
                stack.append((xx, yy))
    for _ in range(16):
        new = [row[:] for row in grid]
        changed = False
        for y in range(height):
            for x in range(width):
                if grid[y][x] != '?' or exterior[y][x]:
                    continue
                counts = collections.Counter(
                    n for n in neighbors(grid, x, y) if n not in open_cells
                )
                if counts:
                    new[y][x] = counts.most_common(1)[0][0]
                    changed = True
        grid = new
        if not changed:
            break
    return [['.' if ch == '?' else ch for ch in row] for row in grid]


def neighbors(grid, x: int, y: int):
    out = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx == 0 and dy == 0:
                continue
            xx, yy = x + dx, y + dy
            if 0 <= xx < len(grid[0]) and 0 <= yy < len(grid):
                out.append(grid[yy][xx])
    return out


def cleanup(grid):
    for _ in range(3):
        new = [row[:] for row in grid]
        changed = False
        for y in range(len(grid)):
            for x in range(len(grid[0])):
                ch = grid[y][x]
                if ch == '.':
                    continue
                if sum(1 for n in neighbors(grid, x, y) if n == ch) == 0:
                    counts = collections.Counter(n for n in neighbors(grid, x, y) if n != '.')
                    if counts:
                        new[y][x] = counts.most_common(1)[0][0]
                        changed = True
        grid = new
        if not changed:
            break
    for _ in range(2):
        new = [row[:] for row in grid]
        for y in range(len(grid)):
            for x in range(len(grid[0])):
                if grid[y][x] != '.':
                    continue
                ns = neighbors(grid, x, y)
                if ns and all(n != '.' for n in ns):
                    new[y][x] = collections.Counter(ns).most_common(1)[0][0]
        grid = new
    return grid


def finalize_dark(grid):
    """深色块：贴着透明边界的算描边，吻部内的算嘴线，其余算内部深色（眼睛、趾缝）。"""
    muzzle = {(x, y) for y in range(len(grid)) for x in range(len(grid[0])) if grid[y][x] == 'm'}
    for y in range(len(grid)):
        for x in range(len(grid[0])):
            if grid[y][x] != 'o':
                continue
            if '.' in neighbors(grid, x, y):
                continue
            near = any((x + dx, y + dy) in muzzle for dx in range(-2, 3) for dy in range(-2, 3))
            grid[y][x] = 'M' if near else 'k'
    return grid


def retint(grid):
    """把与叶片混在一起的棕色噪点（嫩芽茎部）并回叶色；耳内粉与口腔舌头分开记色。"""
    leafish = {'l', 'v', 'g', 'q'}
    muzzle = muzzle_box(grid)
    for y in range(len(grid)):
        for x in range(len(grid[0])):
            ch = grid[y][x]
            if ch in {'m', 'M'}:
                if sum(1 for n in neighbors(grid, x, y) if n in leafish) >= 2:
                    grid[y][x] = 'v'
                elif muzzle is not None and not (
                    muzzle[0] - 3 <= x <= muzzle[2] + 3 and muzzle[1] - 3 <= y <= muzzle[3] + 3
                ):
                    # 远离吻部的零星棕色（爪子等）并入爪色
                    grid[y][x] = 'i'
            elif ch == 'u':
                tongue = False
                if muzzle is not None:
                    x0, y0, x1, y1 = muzzle
                    tongue = x0 - 3 <= x <= x1 + 3 and y >= y0 + 3
                if not tongue:
                    grid[y][x] = 'p'
    return grid


def build(pixels, state: str, mask_deco: bool = True):
    cls = fill_interior(classify(pixels, state))
    mask = None
    if mask_deco and DECO[state]:
        seeds = [(x, y) for y in range(len(cls)) for x in range(len(cls[0])) if cls[y][x] in DECO[state]]
        mask = dilate(cls, seeds, 4)
    grid = vote(cls, mask)
    grid = resolve_unknown(grid)
    grid = cleanup(grid)
    grid = finalize_dark(grid)
    grid = retint(grid)
    return [''.join(row) for row in grid]


def components(grid, classes):
    height = len(grid)
    width = len(grid[0])
    seen = set()
    out = []
    for y in range(height):
        for x in range(width):
            if grid[y][x] not in classes or (x, y) in seen:
                continue
            stack = [(x, y)]
            seen.add((x, y))
            cells = []
            while stack:
                cx, cy = stack.pop()
                cells.append((cx, cy))
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        xx, yy = cx + dx, cy + dy
                        if (0 <= xx < width and 0 <= yy < height
                                and grid[yy][xx] in classes and (xx, yy) not in seen):
                            seen.add((xx, yy))
                            stack.append((xx, yy))
            out.append(cells)
    return out


def patches(grid, classes):
    """把装饰连通块抠成 patch：返回 [{x, y, rows}]，按从上到下、从左到右排序。"""
    result = []
    for cells in components(grid, classes):
        xs = [c[0] for c in cells]
        ys = [c[1] for c in cells]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        rows = []
        for y in range(y0, y1 + 1):
            rows.append(''.join(grid[y][x] if grid[y][x] in classes else '.' for x in range(x0, x1 + 1)))
        result.append({'x': x0, 'y': y0, 'rows': rows})
    result.sort(key=lambda p: (p['y'], p['x']))
    return result


def muzzle_box(grid):
    """吻部（棕色块）的外接框：取最大的 `m` 连通块，避免把爪子等处的零星棕色算进来。"""
    blocks = components(grid, {'m'})
    if not blocks:
        return None
    cells = max(blocks, key=len)
    xs = [c[0] for c in cells]
    ys = [c[1] for c in cells]
    return min(xs), min(ys), max(xs), max(ys)


def speaking_closed(idle_grid, speaking_grid):
    """speaking 闭嘴帧：抹掉张开的口腔，再把 idle 的整块吻部（鼻线 + 闭嘴嘴线）贴到同一位置。

    视觉稿的 speaking 头部比 idle 高两格，但张嘴区域正好覆盖 idle 吻部的落点，
    所以两帧之间脸不会跳位。
    """
    src = muzzle_box(idle_grid)
    dst = muzzle_box(speaking_grid)
    if not src or not dst:
        raise SystemExit('muzzle not found')
    sx0, sy0, sx1, sy1 = src
    dx0, dy0, _dx1, _dy1 = dst
    out = [list(row) for row in speaking_grid]
    tongue = [(x, y) for y in range(len(out)) for x in range(len(out[0])) if out[y][x] == 'u']
    bottom = max([y for (_x, y) in tongue], default=dy0)
    left = min([x for (x, _y) in tongue], default=dx0)
    right = max([x for (x, _y) in tongue], default=dx0)
    # 1) 口腔（舌头 + 口腔深色）整块还原成毛色，范围只取嘴部中线附近，避开两侧眼睛
    for y in range(dy0, bottom + 4):
        for x in range(left - 3, right + 4):
            if 0 <= y < len(out) and 0 <= x < len(out[0]) and out[y][x] in {'u', 'k', 'M', 'm', 'i', 'd'}:
                out[y][x] = 'f'
    # 2) 贴 idle 吻部
    for y in range(sy0, sy1 + 1):
        for x in range(sx0, sx1 + 1):
            ch = idle_grid[y][x]
            if ch in {'m', 'M'}:
                yy = dy0 + (y - sy0)
                xx = dx0 + (x - sx0)
                if 0 <= yy < len(out) and 0 <= xx < len(out[0]):
                    out[yy][xx] = ch
    return [''.join(row) for row in out]


def merge_count(grid) -> int:
    rows = len(grid)
    cols = len(grid[0])
    used = [[False] * cols for _ in range(rows)]
    count = 0
    for y in range(rows):
        for x in range(cols):
            ch = grid[y][x]
            if ch == '.' or used[y][x]:
                continue
            width = 1
            while x + width < cols and grid[y][x + width] == ch and not used[y][x + width]:
                width += 1
            height = 1
            extend = True
            while extend and y + height < rows:
                for i in range(width):
                    if grid[y + height][x + i] != ch or used[y + height][x + i]:
                        extend = False
                        break
                if extend:
                    height += 1
            for yy in range(y, y + height):
                for xx in range(x, x + width):
                    used[yy][xx] = True
            count += 1
    return count


def ts_rows(rows) -> str:
    return '[\n' + ''.join("    '%s',\n" % row for row in rows) + '  ]'


def ts_patch(patch) -> str:
    return '  { x: %d, y: %d, rows: %s }' % (patch['x'], patch['y'], ts_rows(patch['rows']).replace('\n', '\n  '))


def main() -> None:
    _w, _h, pixels = read_png(SRC)
    base = {state: build(pixels, state, mask_deco=True) for state in STATES}
    full = {state: build(pixels, state, mask_deco=False) for state in STATES}

    for state, grid in base.items():
        if DECO[state]:
            residue = {ch for row in grid for ch in row} & DECO[state]
            if residue:
                raise SystemExit('%s 底图残留装饰色: %s' % (state, residue))

    wedges = patches(full['listening'], {'S'})
    question = patches(full['thinking'], {'A', 'a'})
    stars = patches(full['happy'], {'S'})
    swirl = patches(full['sad'], {'w'})
    tears = patches(full['sad'], {'r'})
    if len(wedges) != 3 or len(question) != 1 or len(stars) != 3 or len(swirl) != 1 or len(tears) != 2:
        raise SystemExit('装饰块数量异常: wedges=%d question=%d stars=%d swirl=%d tears=%d'
                         % (len(wedges), len(question), len(stars), len(swirl), len(tears)))

    closed = speaking_closed(base['idle'], base['speaking'])

    lines = []
    lines.append('/**')
    lines.append(' * 卡皮巴拉像素网格数据（由 scripts/extract_kapi_pet.py 从 kapi.png 提取，勿手工编辑）。')
    lines.append(' * 每格一个字符，对应 pet_palette.ts 的 CHAR_KIND；`.` 为透明（背景不落任何底色）。')
    lines.append(' */')
    lines.append('')
    lines.append("export type KapiState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'happy' | 'sad';")
    lines.append('')
    lines.append('export interface KapiPatch {')
    lines.append('  readonly x: number;')
    lines.append('  readonly y: number;')
    lines.append('  readonly rows: readonly string[];')
    lines.append('}')
    lines.append('')
    lines.append('export const KAPI_GRID = { width: %d, height: %d } as const;' % (COLS, ROWS))
    lines.append('')
    lines.append('/** 各状态的角色底图：身体、五官、嫩芽、草与地面投影；状态装饰由动画层绘制。 */')
    lines.append('export const KAPI_BASE: Record<KapiState, readonly string[]> = {')
    for state in STATES:
        lines.append("  %s: %s," % (state, ts_rows(base[state])))
    lines.append('};')
    lines.append('')
    lines.append('/** speaking 闭嘴帧：吻部换回 idle 的闭口画法。 */')
    lines.append('export const KAPI_SPEAKING_CLOSED: readonly string[] = %s;' % ts_rows(closed))
    lines.append('')
    lines.append('/** 喊话楔形（listening 黄 / speaking 蓝共用形状），自上而下三枚。 */')
    lines.append('export const KAPI_WEDGES: readonly KapiPatch[] = [')
    for patch in wedges:
        lines.append(ts_patch(patch) + ',')
    lines.append('];')
    lines.append('')
    lines.append('/** thinking 的问号。 */')
    lines.append('export const KAPI_QUESTION: KapiPatch = %s;' % ts_patch(question[0]).strip())
    lines.append('')
    lines.append('/** happy 的星星。 */')
    lines.append('export const KAPI_STARS: readonly KapiPatch[] = [')
    for patch in stars:
        lines.append(ts_patch(patch) + ',')
    lines.append('];')
    lines.append('')
    lines.append('/** sad 的漩涡。 */')
    lines.append('export const KAPI_SWIRL: KapiPatch = %s;' % ts_patch(swirl[0]).strip())
    lines.append('')
    lines.append('/** sad 的两道泪痕（动画层按相位截取行段，呈现滑落）。 */')
    lines.append('export const KAPI_TEARS: readonly KapiPatch[] = [')
    for patch in tears:
        lines.append(ts_patch(patch) + ',')
    lines.append('];')
    lines.append('')

    with open(OUT, 'w', encoding='utf-8') as handle:
        handle.write('\n'.join(lines))

    for state in STATES:
        print('%-10s rects=%d' % (state, merge_count(base[state])))
    print('speaking-closed rects=%d' % merge_count(closed))
    print('grid %dx%d -> %s' % (COLS, ROWS, os.path.relpath(OUT, ROOT)))


if __name__ == '__main__':
    main()
