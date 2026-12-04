/**
 * 原型调试面板（临时，T041 删除）。
 * 切换用户数、按用户切换 userState（驱动 schema 的 show 过滤）、模拟宠物状态与语音。
 *
 * 开发期语音验证（需后端 TIMEPET_DEBUG_BROWSER_MIC=true）：
 * - Chrome/Edge：浏览器语音识别 → `POST /api/debug/asr`（无需本机 Vosk）
 * - 其他浏览器：若配置了 Vosk，则浏览器麦克风 PCM → `/ws/debug/mic`
 */

import { useEffect, useMemo, useRef, useState } from 'react';

import { browserSpeechPlayer } from '../services/browser_speech';
import { apiGet, apiPost } from '../services/http';
import {
  BrowserMicDebug,
  BrowserSpeechDebug,
  getSpeechRecognitionCtor,
  type MicStatus,
} from '../services/mic_debug';
import {
  deriveLayout,
  deriveMode,
  deriveUserState,
  useRuntimeStore,
} from '../state/runtime_store';
import type { PetState } from '../state/runtime_store';
import type { UserKey } from '../schema/types';

const DEBUG_USER_KEYS: readonly UserKey[] = ['user1', 'user2'];

const PET_STATE_LABELS: Array<{ state: PetState; label: string }> = [
  { state: 'idle', label: 'idle' },
  { state: 'listening', label: 'listening' },
  { state: 'thinking', label: 'thinking' },
  { state: 'speaking', label: 'speaking' },
  { state: 'happy', label: 'happy' },
  { state: 'sad', label: 'sad' },
];

const buttonStyle = {
  padding: '2px 8px',
  fontSize: 12,
  cursor: 'pointer',
  border: '1px solid #9aa4b2',
  borderRadius: 4,
  background: '#fff',
} as const;

interface DebugConfig {
  browser_mic: boolean;
  voice_enabled: boolean;
  vosk_model_ready: boolean;
}

interface DebugAsrResult {
  status: string;
  user_id: string | null;
  matched_phrase?: string;
}

