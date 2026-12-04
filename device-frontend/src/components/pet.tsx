/** pet 组件：卡皮巴拉像素形象 + 六态动画，矢量块随 bounds 自适应（FR-039）。 */

import { useEffect, useMemo, useState } from 'react';
import { Group, Rect } from 'react-konva';

import { LevelBadge, paletteForLevel } from './level';
import { PET_PALETTE } from './pet_palette';
import {
  PET_GRID,
  isPetState,
  petFrame,
  petGridEdges,
  petPixels,
  type PetState,
} from './pet_sprite';

import type { ComponentRenderProps } from '../schema/registry';

export { PET_PALETTE } from './pet_palette';
export {
  PET_ANIMATION_FRAMES,
  PET_GRID,
  PET_STATES,
  isPetState,
  petFrame,
  petGridEdges,
  petPixels,
} from './pet_sprite';
export type {
  EyeShape,
  MouthShape,
  PetFrame,
  PetPixel,
  PetState,
} from './pet_sprite';
export type { PixelKind } from './pet_palette';

const ANIMATION_INTERVAL_MS = 200;

export function PetComponent({ user, width, height, theme }: ComponentRenderProps) {
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setTick((value) => value + 1), ANIMATION_INTERVAL_MS);
    return () => clearInterval(timer);
  }, []);

  const state: PetState = isPetState(user?.petState ?? 'idle')
    ? (user?.petState as PetState)
    : 'idle';
  const frame = useMemo(() => petFrame(state, tick), [state, tick]);
  const level = user?.level ?? 1;
  const palette = useMemo(() => paletteForLevel(level, PET_PALETTE), [level]);
  // 装饰随 8 帧相位重建；整体上下浮动只改 offsetY，不重建像素表。
  const pixels = useMemo(() => petPixels(frame), [frame]);

  // 整数倍缩放：每个像素块等宽，避免非整数 unit 造成 4/5px 交替的锯齿边
  const unit = Math.max(1, Math.floor(Math.min(width / PET_GRID.width, height / PET_GRID.height)));
  // 浮动偏移同样取整，否则动画期间所有色块又会落到半像素上。
  const offsetX = Math.round((width - unit * PET_GRID.width) / 2);
  const offsetY =
    Math.round((height - unit * PET_GRID.height) / 2) + Math.round(frame.bob * unit * 0.35);
  const columns = useMemo(() => petGridEdges(offsetX, unit, PET_GRID.width), [offsetX, unit]);
  const rows = useMemo(() => petGridEdges(offsetY, unit, PET_GRID.height), [offsetY, unit]);

  return (
    <Group>
      {pixels.map((pixel) => {
        const left = columns[pixel.x] ?? offsetX;
        const top = rows[pixel.y] ?? offsetY;
        return (
          <Rect
            key={`${pixel.kind}-${pixel.x}-${pixel.y}`}
            x={left}
            y={top}
            width={(columns[pixel.x + pixel.w] ?? left) - left}
            height={(rows[pixel.y + pixel.h] ?? top) - top}
            fill={palette[pixel.kind]}
            perfectDrawEnabled={false}
          />
        );
      })}
      <LevelBadge
        level={level}
        x={0}
        y={Math.max(0, height - 20)}
        theme={theme}
        celebrating={user?.celebrating}
      />
    </Group>
  );
}
