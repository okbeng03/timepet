import { render } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-konva', () => {
  const Passthrough = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    Stage: Passthrough,
    Layer: Passthrough,
    Group: Passthrough,
    Rect: () => <i data-testid="rect" />,
    Circle: () => <i data-testid="circle" />,
    Ellipse: () => <i data-testid="ellipse" />,
    Arc: () => <i data-testid="arc" />,
    Path: () => <i data-testid="path" />,
    Line: () => <i data-testid="line" />,
    Text: ({ text }: { text?: string }) => <span data-testid="konva-text">{text}</span>,
  };
});

import {
  CountdownComponent,
  RING_SEGMENTS,
  arcPoints,
  countdownZone,
  formatRemaining,
  phaseIcon,
  ringSegments,
  ringZone,
  segmentScale,
} from '../../src/components/countdown';
import { DateComponent, formatDate } from '../../src/components/date';
import {
  PET_PALETTE,
  PetComponent,
  petFrame,
  petGridEdges,
  petPixels,
} from '../../src/components/pet';
import { StatusComponent, formatStatus } from '../../src/components/status';
import { TimeComponent, formatTime, timeFontSize } from '../../src/components/time';
import { VoiceComponent, voiceText } from '../../src/components/voice';
import { DEFAULT_THEME } from '../../src/schema/default_theme';
import type { ComponentRenderProps } from '../../src/schema/registry';
import type { RenderContext, UserContext } from '../../src/schema/render_context';

const theme = DEFAULT_THEME.tokens;

function makeUser(overrides: Partial<UserContext> = {}): UserContext {
  return {
    userId: 'user1',
    userState: 'normal',
    petState: 'idle',
    level: 1,
    pointsTotal: 0,
    wakeWord: '卡皮',
    voice: { phase: 'idle' },
    countdown: null,
    pomodoro: null,
    usageLimit: { reached: false, remaining: 5 },
    status: { hasAlarm: false, pendingTaskCount: 0 },
    ...overrides,
  };
}

function makeProps(overrides: Partial<ComponentRenderProps> = {}): ComponentRenderProps {
  const user = overrides.user ?? makeUser();
  const context: RenderContext = {
    mode: 'normal',
    layout: 'single',
    activeUserId: 'user1',
    users: [user],
    transition: null,
    theme,
  };
  return {
    instance: {
      id: 'inst-1',
      component: 'demo',
      bounds: [0, 0, 320, 120],
    },
    context,
    user,
    width: 320,
    height: 120,
    theme,
    ...overrides,
  };
}

describe('date 组件', () => {
  it('格式化年月日与星期', () => {
    expect(formatDate(new Date(2026, 10, 6))).toBe('2026年11月6日 周五');
  });

  it('渲染年月日', () => {
    const { getByTestId } = render(<DateComponent {...makeProps()} />);
    expect(getByTestId('konva-text').textContent).toContain('2026年');
  });
});

describe('time 组件', () => {
  it('24 小时制 HH:mm', () => {
    expect(formatTime(new Date(2026, 10, 6, 9, 5))).toBe('09:05');
    expect(formatTime(new Date(2026, 10, 6, 23, 59))).toBe('23:59');
  });

  it('字号随 bounds 缩放', () => {
    expect(timeFontSize(320, 120)).toBeGreaterThan(timeFontSize(160, 120));
  });

  it('渲染 HH:mm', () => {
    const { getByTestId } = render(<TimeComponent {...makeProps()} />);
    expect(getByTestId('konva-text').textContent).toMatch(/^\d{2}:\d{2}$/);
  });
});

describe('status 组件', () => {
  it('文案包含闹钟与待办数', () => {
    expect(formatStatus(true, 3)).toContain('已设闹钟');
    expect(formatStatus(true, 3)).toContain('3');
    expect(formatStatus(false, 0)).toContain('无闹钟');
  });

  it('渲染用户状态', () => {
    const props = makeProps({
      user: makeUser({ status: { hasAlarm: true, pendingTaskCount: 3 } }),
    });
    const { getAllByTestId } = render(<StatusComponent {...props} />);
    const content = getAllByTestId('konva-text')
      .map((node) => node.textContent ?? '')
      .join(' ');
    expect(content).toContain('已设闹钟');
    expect(content).toContain('待办 3');
  });
});

