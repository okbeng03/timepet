/**
 * 城堡背景（像素风）：远景云层与山丘、中景城堡与树木、近景草地与小径。
 * 三层分别成组，云朵用 ref 直接位移，避免每帧重渲染整棵场景树。
 */

import { useEffect, useMemo, useRef } from 'react';
import { Group, Rect } from 'react-konva';
import type Konva from 'konva';

import type { ComponentRenderProps } from '../schema/registry';
import { buildScenePalette, type ScenePalette } from './scene_palette';

/** [x, y, w, h, fill] */
type Block = [number, number, number, number, string];

interface TowerColors {
  body: string;
  light: string;
  shade: string;
  roof: string;
  roofLight: string;
  window: string;
}

const DESIGN_WIDTH = 800;
const CLOUD_DRIFT_SPAN = 900;
/** 云朵横向漂移速度：像素/毫秒。 */
const CLOUD_SPEED = 0.004;
/** 云层重绘间隔（毫秒），约 25fps。 */
const CLOUD_FRAME_MS = 40;

function push(
  list: Block[],
  x: number,
  y: number,
  w: number,
  h: number,
  fill: string,
): void {
  if (w <= 0 || h <= 0) {
    return;
  }
  list.push([x, y, w, h, fill]);
}

function cloudBlocks(x: number, y: number, scale: number, palette: ScenePalette): Block[] {
  const unit = Math.round(8 * scale);
  const blocks: Block[] = [];
  // 底座 + 左右与顶部鼓起，阶梯状更接近像素云的轮廓
  push(blocks, x + unit * 0.5, y + unit * 1.6, unit * 5, unit * 1.8, palette.cloud);
  push(blocks, x + unit * 1.4, y + unit * 0.6, unit * 3.2, unit * 2, palette.cloud);
  push(blocks, x + unit * 2.4, y - unit * 0.4, unit * 1.8, unit * 1.6, palette.cloud);
  push(blocks, x, y + unit * 0.9, unit * 1.8, unit * 1.7, palette.cloud);
  push(blocks, x + unit * 3.9, y + unit * 0.7, unit * 1.9, unit * 1.9, palette.cloud);
  push(blocks, x + unit * 0.5, y + unit * 3.2, unit * 5, unit * 0.6, palette.cloudShade);
  return blocks;
}

/** 云朵铺满两屏宽度：漂移 900px 后与原图重合，实现无缝衔接。 */
function buildClouds(palette: ScenePalette): Block[] {
  const seeds: Array<[number, number, number]> = [
    [36, 84, 1],
    [232, 62, 1.4],
    [472, 104, 0.78],
    [628, 52, 1.15],
    [96, 158, 0.86],
    [686, 168, 0.68],
    [520, 30, 0.9],
  ];
  const blocks: Block[] = [];
  for (const [x, y, scale] of seeds) {
    blocks.push(...cloudBlocks(x, y, scale, palette));
    blocks.push(...cloudBlocks(x + CLOUD_DRIFT_SPAN, y, scale, palette));
  }
  return blocks;
}

/** 阶梯状山丘：每层收窄，保持像素块的硬边。 */
function moundBlocks(
  centerX: number,
  baseY: number,
  width: number,
  height: number,
  fill: string,
): Block[] {
  const steps = 6;
  const blocks: Block[] = [];
  for (let index = 0; index < steps; index += 1) {
    const stepHeight = height / steps;
    const stepWidth = width * (1 - index / steps);
    push(
      blocks,
      centerX - stepWidth / 2,
      baseY - stepHeight * (index + 1),
      stepWidth,
      stepHeight + 1,
      fill,
    );
  }
  return blocks;
}

/** 尖顶自下而上收窄的阶梯比例（0 细、1 宽），形成真正的锥形屋顶。 */
const ROOF_STEPS = [0.34, 0.5, 0.66, 0.82, 0.94, 1] as const;

