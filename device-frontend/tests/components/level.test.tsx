import { describe, expect, it, vi } from 'vitest';

vi.mock('react-konva', () => ({
  Group: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
  Rect: () => <i />,
  Text: () => <span />,
}));

import { PET_PALETTE } from '../../src/components/pet_palette';
import { levelForPoints, paletteForLevel, petComponentForLevel } from '../../src/components/level';

describe('等级徽章与宠物换装（T103）', () => {
  it('按积分阈值推导等级', () => {
    expect(levelForPoints(0)).toBe(1);
    expect(levelForPoints(49)).toBe(1);
    expect(levelForPoints(50)).toBe(2);
    expect(levelForPoints(150)).toBe(3);
  });

  it('等级对应分级宠物组件 id', () => {
    expect(petComponentForLevel(1)).toBe('pet');
    expect(petComponentForLevel(2)).toBe('pet-l2');
  });

  it('升级后宠物色板发生改变（换装）', () => {
    const next = paletteForLevel(2, PET_PALETTE);
    expect(next.sparkle).not.toBe(PET_PALETTE.sparkle);
    expect(next.fur).toBe(PET_PALETTE.fur);
  });
});