describe('countdown 组件', () => {
  it('四档阈值：≥50% 蓝、25% 绿、10% 黄、<10% 红', () => {
    const thresholds = theme.countdown;
    expect(countdownZone(0.6, thresholds)).toBe('blue');
    expect(countdownZone(0.5, thresholds)).toBe('blue');
    expect(countdownZone(0.3, thresholds)).toBe('green');
    expect(countdownZone(0.15, thresholds)).toBe('yellow');
    expect(countdownZone(0.05, thresholds)).toBe('red');
  });

  it('中心时间格式 mm:ss', () => {
    expect(formatRemaining(65)).toBe('01:05');
    expect(formatRemaining(0)).toBe('00:00');
  });

  it('番茄阶段用 icon 区分工作/休息', () => {
    expect(phaseIcon('focus')).toBe('🍅');
    expect(phaseIcon('break')).toBe('☕');
    expect(phaseIcon(undefined)).toBeNull();
  });

  it('色环四色等分，起点红、满格蓝', () => {
    expect(ringZone(segmentScale(0))).toBe('red');
    expect(ringZone(segmentScale(RING_SEGMENTS - 1))).toBe('blue');

    const segments = ringSegments(1, 100, 100, 40, theme.colors);
    const countOf = (color: string): number =>
      segments.filter((segment) => segment.color === color).length;
    expect(countOf(theme.colors.warning)).toBe(RING_SEGMENTS / 4);
    expect(countOf(theme.colors.accent)).toBe(RING_SEGMENTS / 4);
    expect(countOf(theme.colors.success)).toBe(RING_SEGMENTS / 4);
    expect(countOf(theme.colors.primary)).toBe(RING_SEGMENTS / 4);
  });

  it('剩余比例决定点亮段数', () => {
    const segments = ringSegments(0.5, 100, 100, 40, theme.colors);
    expect(segments).toHaveLength(RING_SEGMENTS);
    expect(segments.filter((segment) => segment.lit)).toHaveLength(RING_SEGMENTS / 2);
    expect(segments[0]?.color).toBe(theme.colors.warning);
    expect(segments[RING_SEGMENTS - 1]?.color).toBe(theme.colors.primary);
  });

  it('弧段取点从 3 点方向顺时针展开', () => {
    const points = arcPoints(100, 100, 40, 0, 90, 2);
    expect(points).toHaveLength(6);
    expect(points[0]).toBeCloseTo(140);
    expect(points[1]).toBeCloseTo(100);
    expect(points[4]).toBeCloseTo(100);
    expect(points[5]).toBeCloseTo(140);
  });

  it('渲染剩余时间与分段色环', () => {
    const props = makeProps({
      user: makeUser({
        userState: 'focus',
        countdown: { totalSeconds: 60, remainingSeconds: 30, status: 'running' },
      }),
    });
    const { getByText, getAllByTestId } = render(<CountdownComponent {...props} />);
    expect(getByText('00:30')).toBeInTheDocument();
    expect(getAllByTestId('line')).toHaveLength(RING_SEGMENTS);
  });

  it('无倒计时时显示提示文案', () => {
    const { getByTestId } = render(<CountdownComponent {...makeProps()} />);
    expect(getByTestId('konva-text').textContent).toContain('没有进行中的倒计时');
  });
});