function towerBlocks(
  x: number,
  y: number,
  width: number,
  height: number,
  colors: TowerColors,
): Block[] {
  const blocks: Block[] = [];
  const roofHeight = height * 0.36;
  const bodyY = y + roofHeight;
  const bodyHeight = height - roofHeight;

  const steps = ROOF_STEPS.length;
  for (let index = 0; index < steps; index += 1) {
    const stepWidth = width * (ROOF_STEPS[index] ?? 1);
    push(
      blocks,
      x + (width - stepWidth) / 2,
      y + (roofHeight / steps) * index,
      stepWidth,
      roofHeight / steps + 1,
      colors.roof,
    );
  }
  // 屋顶左侧受光面 + 屋檐压线
  push(blocks, x + width * 0.2, y + roofHeight * 0.62, Math.max(2, width * 0.08), roofHeight * 0.3, colors.roofLight);
  push(blocks, x, bodyY - 3, width, 3, colors.roof);

  push(blocks, x, bodyY, width, bodyHeight, colors.body);
  push(blocks, x, bodyY, Math.max(3, width * 0.13), bodyHeight, colors.light);
  push(blocks, x + width * 0.83, bodyY, width * 0.17, bodyHeight, colors.shade);
  push(blocks, x, bodyY + bodyHeight - 3, width, 3, colors.shade);

  const windowWidth = Math.max(4, width * 0.15);
  const windowHeight = Math.max(6, bodyHeight * 0.12);
  push(blocks, x + width * 0.42, bodyY + bodyHeight * 0.3, windowWidth, windowHeight, colors.window);
  push(blocks, x + width * 0.42, bodyY + bodyHeight * 0.58, windowWidth, windowHeight, colors.window);

  return blocks;
}

function wallBlocks(
  x: number,
  y: number,
  width: number,
  height: number,
  colors: { body: string; light: string; shade: string; window: string },
): Block[] {
  const blocks: Block[] = [];
  push(blocks, x, y, width, height, colors.body);
  push(blocks, x, y, width, Math.max(2, height * 0.12), colors.light);
  push(blocks, x, y + height - Math.max(2, height * 0.14), width, Math.max(2, height * 0.14), colors.shade);

  const teeth = Math.max(3, Math.floor(width / 16));
  const toothWidth = width / (teeth * 2 - 1);
  for (let index = 0; index < teeth; index += 1) {
    push(blocks, x + toothWidth * index * 2, y - toothWidth * 0.7, toothWidth, toothWidth * 0.9, colors.body);
  }

  for (let index = 0; index < teeth - 1; index += 1) {
    const slitX = x + toothWidth * (index * 2 + 1.4);
    push(blocks, slitX, y + height * 0.4, Math.max(3, toothWidth * 0.5), Math.max(4, height * 0.3), colors.window);
  }
  return blocks;
}

function flagBlocks(x: number, y: number, height: number, palette: ScenePalette): Block[] {
  const blocks: Block[] = [];
  push(blocks, x, y, 3, height, palette.stoneShade);
  push(blocks, x + 3, y, 22, 12, palette.flower);
  push(blocks, x + 3, y + 12, 12, 5, palette.flower);
  push(blocks, x + 3, y, 22, 3, palette.flowerCore);
  return blocks;
}

function treeBlocks(x: number, baseY: number, scale: number, palette: ScenePalette): Block[] {
  const blocks: Block[] = [];
  const trunkWidth = Math.max(4, 6 * scale);
  const trunkHeight = 20 * scale;
  push(blocks, x - trunkWidth / 2, baseY - trunkHeight, trunkWidth, trunkHeight, palette.trunk);

  const unit = 6 * scale;
  const crownY = baseY - trunkHeight;
  push(blocks, x - unit * 5, crownY - unit * 2, unit * 10, unit * 2, palette.leafDark);
  push(blocks, x - unit * 6, crownY - unit * 4, unit * 12, unit * 2, palette.leaf);
  push(blocks, x - unit * 4, crownY - unit * 6, unit * 8, unit * 2, palette.leafLight);
  push(blocks, x - unit * 2, crownY - unit * 7, unit * 4, unit, palette.leafLight);
  return blocks;
}

function bushBlocks(x: number, baseY: number, scale: number, palette: ScenePalette): Block[] {
  const unit = 7 * scale;
  const blocks: Block[] = [];
  push(blocks, x, baseY - unit, unit * 4, unit, palette.leafDark);
  push(blocks, x - unit * 0.5, baseY - unit * 2, unit * 5, unit, palette.leaf);
  push(blocks, x, baseY - unit * 2.6, unit * 3, unit * 0.8, palette.leafLight);
  return blocks;
}

