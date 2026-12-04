/** 欧布宠物：六态矢量数据由视觉稿追踪生成，随 bounds 等比缩放（FR-039）。 */

import { useEffect, useState } from 'react';
import { Group, Path } from 'react-konva';

import { LevelBadge } from './level';
import { OUBU_DECOR_FILLS, OUBU_FRAMES, type OubuVectorPath } from './oubu_sprite';
import { isPetState, petFrame, type PetState } from './pet_sprite';

import type { UserContext } from '../schema/render_context';
import type { ComponentRenderProps } from '../schema/registry';

export const OBU_PET_KEY = 'oubu';

const PET_FRAME_INTERVAL_MS = 200;
const ANIMATION_INTERVAL_MS = 50;

interface Point {
  x: number;
  y: number;
}

interface DecorTransform {
  x?: number;
  y?: number;
  offsetX?: number;
  offsetY?: number;
  scaleX?: number;
  scaleY?: number;
  rotation?: number;
  opacity?: number;
}

function pathStart(path: OubuVectorPath): Point {
  const match = /^M([\d.]+),([\d.]+)/.exec(path.data);
  return { x: Number(match?.[1] ?? 0), y: Number(match?.[2] ?? 0) };
}

function isDecorPath(state: PetState, path: OubuVectorPath): boolean {
  const fills = OUBU_DECOR_FILLS[state];
  if (!fills?.includes(path.fill)) {
    return false;
  }
  const { x, y } = pathStart(path);
  if (state === 'speaking') {
    return x > 280;
  }
  if (state === 'sad') {
    return y >= 120 && y <= 160;
  }
  return true;
}

function decorTransform(state: PetState, tick: number, index: number, start: Point): DecorTransform {
  switch (state) {
    case 'listening':
    case 'speaking': {
      const wave = Math.sin(tick * 0.14 + index * 1.4);
      return {
        x: start.x + wave * 5,
        y: start.y - wave * 2,
        offsetX: start.x,
        offsetY: start.y,
        scaleX: 1 + wave * 0.12,
        scaleY: 1 + wave * 0.12,
        opacity: 0.85 + (wave + 1) * 0.075,
      };
    }
    case 'thinking': {
      const pivot = { x: 300, y: 60 };
      const float = Math.sin(tick * 0.09) * 4;
      return {
        x: pivot.x,
        y: pivot.y + float,
        offsetX: pivot.x,
        offsetY: pivot.y,
        rotation: Math.sin(tick * 0.06) * 6,
      };
    }
    case 'happy': {
      const pulse = (Math.sin(tick * 0.12 + index * 1.1) + 1) / 2;
      const scale = 0.82 + pulse * 0.28;
      return {
        x: start.x,
        y: start.y - pulse * 3,
        offsetX: start.x,
        offsetY: start.y,
        scaleX: scale,
        scaleY: scale,
        rotation: Math.sin(tick * 0.07 + index) * 12,
      };
    }
    case 'sad': {
      const pair = Math.floor(index / 2);
      const fall = ((tick * 0.7 + pair * 18) % 36) / 36;
      return {
        x: start.x,
        y: start.y + fall * 18,
        offsetX: start.x,
        offsetY: start.y,
        scaleX: 1 - fall * 0.15,
        scaleY: 1 - fall * 0.15,
        opacity: 1 - fall * 0.65,
      };
    }
    default:
      return {};
  }
}

/** avatar_ref 是用户默认宠物的唯一来源。 */
export function isOubuPetUser(user?: UserContext): boolean {
  return user?.avatarRef === OBU_PET_KEY;
}

export function OubuPetComponent({ user, width, height, theme }: ComponentRenderProps) {
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setTick((value) => value + 1), ANIMATION_INTERVAL_MS);
    return () => clearInterval(timer);
  }, []);

  const state: PetState = isPetState(user?.petState ?? 'idle')
    ? (user?.petState as PetState)
    : 'idle';
  const frame = OUBU_FRAMES[state];
  const animation = petFrame(
    state,
    Math.floor(tick / (PET_FRAME_INTERVAL_MS / ANIMATION_INTERVAL_MS)),
  );
  const level = user?.level ?? 1;
  const scale = Math.min(width / frame.width, height / frame.height);
  const offsetX = Math.round((width - frame.width * scale) / 2);
  const offsetY = Math.round((height - frame.height * scale) / 2);

  // 首条路径是视觉稿追踪时带入的白色底，宠物本体无需自带背景。
  const paths = frame.paths.slice(1);
  const decor = paths
    .filter((path) => isDecorPath(state, path))
    .map((path) => ({ path, start: pathStart(path) }));
  decor.sort((a, b) =>
    state === 'listening' || state === 'speaking'
      ? a.start.y - b.start.y
      : a.start.x - b.start.x,
  );
  const decorPaths = new Set(decor.map(({ path }) => path));
  const staticPaths = paths.filter((path) => !decorPaths.has(path));

  return (
    <Group>
      <Group
        x={offsetX}
        y={offsetY + Math.round(animation.bob * scale * 1.5)}
        scaleX={scale}
        scaleY={scale}
        listening={false}
      >
        {staticPaths.map((path, index) => (
          <Path key={`${state}-${index}`} data={path.data} fill={path.fill} />
        ))}
        {decor.map(({ path, start }, index) => (
          <Path
            key={`${state}-decor-${index}`}
            data={path.data}
            fill={path.fill}
            {...decorTransform(state, tick, index, start)}
          />
        ))}
      </Group>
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