describe('pet 组件', () => {
  it('六态各有不同帧', () => {
    expect(petFrame('idle', 0).eye).toBe('open');
    expect(petFrame('listening', 0).eye).toBe('wide');
    expect(petFrame('thinking', 0).eye).toBe('closed');
    expect(petFrame('speaking', 0).mouth).toBe('open');
    expect(petFrame('speaking', 2).mouth).toBe('flat');
    expect(petFrame('happy', 0).mouth).toBe('open');
    expect(petFrame('sad', 0).eye).toBe('closed');
  });

  it('装饰随 8 帧相位变化，idle 只做整体浮动', () => {
    for (const state of ['listening', 'thinking', 'speaking', 'happy', 'sad'] as const) {
      const first = JSON.stringify(petPixels(petFrame(state, 0)));
      const later = JSON.stringify(petPixels(petFrame(state, 2)));
      expect(later).not.toBe(first);
    }
    expect(petPixels(petFrame('idle', 0))).toEqual(petPixels(petFrame('idle', 2)));
  });

  it('thinking 问号左右摇摆且与头部保持间隔', () => {
    const leftEdges = [0, 2, 4, 6].map((tick) => {
      const marks = petPixels(petFrame('thinking', tick)).filter(
        (pixel) => pixel.kind === 'question',
      );
      expect(marks.length).toBeGreaterThan(0);
      return Math.min(...marks.map((pixel) => pixel.x));
    });

    expect(new Set(leftEdges).size).toBeGreaterThan(1);
    // 头部在问号高度上最右到 x=44，留出至少 1 格间隔
    expect(Math.min(...leftEdges)).toBeGreaterThan(44);
  });

  it('speaking 嘴巴随相位张开闭合，happy 始终张嘴', () => {
    const hasTongue = (state: 'speaking' | 'happy', tick: number) =>
      petPixels(petFrame(state, tick)).some((pixel) => pixel.kind === 'tongue');

    expect(hasTongue('speaking', 0)).toBe(true);
    expect(hasTongue('speaking', 2)).toBe(false);
    expect(hasTongue('happy', 0)).toBe(true);
    expect(hasTongue('happy', 2)).toBe(true);
  });

  it('listening 黄 / speaking 蓝喊话楔形同形同动画，仅颜色不同', () => {
    // speaking 中间一枚是深蓝，所以按覆盖的网格单元比较形状，而不是比较合并后的矩形。
    const coverage = (pixels: ReturnType<typeof petPixels>, kinds: readonly string[]): string[] => {
      const cells = new Set<string>();
      pixels
        .filter((pixel) => kinds.includes(pixel.kind))
        .forEach(({ x, y, w, h }) => {
          for (let dy = 0; dy < h; dy += 1) {
            for (let dx = 0; dx < w; dx += 1) {
              cells.add(`${x + dx},${y + dy}`);
            }
          }
        });
      return [...cells].sort();
    };
    const yellow = coverage(petPixels(petFrame('listening', 0)), ['sparkle']);
    const blue = coverage(petPixels(petFrame('speaking', 0)), ['wave', 'waveDeep']);

    expect(yellow.length).toBeGreaterThan(0);
    expect(blue).toEqual(yellow);
    expect(coverage(petPixels(petFrame('speaking', 2)), ['wave', 'waveDeep'])).not.toEqual(blue);
  });

  it('像素块包含毛发、轮廓、五官与嫩芽', () => {
    const kinds = [...new Set(petPixels(petFrame('idle', 0)).map((pixel) => pixel.kind))];
    expect(kinds).toEqual(expect.arrayContaining(['fur', 'outline', 'ink', 'mouth', 'leaf', 'grass', 'shadow']));
  });

  it('状态点缀各自出现', () => {
    const kindsOf = (state: 'listening' | 'thinking' | 'speaking' | 'happy' | 'sad'): string[] => [
      ...new Set(petPixels(petFrame(state, 0)).map((pixel) => pixel.kind)),
    ];
    expect(kindsOf('thinking')).toContain('question');
    expect(kindsOf('speaking')).toContain('wave');
    expect(kindsOf('happy')).toContain('sparkle');
    expect(kindsOf('sad')).toContain('tear');
    expect(kindsOf('listening')).toContain('sparkle');
  });

  it('插画色板独立于主题令牌', () => {
    expect(PET_PALETTE.fur).toMatch(/^#[0-9a-f]{6}$/i);
    expect(PET_PALETTE.fur).not.toBe(PET_PALETTE.outline);
    expect(PET_PALETTE.shadow).not.toBe(theme.colors.background);
  });

  it('矩形合并后节点数远少于像素格', () => {
    const pixels = petPixels(petFrame('idle', 0));
    expect(pixels.length).toBeGreaterThan(20);
    expect(pixels.length).toBeLessThan(400);
  });

  it('网格线取整且严格递增（相邻色块无缝隙）', () => {
    const edges = petGridEdges(7.4, 3.846, 57);
    expect(edges).toHaveLength(58);
    expect(edges.every((value) => Number.isInteger(value))).toBe(true);
    expect(edges.every((value, index) => index === 0 || value > (edges[index - 1] ?? 0))).toBe(true);
  });

  it('渲染矢量像素块', () => {
    const props = makeProps({ user: makeUser({ petState: 'happy' }) });
    const { getAllByTestId } = render(<PetComponent {...props} />);
    expect(getAllByTestId('rect').length).toBeGreaterThan(6);
  });

  it('烁烁的默认宠物按欧布矢量形象渲染', () => {
    const props = makeProps({
      user: makeUser({ avatarRef: 'oubu', petState: 'idle' }),
    });
    const { getAllByTestId, queryAllByTestId } = render(<PetComponent {...props} />);
    // 欧布由视觉稿追踪出的 SVG 路径组成，不使用卡皮的像素块与手绘图元。
    expect(getAllByTestId('path').length).toBeGreaterThan(50);
    expect(queryAllByTestId('rect')).toHaveLength(0);
    expect(queryAllByTestId('ellipse')).toHaveLength(0);
  });
});

describe('voice 组件', () => {
  it('优先显示语音文本，无文本时按阶段给提示', () => {
    expect(voiceText('speaking', '现在下午三点')).toBe('现在下午三点');
    expect(voiceText('listening', '')).toBe('我在听…');
    expect(voiceText('thinking', undefined)).toBe('我想一想…');
    expect(voiceText('idle', '')).toContain('叫醒我');
    expect(voiceText('idle', '', '说"卡皮"叫醒我')).toBe('说"卡皮"叫醒我');
  });

  it('超长文本截断', () => {
    const long = '很'.repeat(100);
    expect(voiceText('speaking', long).length).toBeLessThanOrEqual(61);
  });

  it('渲染语音文本', () => {
    const props = makeProps({ user: makeUser({ voice: { phase: 'speaking', text: '去写作业吧' } }) });
    const { getByTestId } = render(<VoiceComponent {...props} />);
    expect(getByTestId('konva-text').textContent).toBe('去写作业吧');
  });

  it('空闲时显示当前用户唤醒词', () => {
    const props = makeProps({ user: makeUser({ wakeWord: '欧布' }) });
    const { getByTestId } = render(<VoiceComponent {...props} />);
    expect(getByTestId('konva-text').textContent).toBe('说"欧布"叫醒我');
  });

  it('无激活用户时显示所有用户唤醒词', () => {
    const props = makeProps();
    props.context = {
      ...props.context,
      activeUserId: null,
      users: [
        makeUser({ userId: 'user1', wakeWord: '卡皮' }),
        makeUser({ userId: 'user2', wakeWord: '欧布' }),
      ],
    };
    const { getByTestId } = render(<VoiceComponent {...props} />);
    expect(getByTestId('konva-text').textContent).toBe('说"卡皮"或"欧布"叫醒我');
  });

  it('activeUserId 持续存在时待机仍显示所有用户唤醒词', () => {
    const props = makeProps();
    props.context = {
      ...props.context,
      activeUserId: 'user1',
      users: [
        makeUser({ userId: 'user1', wakeWord: '卡皮' }),
        makeUser({ userId: 'user2', wakeWord: '欧布' }),
      ],
    };
    const { getByTestId } = render(<VoiceComponent {...props} />);
    expect(getByTestId('konva-text').textContent).toBe('说"卡皮"或"欧布"叫醒我');
  });
});