function flowerBlocks(x: number, y: number, palette: ScenePalette): Block[] {
  const blocks: Block[] = [];
  push(blocks, x, y, 4, 4, palette.cloud);
  push(blocks, x - 3, y + 3, 10, 2, palette.cloud);
  push(blocks, x + 1, y + 1, 2, 2, palette.flower);
  return blocks;
}

function fenceBlocks(x: number, baseY: number, width: number, palette: ScenePalette): Block[] {
  const blocks: Block[] = [];
  push(blocks, x, baseY - 26, width, 4, palette.wood);
  push(blocks, x, baseY - 14, width, 4, palette.wood);
  for (let offset = 0; offset <= width; offset += 18) {
    push(blocks, x + offset, baseY - 30, 4, 30, palette.wood);
  }
  return blocks;
}

function buildFarLayer(palette: ScenePalette): Block[] {
  const blocks: Block[] = [];
  blocks.push(...moundBlocks(90, 398, 360, 70, palette.hillFar));
  blocks.push(...moundBlocks(360, 404, 320, 60, palette.hillMid));
  blocks.push(...moundBlocks(690, 394, 340, 76, palette.hillFar));
  blocks.push(...moundBlocks(232, 398, 110, 30, palette.farTree));
  blocks.push(...moundBlocks(500, 402, 90, 24, palette.farTree));

  const farTower: TowerColors = {
    body: palette.farStone,
    light: palette.farStone,
    shade: palette.farStoneShade,
    roof: palette.farRoof,
    roofLight: palette.farRoof,
    window: palette.farStoneShade,
  };
  blocks.push(...towerBlocks(186, 292, 46, 104, farTower));
  blocks.push(...towerBlocks(348, 304, 38, 88, farTower));
  blocks.push(...towerBlocks(430, 318, 30, 72, farTower));
  blocks.push(...towerBlocks(520, 312, 34, 80, farTower));
  blocks.push(...towerBlocks(586, 286, 52, 110, farTower));
  blocks.push(...wallBlocks(244, 372, 110, 24, {
    body: palette.farStone,
    light: palette.farStone,
    shade: palette.farStoneShade,
    window: palette.farStoneShade,
  }));
  blocks.push(...wallBlocks(466, 372, 130, 24, {
    body: palette.farStone,
    light: palette.farStone,
    shade: palette.farStoneShade,
    window: palette.farStoneShade,
  }));
  return blocks;
}

function buildMidLayer(palette: ScenePalette): Block[] {
  const blocks: Block[] = [];
  const nearTower: TowerColors = {
    body: palette.stone,
    light: palette.stoneLight,
    shade: palette.stoneShade,
    roof: palette.roof,
    roofLight: palette.roofLight,
    window: palette.window,
  };
  const wallColors = {
    body: palette.stone,
    light: palette.stoneHighlight,
    shade: palette.stoneShade,
    window: palette.window,
  };

  blocks.push(...towerBlocks(24, 282, 104, 150, nearTower));
  blocks.push(...towerBlocks(0, 322, 48, 110, nearTower));
  blocks.push(...wallBlocks(126, 386, 92, 42, wallColors));
  blocks.push(...flagBlocks(52, 238, 44, palette));

  blocks.push(...towerBlocks(236, 318, 60, 96, nearTower));
  blocks.push(...flagBlocks(256, 282, 36, palette));
  blocks.push(...wallBlocks(304, 386, 150, 40, wallColors));

  blocks.push(...towerBlocks(628, 272, 110, 160, nearTower));
  blocks.push(...towerBlocks(728, 296, 64, 136, nearTower));
  blocks.push(...wallBlocks(684, 372, 66, 58, wallColors));
  blocks.push(...flagBlocks(668, 232, 40, palette));

  blocks.push(...treeBlocks(186, 418, 1.1, palette));
  blocks.push(...treeBlocks(598, 416, 0.9, palette));
  blocks.push(...treeBlocks(318, 422, 0.8, palette));
  blocks.push(...treeBlocks(468, 424, 0.7, palette));
  blocks.push(...bushBlocks(372, 418, 1, palette));
  blocks.push(...bushBlocks(524, 422, 0.9, palette));
  blocks.push(...bushBlocks(772, 418, 1, palette));
  blocks.push(...bushBlocks(240, 424, 0.8, palette));
  return blocks;
}

