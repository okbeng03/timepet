/**
 * 运行时状态 store：WS 事件驱动（FR-018 的 RenderContext 数据源）。
 * 原型期仍保留 mock 开关用于调试（T041 移除）；重连时用 `/api/state` 对齐一次快照。
 */

import { create } from 'zustand';

import { DEFAULT_THEME } from '../schema/default_theme';
import type {
  Layout,
  Mode,
  ThemeTokens,
  TransitionSpec,
  UiSchema,
  UserKey,
  UserState,
} from '../schema/types';
import type { UiBundle, UiComponentInfo } from '../services/schema';

export type PetState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'happy' | 'sad';
export type VoicePhase = 'idle' | 'listening' | 'asr_partial' | 'thinking' | 'speaking';

export interface CountdownRuntime {
  totalSeconds: number;
  remainingSeconds: number;
  status: 'running' | 'finished' | 'cancelled';
  phase?: 'focus' | 'break';
  taskId?: string;
}

export interface UserRuntime {
  userId: UserKey;
  petState: PetState;
  level: number;
  pointsTotal: number;
  celebrating: boolean;
  avatarRef: string;
  voicePhase: VoicePhase;
  voiceText: string;
  wakeWord: string;
  countdown: CountdownRuntime | null;
  pomodoro: { phase: 'focus' | 'break'; remainingSeconds: number; round: number } | null;
  usageLimit: { reached: boolean; remaining: number };
  status: { hasAlarm: boolean; pendingTaskCount: number };
  ringingAlarmId: string | null;
}

/** mode：任一用户有进行中倒计时即 focus（FR-038）。 */
export function deriveMode(users: UserRuntime[]): Mode {
  return users.some((user) => user.countdown?.status === 'running') ? 'focus' : 'normal';
}

/** layout：已配置用户档案数量决定（1 → single，2 → dual）。 */
export function deriveLayout(users: UserRuntime[]): Layout {
  return users.length > 1 ? 'dual' : 'single';
}

/** 单个用户的 userState（`show` 过滤依据）。 */
export function deriveUserState(user: UserRuntime): UserState {
  return user.countdown?.status === 'running' ? 'focus' : 'normal';
}

const PET_STATES: readonly PetState[] = [
  'idle',
  'listening',
  'thinking',
  'speaking',
  'happy',
  'sad',
];

const VOICE_PHASES: readonly VoicePhase[] = [
  'idle',
  'listening',
  'asr_partial',
  'thinking',
  'speaking',
];

const USER_KEYS: readonly UserKey[] = ['user1', 'user2'];

function asPetState(value: unknown): PetState | null {
  return typeof value === 'string' && (PET_STATES as readonly string[]).includes(value)
    ? (value as PetState)
    : null;
}

function asVoicePhase(value: unknown): VoicePhase | null {
  return typeof value === 'string' && (VOICE_PHASES as readonly string[]).includes(value)
    ? (value as VoicePhase)
    : null;
}

/** `/api/state` 快照中的单个用户（字段与 contracts/device-api.md 对齐）。 */
export interface StateSnapshotUser {
  user_id: string;
  wake_word?: string;
  avatar_ref?: string;
  pet_state?: string;
  countdown?: {
    task_id?: string;
    phase?: 'focus' | 'break';
    remaining_seconds?: number;
    total_seconds?: number;
    status?: string;
  } | null;
  pomodoro?: { phase: 'focus' | 'break'; remaining_seconds: number; round: number } | null;
  usage_limit?: { reached: boolean; remaining: number } | null;
  ringing_alarm_id?: string | null;
}

export interface StateSnapshot {
  active_user_id: string | null;
  users: StateSnapshotUser[];
  server_time?: string;
  ui?: { mode: Mode; layout: Layout };
}

function toCountdown(raw: StateSnapshotUser['countdown']): CountdownRuntime | null {
  if (!raw || typeof raw.remaining_seconds !== 'number') {
    return null;
  }
  const status =
    raw.status === 'finished' || raw.status === 'cancelled' ? raw.status : 'running';
  return {
    totalSeconds: raw.total_seconds ?? raw.remaining_seconds,
    remainingSeconds: raw.remaining_seconds,
    status,
    ...(raw.phase ? { phase: raw.phase } : {}),
    ...(raw.task_id ? { taskId: raw.task_id } : {}),
  };
}

