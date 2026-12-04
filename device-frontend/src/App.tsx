/**
 * 设备端根组件：视图基座 → 容器 → 组件注册表 → 调试面板。
 * 原型阶段由 mock store 驱动；Phase 4 起改由 WS 事件驱动（T041 删除调试面板）。
 */

import { useCallback, useEffect, useMemo, useRef } from 'react';

import { Container } from './canvas/container';
import { resolveTransition } from './canvas/transitions';
import { Viewport } from './canvas/viewport';
import { registerDefaultComponents } from './components';
import { DebugPanel } from './dev/debug_panel';
import { DEFAULT_SCHEMA } from './schema/default_schema';
import type { RenderContext } from './schema/render_context';
import { configureRegistry, invalidComponentPaths } from './schema/registry';
import type { Mode } from './schema/types';
import { browserSpeechPlayer } from './services/browser_speech';
import { apiGet } from './services/http';
import { fetchUiSchema } from './services/schema';
import { createDeviceWsClient } from './services/ws';
import { useChatStore } from './state/chat_store';
import {
  deriveLayout,
  deriveMode,
  deriveUserState,
  useRuntimeStore,
  type StateSnapshot,
} from './state/runtime_store';

registerDefaultComponents();

export default function App() {
  const users = useRuntimeStore((state) => state.users);
  const activeUserId = useRuntimeStore((state) => state.activeUserId);
  const transition = useRuntimeStore((state) => state.transition);
  const tick = useRuntimeStore((state) => state.tick);
  const setTransition = useRuntimeStore((state) => state.setTransition);

  const theme = useRuntimeStore((state) => state.theme);
  const remoteSchema = useRuntimeStore((state) => state.schema);
  const schemaVersion = useRuntimeStore((state) => state.schemaVersion);
  const setUiBundle = useRuntimeStore((state) => state.setUiBundle);

  const activeSchema = remoteSchema ?? DEFAULT_SCHEMA;

  /** 后端配置失败时保留内置默认；版本变更事件触发重新对齐（FR-018）。 */
  const loadUi = useCallback(async () => {
    const bundle = await fetchUiSchema();
    if (!bundle) {
      return;
    }
    setUiBundle(bundle);
    configureRegistry(bundle.components);
    const invalid = invalidComponentPaths(bundle.components);
    if (invalid.length > 0) {
      console.warn('未构建的组件 path:', invalid.join(', '));
    }
  }, [setUiBundle]);

  const mode = deriveMode(users);
  const layout = deriveLayout(users);
  const previousMode = useRef<Mode>(mode);

  useEffect(() => {
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [tick]);

  // AI 流式文本经 voice_text 展示；thinking/speaking 驱动宠物状态（T094）。
  useEffect(() => {
    const unsubscribe = useChatStore.subscribe((state, previous) => {
      const runtime = useRuntimeStore.getState();
      const key = runtime.activeUserId ?? runtime.users[0]?.userId ?? 'user1';
      if (state.phase !== previous.phase) {
        const petState =
          state.phase === 'thinking'
            ? 'thinking'
            : state.phase === 'speaking' || state.phase === 'confirm_interrupt'
              ? 'speaking'
              : 'idle';
        runtime.setPetState(key, petState);
      }
      if (state.text !== previous.text) {
        runtime.setVoice(key, state.phase === 'thinking' ? 'thinking' : 'speaking', state.text);
      }
    });
    return unsubscribe;
  }, []);

  // WS 实时事件驱动宠物/语音状态；断线重连后重拉一次快照对齐（FR-018）。
  useEffect(() => {
    let disposed = false;

    const syncSnapshot = () => {
      apiGet<StateSnapshot>('/api/state')
        .then((snapshot) => {
          if (disposed) {
            return;
          }
          useRuntimeStore.getState().hydrate(snapshot);

          // header status 数据源：是否有启用闹钟 + 今日待办数（FR-039）
          for (const user of snapshot.users) {
            apiGet<{
              has_alarm: boolean;
              pending_task_count: number;
            }>(`/api/status-summary?user_id=${encodeURIComponent(user.user_id)}`)
              .then((summary) => {
                const key = useRuntimeStore.getState().userIds[user.user_id];
                if (disposed || !key) {
                  return;
                }
                useRuntimeStore.getState().setStatus(key, {
                  hasAlarm: Boolean(summary.has_alarm),
                  pendingTaskCount: Number(summary.pending_task_count) || 0,
                });
              })
              .catch(() => {
                // 状态摘要失败不阻塞界面
              });
          }
        })
        .catch(() => {
          // 离线时保留本地状态，本地时间管理不受影响（FR-024）
        });
    };

    const client = createDeviceWsClient(
      (event) => {
        useRuntimeStore.getState().applyEvent(event.type, event.payload);
        if (event.type === 'voice_speak') {
          const text = typeof event.payload.text === 'string' ? event.payload.text : '';
          const prompt = event.payload.prompt === true;
          const phase =
            typeof event.payload.phase === 'string' ? event.payload.phase : 'speaking';
          if (event.payload.stream === true) {
            browserSpeechPlayer.speakPart(
              text,
              prompt,
              phase,
              Number(event.payload.seq ?? 0),
              event.payload.final === true,
            );
          } else {
            browserSpeechPlayer.speak(text, prompt, phase);
          }
        }
        if (event.type === 'voice_control' && typeof event.payload.action === 'string') {
          browserSpeechPlayer.control(event.payload.action);
        }
        if (event.type === 'chat_limit') {
          useChatStore.getState().setLimitReached(Number(event.payload.remaining) === 0);
        }
        if (event.type === 'schema_changed' || event.type === 'theme_changed') {
          void loadUi();
        }
      },
      syncSnapshot,
    );
    client.connect();
    syncSnapshot();
    void loadUi();

    return () => {
      disposed = true;
      client.disconnect();
    };
  }, [loadUi]);

  useEffect(() => {
    if (previousMode.current === mode) {
      return undefined;
    }
    const spec = resolveTransition(
      activeSchema.definition.transitions,
      previousMode.current,
      mode,
    );
    previousMode.current = mode;
    setTransition(spec);

    const timer = setTimeout(() => setTransition(null), spec.duration);
    return () => clearTimeout(timer);
  }, [activeSchema, mode, setTransition]);

  const context: RenderContext = useMemo(
    () => ({
      mode,
      layout,
      activeUserId,
      users: users.map((user) => ({
        userId: user.userId,
        userState: deriveUserState(user),
        petState: user.petState,
        level: user.level,
        pointsTotal: user.pointsTotal,
        celebrating: user.celebrating,
        avatarRef: user.avatarRef,
        wakeWord: user.wakeWord,
        voice: { phase: user.voicePhase, text: user.voiceText },
        countdown: user.countdown
          ? {
              totalSeconds: user.countdown.totalSeconds,
              remainingSeconds: user.countdown.remainingSeconds,
              status: user.countdown.status,
              ...(user.countdown.phase ? { phase: user.countdown.phase } : {}),
              ...(user.countdown.taskId ? { taskId: user.countdown.taskId } : {}),
            }
          : null,
        pomodoro: user.pomodoro,
        usageLimit: user.usageLimit,
        status: user.status,
      })),
      transition,
      theme,
    }),
    [activeUserId, layout, mode, theme, transition, users],
  );

  return (
    <Viewport schemaVersion={schemaVersion}>
      <Container schema={activeSchema} context={context} />
      <DebugPanel />
    </Viewport>
  );
}