function buildNearLayer(palette: ScenePalette): Block[] {
  const blocks: Block[] = [];
  blocks.push(...moundBlocks(120, 474, 460, 66, palette.grassLight));
  push(blocks, 0, 406, DESIGN_WIDTH, 74, palette.grass);
  push(blocks, 0, 406, DESIGN_WIDTH, 6, palette.grassLight);
  push(blocks, 0, 462, DESIGN_WIDTH, 18, palette.grassDark);
  for (let x = 14; x < DESIGN_WIDTH; x += 46) {
    push(blocks, x, 430 + ((x / 46) % 3) * 8, 18, 4, palette.grassDark);
  }

  // 宠物脚下的草坡露台：像素草皮压顶，向下融进草地
  push(blocks, 492, 386, 264, 8, palette.grass);
  push(blocks, 492, 394, 264, 12, palette.grassDark);
  push(blocks, 492, 406, 264, 10, palette.grassDark);
  for (let x = 500; x < 748; x += 34) {
    push(blocks, x, 382, 12, 5, palette.grass);
    push(blocks, x + 7, 378, 5, 6, palette.grassLight);
  }

  blocks.push(...fenceBlocks(58, 462, 112, palette));
  blocks.push(...bushBlocks(296, 448, 1.1, palette));
  blocks.push(...bushBlocks(556, 452, 0.9, palette));
  blocks.push(...bushBlocks(660, 446, 1, palette));

  const flowers: Array<[number, number]> = [
    [58, 462],
    [92, 472],
    [142, 456],
    [214, 468],
    [330, 470],
    [612, 462],
    [700, 452],
    [746, 470],
  ];
  for (const [x, y] of flowers) {
    blocks.push(...flowerBlocks(x, y, palette));
  }
  return blocks;
}

function renderBlocks(blocks: Block[], keyPrefix: string) {
  return blocks.map(([x, y, w, h, fill], index) => (
    <Rect
      key={`${keyPrefix}-${index}`}
      x={Math.round(x)}
      y={Math.round(y)}
      width={Math.max(1, Math.round(w))}
      height={Math.max(1, Math.round(h))}
      fill={fill}
      perfectDrawEnabled={false}
    />
  ));
}

export function SceneComponent({ width, height, theme }: ComponentRenderProps) {
  const palette = useMemo(() => buildScenePalette(theme.colors), [theme.colors]);
  const clouds = useMemo(() => buildClouds(palette), [palette]);
  const far = useMemo(() => buildFarLayer(palette), [palette]);
  const mid = useMemo(() => buildMidLayer(palette), [palette]);
  const near = useMemo(() => buildNearLayer(palette), [palette]);
  const cloudRef = useRef<Konva.Group | null>(null);

  useEffect(() => {
    const group = cloudRef.current;
    const layer = group?.getLayer();
    if (!group || !layer) {
      return undefined;
    }
    let offset = 0;
    let last = performance.now();
    let frame = 0;
    const step = (now: number) => {
      // 云朵慢速漂移：约 25fps 重绘，避免树莓派上每帧刷新整层
      if (now - last >= CLOUD_FRAME_MS) {
        offset = (offset + (now - last) * CLOUD_SPEED) % CLOUD_DRIFT_SPAN;
        last = now;
        group.x(-offset);
        layer.batchDraw();
      }
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <Group>
      <Rect
        width={width}
        height={height}
        fillLinearGradientStartPoint={{ x: 0, y: 0 }}
        fillLinearGradientEndPoint={{ x: 0, y: height * 0.82 }}
        fillLinearGradientColorStops={[0, palette.skyTop, 0.55, palette.skyBottom, 1, palette.skyBottom]}
        perfectDrawEnabled={false}
      />
      <Group ref={cloudRef}>{renderBlocks(clouds, 'cloud')}</Group>
      <Group>{renderBlocks(far, 'far')}</Group>
      <Group>{renderBlocks(mid, 'mid')}</Group>
      <Group>{renderBlocks(near, 'near')}</Group>
    </Group>
  );
}