export function DebugPanel() {
  const users = useRuntimeStore((state) => state.users);
  const setUserCount = useRuntimeStore((state) => state.setUserCount);
  const toggleUserState = useRuntimeStore((state) => state.toggleUserState);
  const setPetState = useRuntimeStore((state) => state.setPetState);
  const setVoice = useRuntimeStore((state) => state.setVoice);
  const reset = useRuntimeStore((state) => state.reset);

  const [debugConfig, setDebugConfig] = useState<DebugConfig | null>(null);
  // 麦克风状态
  const [micStatus, setMicStatus] = useState<MicStatus>('idle');
  const [micMessage, setMicMessage] = useState('');
  const [asrText, setAsrText] = useState('');
  const [interimText, setInterimText] = useState('');
  const [asrResult, setAsrResult] = useState('');
  const [manualText, setManualText] = useState('');
  const [city, setCity] = useState('');
  // 是否朗读后端下发的播报文案（全局开关，WS 事件驱动）
  const [speakReplies, setSpeakReplies] = useState(browserSpeechPlayer.enabled);
  const micRef = useRef<BrowserMicDebug | null>(null);
  const speechRef = useRef<BrowserSpeechDebug | null>(null);
  const speechCtor = useMemo(() => getSpeechRecognitionCtor(), []);

  const mode = deriveMode(users);
  const layout = deriveLayout(users);
  const micActive = micStatus === 'ready' || micStatus === 'connecting';

  useEffect(() => {
    apiGet<DebugConfig>('/api/debug/config')
      .then((config) => setDebugConfig(config))
      .catch(() => setDebugConfig(null));
  }, []);

  useEffect(
    () => () => {
      speechRef.current?.stop();
      micRef.current?.stop();
    },
    [],
  );

  const sendText = async (text: string) => {
    setAsrResult('');
    try {
      const location = city.trim();
      const result = await apiPost<DebugAsrResult>('/api/debug/asr', {
        text,
        ...(location ? { location } : {}),
      });
      setAsrResult(
        `后端：${result.status}${result.matched_phrase ? `（${result.matched_phrase}）` : ''}`,
      );
    } catch (error) {
      setMicStatus('error');
      setMicMessage(error instanceof Error ? error.message : '后端识别处理失败');
    }
  };

  const startVoice = async () => {
    setAsrText('');
    setInterimText('');
    setAsrResult('');
    setMicMessage('');

    if (speechCtor) {
      // 旧实例不释放会和新实例一起抢麦克风，表现为“在听但没有结果”
      speechRef.current?.stop();
      const speech = new BrowserSpeechDebug(speechCtor);
      speechRef.current = speech;
      speech.start({
        onStatus: (status, message) => {
          setMicStatus(status);
          if (message) {
            setMicMessage(message);
          }
        },
        onInterim: (text) => setInterimText(text),
        onFinal: (text) => {
          setInterimText('');
          setAsrText(text);
          void sendText(text);
        },
      });
      return;
    }

    if (!debugConfig?.vosk_model_ready) {
      setMicStatus('error');
      setMicMessage('当前浏览器不支持语音识别，请用 Chrome/Edge，或配置 Vosk 模型');
      return;
    }

    const client = new BrowserMicDebug();
    micRef.current = client;
    try {
      await client.start({
        onStatus: (status, message) => {
          setMicStatus(status);
          if (message) {
            setMicMessage(message);
          }
        },
        onAsr: (text) => setAsrText(text),
      });
    } catch (error) {
      setMicStatus('error');
      setMicMessage(error instanceof Error ? error.message : '麦克风启动失败');
    }
  };

  const stopVoice = () => {
    speechRef.current?.stop();
    speechRef.current = null;
    micRef.current?.stop();
    micRef.current = null;
    setInterimText('');
    setMicStatus('idle');
  };

  const toggleVoice = () => {
    if (micActive) {
      stopVoice();
      return;
    }
    void startVoice();
  };

  return (
    <div
      data-testid="debug-panel"
      style={{
        position: 'absolute',
        right: 8,
        bottom: 8,
        display: 'flex',
        flexDirection: 'column',
        gap: 4,
        padding: 8,
        borderRadius: 6,
        background: 'rgba(15, 23, 42, 0.85)',
        color: '#e2e8f0',
        fontFamily: 'ui-monospace, monospace',
        zIndex: 999,
      }}
    >
      <div style={{ fontSize: 11 }}>
        调试 panel · {layout}/{mode}
      </div>
      <div style={{ display: 'flex', gap: 4 }}>
        <button type="button" style={buttonStyle} onClick={() => setUserCount(1)}>
          单人
        </button>
        <button type="button" style={buttonStyle} onClick={() => setUserCount(2)}>
          双人
        </button>
      </div>
      <div style={{ display: 'flex', gap: 4 }}>
        {DEBUG_USER_KEYS.map((userId) => {
          const user = users.find((item) => item.userId === userId);
          const userState = user ? deriveUserState(user) : null;
          return (
            <button
              key={userId}
              type="button"
              style={{
                ...buttonStyle,
                ...(userState === 'focus' ? { background: '#fde68a' } : {}),
                ...(!user ? { opacity: 0.45, cursor: 'not-allowed' } : {}),
              }}
              disabled={!user}
              onClick={() => toggleUserState(userId)}
            >
              {userId}: {userState ?? '-'}
            </button>
          );
        })}
      </div>
      <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap', maxWidth: 260 }}>
        {PET_STATE_LABELS.map(({ state, label }) => (
          <button
            key={state}
            type="button"
            style={buttonStyle}
            onClick={() => setPetState('user1', state)}
          >
            {label}
          </button>
        ))}
      </div>
      <div style={{ display: 'flex', gap: 4 }}>
        <button
          type="button"
          style={buttonStyle}
          onClick={() => setVoice('user1', 'speaking', '现在下午三点二十分，我们去写作业吧')}
        >
          模拟播报
        </button>
        <button type="button" style={buttonStyle} onClick={() => reset()}>
          重置
        </button>
      </div>

      {debugConfig?.browser_mic ? (
        <div
          data-testid="mic-debug"
          style={{ display: 'flex', flexDirection: 'column', gap: 4, maxWidth: 280 }}
        >
          <div style={{ fontSize: 11 }}>浏览器语音（调试）· {micStatus}</div>
          <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
            <button type="button" style={buttonStyle} onClick={toggleVoice}>
              {micActive ? '停止麦克风' : '开始麦克风'}
            </button>
            <label style={{ fontSize: 11, display: 'flex', gap: 2, alignItems: 'center' }}>
              <input
                type="checkbox"
                checked={speakReplies}
                onChange={(event) => {
                  browserSpeechPlayer.enabled = event.target.checked;
                  setSpeakReplies(event.target.checked);
                }}
              />
              朗读回复
            </label>
          </div>
          {speechCtor ? (
            <div style={{ fontSize: 10, color: '#86efac' }}>
              使用浏览器语音识别（依赖 Chrome 在线语音服务，访问不通会报 network）
            </div>
          ) : debugConfig.vosk_model_ready ? (
            <div style={{ fontSize: 10, color: '#86efac' }}>
              将使用 Vosk 流式识别（PCM 上传）
            </div>
          ) : (
            <div style={{ fontSize: 10, color: '#fca5a5' }}>
              当前浏览器不支持语音识别，请用 Chrome/Edge 或配置 Vosk 模型
            </div>
          )}
          {interimText ? (
            <div style={{ fontSize: 10, color: '#fbbf24' }}>听到：{interimText}</div>
          ) : null}
          {asrText ? <div style={{ fontSize: 10 }}>识别：{asrText}</div> : null}
          {asrResult ? (
            <div style={{ fontSize: 10, color: '#86efac' }}>{asrResult}</div>
          ) : null}
          {micMessage ? (
            <div style={{ fontSize: 10, color: micStatus === 'error' ? '#fca5a5' : '#e2e8f0' }}>
              {micMessage}
            </div>
          ) : null}
          <form
            style={{ display: 'flex', gap: 4 }}
            onSubmit={(event) => {
              event.preventDefault();
              const text = manualText.trim();
              if (text) {
                void sendText(text);
                setManualText('');
              }
            }}
          >
            <input
              value={manualText}
              onChange={(event) => setManualText(event.target.value)}
              placeholder="手动输入文本走同一链路"
              style={{ flex: 1, minWidth: 0, padding: '2px 4px', fontSize: 11 }}
            />
            <input
              value={city}
              onChange={(event) => setCity(event.target.value)}
              placeholder="城市(可选)"
              style={{ width: 70, padding: '2px 4px', fontSize: 11 }}
            />
            <button type="submit" style={buttonStyle}>
              发送
            </button>
          </form>
        </div>
      ) : null}
    </div>
  );
}