function toPomodoro(
  raw: StateSnapshotUser['pomodoro'],
): UserRuntime['pomodoro'] {
  if (!raw || typeof raw.remaining_seconds !== 'number') {
    return null;
  }
  return {
    phase: raw.phase === 'break' ? 'break' : 'focus',
    remainingSeconds: raw.remaining_seconds,
    round: raw.round ?? 1,
  };
}

/** 后端 user_id（UUID）→ 界面 user1/user2；仅在快照对齐时建立。 */
function resolveUserKey(
  userIds: Record<string, UserKey>,
  rawUserId: unknown,
): UserKey | null {
  if (rawUserId === 'user1' || rawUserId === 'user2') {
    return rawUserId;
  }
  return typeof rawUserId === 'string' ? (userIds[rawUserId] ?? null) : null;
}

function createUser(userId: UserKey, pendingTaskCount: number): UserRuntime {
  return {
    userId,
    petState: 'idle',
    level: 1,
    pointsTotal: 0,
    celebrating: false,
    avatarRef: 'pet',
    voicePhase: 'idle',
    voiceText: '',
    wakeWord: '小卡小卡',
    countdown: null,
    pomodoro: null,
    usageLimit: { reached: false, remaining: 5 },
    status: { hasAlarm: false, pendingTaskCount },
    ringingAlarmId: null,
  };
}

/** 默认已配置 1 个孩子 → 初始组合为 single + normal；双人由调试面板添加。 */
const INITIAL_USERS: UserRuntime[] = [createUser('user1', 2)];

interface RuntimeStore {
  users: UserRuntime[];
  activeUserId: UserKey | null;
  /** 后端 user_id → 界面 user1/user2 映射（WS 事件归属解析用）。 */
  userIds: Record<string, UserKey>;
  transition: TransitionSpec | null;
  theme: ThemeTokens;
  /** 后端下发的激活 schema；null 时回退内置默认（T109）。 */
  schema: UiSchema | null;
  components: UiComponentInfo[];
  schemaVersion: number;

  setUiBundle: (bundle: UiBundle | null) => void;
  hydrate: (snapshot: StateSnapshot) => void;
  applyEvent: (type: string, payload: Record<string, unknown>) => void;
  setUserCount: (count: 1 | 2) => void;
  startCountdown: (userId: UserKey, seconds: number, phase?: 'focus' | 'break') => void;
  stopCountdown: (userId: UserKey) => void;
  setPetState: (userId: UserKey, state: PetState) => void;
  setVoice: (userId: UserKey, phase: VoicePhase, text?: string) => void;
  setStatus: (userId: UserKey, status: { hasAlarm: boolean; pendingTaskCount: number }) => void;
  setTransition: (spec: TransitionSpec | null) => void;
  tick: () => void;
  /** 切换指定用户的 userState（是否有进行中倒计时），由 show 白名单决定实例显隐。 */
  toggleUserState: (userId: UserKey) => void;
  toggleLayout: () => void;
  reset: () => void;
}

function updateUser(
  users: UserRuntime[],
  userId: UserKey,
  updater: (user: UserRuntime) => UserRuntime,
): UserRuntime[] {
  return users.map((user) => (user.userId === userId ? updater(user) : user));
}

