/** 渲染上下文（FR-018）：实时运行时状态快照，由 WS 驱动的 store 提供。 */

import type { Layout, Mode, ThemeTokens, TransitionSpec, UserKey, UserState } from './types';

export interface UserVoice {
  phase: string;
  text?: string;
}

export interface UserCountdown {
  taskId?: string;
  totalSeconds: number;
  remainingSeconds: number;
  status: string;
  phase?: 'focus' | 'break';
}

export interface UserContext {
  userId: UserKey;
  userState: UserState;
  petState: string;
  level: number;
  pointsTotal: number;
  celebrating?: boolean;
  /** 用户默认宠物组件 key（如 oubu）。 */
  avatarRef?: string;
  wakeWord: string;
  voice: UserVoice;
  countdown: UserCountdown | null;
  pomodoro: { phase: 'focus' | 'break'; remainingSeconds: number; round: number } | null;
  usageLimit: { reached: boolean; remaining: number };
  status: { hasAlarm: boolean; pendingTaskCount: number };
}

export interface RenderContext {
  mode: Mode;
  layout: Layout;
  activeUserId: UserKey | null;
  users: UserContext[];
  transition: TransitionSpec | null;
  theme: ThemeTokens;
}

export function findUser(context: RenderContext, userId?: UserKey): UserContext | undefined {
  if (!userId) {
    return undefined;
  }
  return context.users.find((user) => user.userId === userId);
}