export const useRuntimeStore = create<RuntimeStore>((set, get) => ({
  users: INITIAL_USERS,
  activeUserId: 'user1',
  userIds: {},
  transition: null,
  theme: DEFAULT_THEME.tokens,
  schema: null,
  components: [],
  schemaVersion: 1,

  setUiBundle: (bundle) =>
    set(
      bundle
        ? {
            schema: {
              id: `remote-${bundle.version}`,
              version: bundle.version,
              name: bundle.theme.name,
              definition: bundle.schema,
              active: true,
            },
            theme: bundle.theme.tokens,
            components: bundle.components,
            schemaVersion: bundle.version,
          }
        : {},
    ),

  hydrate: (snapshot) =>
    set((state) => {
      // 后端尚未配置用户时保留原型 mock，界面不至于空白。
      if (snapshot.users.length === 0) {
        return state;
      }
      const entries = snapshot.users.slice(0, USER_KEYS.length);
      const userIds: Record<string, UserKey> = {};
      const users = entries.map((raw, index) => {
        const key = USER_KEYS[index] as UserKey;
        userIds[raw.user_id] = key;
        const existing = state.users.find((user) => user.userId === key);
        const usageLimit = raw.usage_limit;
        return {
          ...(existing ?? createUser(key, 0)),
          petState: asPetState(raw.pet_state) ?? 'idle',
          avatarRef: raw.avatar_ref?.trim() || existing?.avatarRef || 'pet',
          wakeWord: raw.wake_word?.trim() || existing?.wakeWord || '小卡小卡',
          countdown: toCountdown(raw.countdown),
          pomodoro: toPomodoro(raw.pomodoro),
          usageLimit:
            usageLimit && typeof usageLimit.remaining === 'number'
              ? { reached: Boolean(usageLimit.reached), remaining: usageLimit.remaining }
              : (existing?.usageLimit ?? { reached: false, remaining: 0 }),
          ringingAlarmId:
            typeof raw.ringing_alarm_id === 'string' ? raw.ringing_alarm_id : null,
        };
      });
      const activeKey =
        snapshot.active_user_id != null ? (userIds[snapshot.active_user_id] ?? null) : null;

      return { users, userIds, activeUserId: activeKey };
    }),

  applyEvent: (type, payload) => {
    const key = resolveUserKey(get().userIds, payload.user_id);
    if (key === null) {
      return;
    }

    if (type === 'pet_state') {
      const petState = asPetState(payload.state);
      if (petState === null) {
        return;
      }
      set((state) => ({
        activeUserId: key,
        users: updateUser(state.users, key, (user) => ({ ...user, petState })),
      }));
      return;
    }

    if (type === 'alarm_fired') {
      const alarmId = typeof payload.alarm_id === 'string' ? payload.alarm_id : null;
      if (alarmId === null) {
        return;
      }
      set((state) => ({
        activeUserId: key,
        users: updateUser(state.users, key, (user) => ({ ...user, ringingAlarmId: alarmId })),
      }));
      return;
    }

    if (type === 'alarm_cleared') {
      const alarmId = typeof payload.alarm_id === 'string' ? payload.alarm_id : null;
      set((state) => ({
        users: updateUser(state.users, key, (user) => ({
          ...user,
          ringingAlarmId:
            alarmId === null || user.ringingAlarmId === alarmId ? null : user.ringingAlarmId,
        })),
      }));
      return;
    }

    if (type === 'voice_text') {
      const phase = asVoicePhase(payload.phase);
      if (phase === null) {
        return;
      }
      const text = typeof payload.text === 'string' ? payload.text : undefined;
      set((state) => ({
        users: updateUser(state.users, key, (user) => ({
          ...user,
          voicePhase: phase,
          voiceText:
            text === undefined
              ? user.voiceText
              : payload.append === true
                ? `${user.voiceText ?? ''}${text}`
                : text,
        })),
      }));
      return;
    }

    if (type === 'countdown') {
      const remaining = Number(payload.remaining_seconds);
      const total = Number(payload.total_seconds ?? payload.remaining_seconds);
      if (!Number.isFinite(remaining) || remaining < 0) {
        return;
      }
      const status =
        payload.status === 'finished' || payload.status === 'cancelled'
          ? payload.status
          : 'running';
      const countdown: CountdownRuntime = {
        totalSeconds: Number.isFinite(total) ? total : remaining,
        remainingSeconds: remaining,
        status,
        ...(payload.phase === 'focus' || payload.phase === 'break'
          ? { phase: payload.phase }
          : {}),
        ...(typeof payload.task_id === 'string' ? { taskId: payload.task_id } : {}),
      };
      set((state) => ({
        users: updateUser(state.users, key, (user) => ({ ...user, countdown })),
      }));
      return;
    }

    if (type === 'pomodoro_stopped') {
      set((state) => ({
        users: updateUser(state.users, key, (user) => ({ ...user, pomodoro: null })),
      }));
      return;
    }

    if (type === 'pomodoro') {
      const remaining = Number(payload.remaining_seconds);
      if (payload.phase !== 'focus' && payload.phase !== 'break') {
        return;
      }
      if (!Number.isFinite(remaining)) {
        return;
      }
      const phase: 'focus' | 'break' = payload.phase === 'break' ? 'break' : 'focus';
      const round = Number(payload.round);
      set((state) => ({
        users: updateUser(state.users, key, (user) => ({
          ...user,
          pomodoro: {
            phase,
            remainingSeconds: remaining,
            round: Number.isFinite(round) ? round : 1,
          },
        })),
      }));
      return;
    }

    if (type === 'points') {
      const balance = Number(payload.balance_after);
      const level = Number(payload.level);
      if (!Number.isFinite(balance)) {
        return;
      }
      set((state) => ({
        users: updateUser(state.users, key, (user) => ({
          ...user,
          pointsTotal: balance,
          level: Number.isFinite(level) ? level : user.level,
          celebrating: payload.leveled_up === true,
        })),
      }));
    }

    if (type === 'status_summary') {
      const pendingTaskCount = Number(payload.pending_task_count);
      if (!Number.isFinite(pendingTaskCount)) {
        return;
      }
      set((state) => ({
        users: updateUser(state.users, key, (user) => ({
          ...user,
          status: {
            hasAlarm: payload.has_alarm === true,
            pendingTaskCount: Math.max(0, pendingTaskCount),
          },
        })),
      }));
    }
  },

  setUserCount: (count) =>
    set((state) => {
      if (count === 1) {
        return { users: state.users.filter((user) => user.userId === 'user1') };
      }
      const hasUser2 = state.users.some((user) => user.userId === 'user2');
      return hasUser2 ? state : { users: [...state.users, createUser('user2', 1)] };
    }),

  startCountdown: (userId, seconds, phase) =>
    set((state) => ({
      activeUserId: userId,
      users: updateUser(state.users, userId, (user) => ({
        ...user,
        countdown: {
          totalSeconds: seconds,
          remainingSeconds: seconds,
          status: 'running',
          ...(phase ? { phase } : {}),
        },
      })),
    })),

  stopCountdown: (userId) =>
    set((state) => ({
      users: updateUser(state.users, userId, (user) =>
        user.countdown ? { ...user, countdown: { ...user.countdown, status: 'cancelled' } } : user,
      ),
    })),

  setPetState: (userId, petState) =>
    set((state) => ({
      users: updateUser(state.users, userId, (user) => ({ ...user, petState })),
    })),

  setVoice: (userId, phase, text) =>
    set((state) => ({
      users: updateUser(state.users, userId, (user) => ({
        ...user,
        voicePhase: phase,
        voiceText: text ?? user.voiceText,
      })),
    })),

  setStatus: (userId, status) =>
    set((state) => ({
      users: updateUser(state.users, userId, (user) => ({ ...user, status })),
    })),

  setTransition: (spec) => set({ transition: spec }),

  tick: () =>
    set((state) => ({
      users: state.users.map((user) => {
        const countdown = user.countdown;
        if (!countdown || countdown.status !== 'running') {
          return user;
        }
        const remaining = Math.max(0, countdown.remainingSeconds - 1);
        return {
          ...user,
          countdown: {
            ...countdown,
            remainingSeconds: remaining,
            status: remaining === 0 ? 'finished' : 'running',
          },
        };
      }),
    })),

  toggleUserState: (userId) => {
    const { users, startCountdown, stopCountdown } = get();
    const target = users.find((user) => user.userId === userId);
    if (!target) {
      return;
    }
    if (deriveUserState(target) === 'focus') {
      stopCountdown(userId);
    } else {
      startCountdown(userId, 25 * 60);
    }
  },

  toggleLayout: () => {
    const { users, setUserCount } = get();
    setUserCount(users.length > 1 ? 1 : 2);
  },

  reset: () =>
    set({ users: INITIAL_USERS, activeUserId: 'user1', userIds: {}, transition: null }),
}));
